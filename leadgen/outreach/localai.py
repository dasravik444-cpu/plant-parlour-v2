"""The laptop's own AI: a small language model that Ollama runs on the laptop's graphics card (free, nothing leaves
the laptop). It only HELPS THE OWNER: when a business answers, it says how the answer reads and suggests a reply the
owner can check, change and send. It never sends anything, never changes what the robot decided (interested, not
interested, automatic), and the robot works exactly the same when it is switched off, missing or slow.

Settings (the laptop's robot service sets them; on the tablet they are simply not there, so it stays off):
    LOCAL_AI_URL      where Ollama listens, e.g. http://127.0.0.1:11434   (empty = off)
    LOCAL_AI_MODEL    the model, default qwen3:4b
    LOCAL_AI          no = off even when the URL is set
    LOCAL_AI_TIMEOUT  seconds one answer may take, default 90
Standard Python only (urllib), so nothing new has to be installed.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

DEFAULT_MODEL = "qwen3:4b"
MAX_CALLS = 12                     # per run of the robot's job: a run never waits long for the AI
READS = ("interested", "question", "not interested", "automatic", "other")
READS_TEXT = {"interested": "interested", "question": "asks a question", "not interested": "not interested",
              "automatic": "an automatic answer (not a person)", "other": "unclear"}

_state = {"calls": 0, "broken": False}

# What a suggested answer may never contain: the owner sends it under their own name and the robots' rules apply.
_URL = re.compile(r"(https?://|www\.)\S+", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,24}")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_MONEY = re.compile(r"(₹|\$|€|£|\brs\.?\s*\d|\binr\b|\busd\b|\beur\b|\bgbp\b|\d+\s*(rupees|dollars|euros|pounds|lakh|crore|k\b))", re.I)
_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def enabled() -> bool:
    return bool(os.environ.get("LOCAL_AI_URL", "").strip()) and \
        os.environ.get("LOCAL_AI", "yes").strip().lower() not in ("no", "off", "false", "0") and not _state["broken"]


def reset() -> None:
    """Forget the per-run counters (tests; a new job run is a new process anyway)."""
    _state.update(calls=0, broken=False)


def model() -> str:
    return os.environ.get("LOCAL_AI_MODEL", "").strip() or DEFAULT_MODEL


def _timeout() -> float:
    try:
        return max(5.0, float(os.environ.get("LOCAL_AI_TIMEOUT") or 90))
    except ValueError:
        return 90.0


def _post(path: str, payload: dict, timeout: float) -> dict:
    url = os.environ.get("LOCAL_AI_URL", "").strip().rstrip("/") + path
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    # The AI runs on this computer: never through a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def ask_json(system: str, user: str, schema: dict) -> dict | None:
    """One question to the model, its answer as JSON in the given shape; None when the AI is off, missing, slow or
    answers something unusable. Never raises."""
    if not enabled() or _state["calls"] >= MAX_CALLS:
        return None
    _state["calls"] += 1
    payload = {"model": model(), "stream": False, "format": schema, "think": False, "keep_alive": "10m",
               "options": {"temperature": 0.2, "num_ctx": 4096},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    try:
        try:
            out = _post("/api/chat", payload, _timeout())
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            payload.pop("think")                # an older Ollama or a model without that switch
            out = _post("/api/chat", payload, _timeout())
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        _state["broken"] = True                 # not running: don't try again in this run
        return None
    text = _THINK.sub("", str(((out or {}).get("message") or {}).get("content") or "")).strip()
    try:
        data = json.loads(text)
    except ValueError:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            data = json.loads(m.group(0)) if m else None
        except ValueError:
            data = None
    return data if isinstance(data, dict) else None


REPLY_SCHEMA = {"type": "object", "properties": {
    "reads_as": {"type": "string", "enum": list(READS)},
    "summary": {"type": "string"},
    "suggested_reply": {"type": "string"}}, "required": ["reads_as", "summary", "suggested_reply"]}


def clean_reply(text: str, max_words: int) -> str:
    """The suggested answer if it is safe to show the owner as a draft, else ""."""
    t = re.sub(r"[ \t]+", " ", (text or "").replace("\r\n", "\n")).strip()
    t = re.sub(r"\n{3,}", "\n\n", t)
    if not t or len(t.split()) > max_words + 15:
        return ""
    if _URL.search(t) or _EMAIL.search(t) or _PHONE.search(t) or _MONEY.search(t):
        return ""                               # links, addresses, numbers and prices come from the owner, never the AI
    return t


def reply_help(*, business: str, their_text: str, our_business: str, sender_name: str, offer: str,
               rules: str = "", max_words: int = 90) -> dict | None:
    """How a business's reply reads, in a few words, and a suggested answer. None when the AI is off or unsure."""
    their = (their_text or "").strip()
    if not their:
        return None
    system = ("You help a small business owner answer replies to their sales e-mails. You never invent facts, prices, "
              "dates, phone numbers, links or results. You write plain, friendly, short English, like a person, not "
              "a marketer. " + (rules.strip() + " " if rules else ""))
    user = (f"We are {our_business}. We offered: {offer}\n"
            f"The business \"{business or 'unknown'}\" answered our e-mail with:\n---\n{their[:2500]}\n---\n"
            "1. reads_as: is this answer 'interested', a 'question', 'not interested', 'automatic' (a machine: "
            "ticket number, out of office, 'we have received your request') or 'other'?\n"
            "2. summary: what they want, in at most 20 words.\n"
            f"3. suggested_reply: a reply from {sender_name or 'me'} (under {max_words} words, no subject line). If "
            "they asked something we cannot know (a price, a date, a result), say the owner will confirm it on a "
            "short call instead of making it up. Ask for a good time for a 10-minute call. Sign with the first name "
            f"{(sender_name or '').split(' ')[0] or 'only'}. If reads_as is 'not interested' or 'automatic', "
            "suggested_reply is an empty string.")
    data = ask_json(system, user, REPLY_SCHEMA)
    if not data:
        return None
    reads = str(data.get("reads_as") or "").strip().lower()
    if reads not in READS:
        return None
    summary = re.sub(r"\s+", " ", str(data.get("summary") or "")).strip()[:200]
    suggested = "" if reads in ("not interested", "automatic") else clean_reply(str(data.get("suggested_reply") or ""),
                                                                                  max_words)
    return {"reads_as": reads, "summary": summary, "suggested": suggested}


def describe(help_: dict | None, indent: str = "  ") -> str:
    """The lines for the owner's e-mail ("" when there is nothing to add)."""
    if not help_:
        return ""
    lines = [f"{indent}The laptop's AI reads this as: {READS_TEXT.get(help_['reads_as'], help_['reads_as'])}"
             + (f" - {help_['summary']}" if help_.get("summary") else "")]
    if help_.get("suggested"):
        body = help_["suggested"].replace("\n", "\n" + indent + "  ")
        lines.append(f"{indent}A reply you could send (check it first, the AI can be wrong):\n{indent}  {body}")
    return "\n".join(lines)
