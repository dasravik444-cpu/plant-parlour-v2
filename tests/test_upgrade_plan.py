"""17 Dec 2026 upgrade of Plant Parlour: the careful sending plan (pp plan safe), replies per kind of business, a longer
morning search on the laptop, showrooms as a new kind of client. Offline, nothing is sent."""
from __future__ import annotations

import importlib

from leadgen import tablet
from leadgen.config import load_config
from leadgen.outreach.engine import SAFE_PLAN, Outreach
from leadgen.outreach.store import OutreachStore


def test_pp_plan_writes_the_setting(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PP_HOME", str(tmp_path))
    p = tablet.paths()
    p["home"].mkdir(parents=True, exist_ok=True)
    assert tablet.main(["plan", "safe"]) == 0
    assert tablet.read_settings(p["settings"])["SENDING_PLAN"] == "safe"
    assert tablet.main(["plan"]) == 0 and "Sending plan: safe" in capsys.readouterr().out
    assert tablet.main(["plan", "normal"]) == 0
    assert "SENDING_PLAN" not in tablet.read_settings(p["settings"])
    assert "SENDING_PLAN" in tablet.PASSED_TO_JOBS


def test_safe_plan_limits(monkeypatch):
    cfg = load_config("config/plant-parlour.toml")
    monkeypatch.setenv("SENDING_PLAN", "safe")
    o = Outreach(cfg, OutreachStore(":memory:"), use_sheet=False, live=False)
    assert o.o["email"]["max_per_day"] == 40 and o.o["email"]["start_per_day"] == 10
    monkeypatch.delenv("SENDING_PLAN")
    o = Outreach(cfg, OutreachStore(":memory:"), use_sheet=False, live=False)
    assert o.o["email"]["max_per_day"] == 350
    assert SAFE_PLAN["max_per_day"] <= 40


def test_replies_by_kind(tmp_path):
    db = tmp_path / "outreach.sqlite"
    st = OutreachStore(str(db))
    st.conn.execute("ALTER TABLE threads DROP COLUMN kind")           # a memory from before the upgrade
    st.conn.close()
    st = OutreachStore(str(db))
    now = 1_800_000_000.0
    for i, kind in enumerate(["Cafe", "Cafe", "Hotel / Resort"]):
        st.conn.execute("INSERT INTO threads(email,lead_key,stage,step,first_sent,updated_at,kind) VALUES(?,?,?,?,?,?,?)",
                        (f"a{i}@x{i}.in", f"k{i}", "active", 1, now - 3600, now, kind))
    st.conn.execute("INSERT INTO replies(email,lead_key,kind,received_at) VALUES('a2@x2.in','k2','positive',?)", (now,))
    st.close() if hasattr(st, "close") else st.conn.close()
    lines = tablet.kind_lines(db, now)
    assert lines[0].strip().startswith("Replies by kind of business")
    assert "    Hotel / Resort: 1 of 1 (100%)" in lines and "    Cafe: 0 of 2 (0%)" in lines


def test_laptop_searches_longer(monkeypatch):
    monkeypatch.setenv("ROBOT_HOST", "laptop")
    t = importlib.reload(tablet)
    try:
        assert t.JOBS["daily"].steps[0] == ["run", "--budget-minutes", "180"] and t.JOBS["daily"].timeout_min == 290
    finally:
        monkeypatch.delenv("ROBOT_HOST")
        t = importlib.reload(tablet)
    assert t.JOBS["daily"].steps[0] == ["run", "--budget-minutes", "120"] and t.JOBS["daily"].timeout_min == 200


def test_showrooms_are_a_kind_of_client():
    cfg = load_config("config/plant-parlour.toml")
    show = next(c for c in cfg["categories"] if c["key"] == "showroom")
    assert show["overture"] and show["osm"] and "tanishq" in cfg["filters"]["exclude_chains"]
