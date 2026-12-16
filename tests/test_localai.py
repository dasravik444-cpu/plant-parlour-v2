"""The laptop's AI helper (localai.py): off by default, never raises, never lets links, numbers or prices through,
and stops trying for the rest of a run when Ollama is not there. A tiny fake Ollama answers the HTTP calls."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from leadgen.outreach import localai


class _Fake(BaseHTTPRequestHandler):
    answer: dict = {}
    seen: list = []
    status = 200

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Fake.seen.append(body)
        if _Fake.status != 200 and "think" in body:
            self.send_response(_Fake.status)
            self.end_headers()
            return
        out = json.dumps({"message": {"role": "assistant", "content": json.dumps(_Fake.answer)}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@pytest.fixture()
def ollama(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), _Fake)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("LOCAL_AI_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.delenv("LOCAL_AI", raising=False)
    _Fake.seen, _Fake.status = [], 200
    localai.reset()
    yield _Fake
    srv.shutdown()
    localai.reset()


def _help(**kw):
    args = dict(business="Blue Cafe", their_text="Yes please, what would it cost for us?", our_business="Aurenflow",
                sender_name="Ravik Das", offer="more bookings from Google")
    args.update(kw)
    return localai.reply_help(**args)


def test_off_without_the_setting(monkeypatch):
    monkeypatch.delenv("LOCAL_AI_URL", raising=False)
    localai.reset()
    assert not localai.enabled()
    assert _help() is None
    assert localai.describe(None) == ""


def test_switched_off_by_the_owner(ollama, monkeypatch):
    monkeypatch.setenv("LOCAL_AI", "no")
    assert _help() is None and ollama.seen == []


def test_a_good_answer_is_shown_to_the_owner(ollama):
    ollama.answer = {"reads_as": "question", "summary": "They ask what it costs.",
                     "suggested_reply": "Hi, thanks for coming back to me. The cost depends on what you need, so I'd "
                                        "rather confirm it on a short call. Would Thursday afternoon suit you for "
                                        "10 minutes?\n\nRavik"}
    h = _help()
    assert h["reads_as"] == "question" and h["suggested"].startswith("Hi, thanks")
    text = localai.describe(h)
    assert "asks a question" in text and "check it first" in text
    sent = ollama.seen[0]
    assert sent["stream"] is False and sent["format"]["required"] == ["reads_as", "summary", "suggested_reply"]
    assert sent["messages"][1]["content"].count("Blue Cafe") == 1


@pytest.mark.parametrize("bad", ["Our price is Rs 5,000 a month.", "It costs $100.", "Call me on +91 98300 12345.",
                                 "Book here: https://cal.com/x", "Write to me at a@b.com", "It is 5000 rupees."])
def test_links_numbers_and_prices_never_pass(ollama, bad):
    ollama.answer = {"reads_as": "interested", "summary": "wants it", "suggested_reply": "Hi, great. " + bad}
    h = _help()
    assert h["reads_as"] == "interested" and h["suggested"] == ""
    assert "A reply you could send" not in localai.describe(h)


def test_no_draft_for_a_no_or_a_machine(ollama):
    ollama.answer = {"reads_as": "automatic", "summary": "a ticket number", "suggested_reply": "Hi there"}
    assert _help()["suggested"] == ""


def test_nonsense_is_ignored(ollama):
    ollama.answer = {"reads_as": "maybe", "summary": "", "suggested_reply": ""}
    assert _help() is None


def test_too_long_is_dropped(ollama):
    ollama.answer = {"reads_as": "interested", "summary": "x", "suggested_reply": "word " * 200}
    assert _help()["suggested"] == ""


def test_an_older_ollama_without_the_think_switch(ollama):
    ollama.status = 400
    ollama.answer = {"reads_as": "interested", "summary": "x", "suggested_reply": "Hi, happy to help.\n\nRavik"}
    assert _help()["suggested"] == "Hi, happy to help.\n\nRavik"
    assert "think" in ollama.seen[0] and "think" not in ollama.seen[-1]


def test_not_running_is_tried_once_per_run(monkeypatch):
    monkeypatch.setenv("LOCAL_AI_URL", "http://127.0.0.1:9")       # nothing listens there
    localai.reset()
    assert _help() is None
    assert not localai.enabled()                                  # the rest of the run does not wait again
    localai.reset()


def test_at_most_a_few_calls_per_run(ollama):
    ollama.answer = {"reads_as": "other", "summary": "x", "suggested_reply": "Hi.\n\nRavik"}
    for _ in range(localai.MAX_CALLS + 5):
        _help()
    assert len(ollama.seen) == localai.MAX_CALLS
