"""The owner, 18 Dec 2026: Plant Parlour e-mails, follow-ups too, only 9 AM - 5 PM India time, Monday to Saturday; one due
outside those hours waits for the next run inside them, and the day's limit still goes out."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from test_outreach import IST, Clock, SmtpWorld, cfg_with, lead, runner, sheet_with, ts

from leadgen import tablet
from leadgen.config import load_config
from leadgen.outreach.store import OutreachStore

ROOT = Path(__file__).resolve().parent.parent


def test_the_campaign_sends_9_to_5_monday_to_saturday_and_the_tablet_runs_inside_those_hours():
    e = load_config(str(ROOT / "config" / "plant-parlour.toml"))["outreach"]["email"]
    assert (e["window_start"], e["window_end"]) == ("09:00", "17:00")
    assert e["days"] == ["mon", "tue", "wed", "thu", "fri", "sat"]
    assert tablet.OUTREACH_TIMES == ["09:11", "10:11", "11:11", "12:11", "13:11", "14:11", "15:11", "16:11"]
    assert tablet.JOBS["outreach"].weekdays == (0, 1, 2, 3, 4, 5)


def test_a_week_of_hourly_runs_sends_only_9_to_5_and_the_whole_day_s_limit(tmp_path):
    leads = [lead(i, f"Shop {i}", email=f"hi@shop{i}.in", priority="High") for i in range(1, 400)]
    _sess, client = sheet_with(leads)
    clock, log = Clock(ts(2026, 12, 14, 0, 11)), []
    smtp = SmtpWorld(fail=lambda msg: log.append((clock.t, msg["To"])))
    store = OutreachStore(str(tmp_path / "o.sqlite"))
    cfg = cfg_with(start_per_day=40, step=0, max_per_day=40, max_per_run=60, min_gap_seconds=30, max_gap_seconds=80,
                   run_budget_minutes=50, window_start="09:00", window_end="17:00", follow_up_days=[4],
                   days=["mon", "tue", "wed", "thu", "fri", "sat"])
    for d in range(7):                                       # Monday 14 to Sunday 20 December, a run every hour
        day = datetime(2026, 12, 14, tzinfo=IST) + timedelta(days=d)
        for h in range(24):
            clock.t = max(clock.t, ts(day.year, day.month, day.day, h, 11))
            runner(cfg, store, client, clock, smtp).run()
    times = [datetime.fromtimestamp(t, IST) for t, to in log if to != "owner@example.com"]
    assert times
    for t in times:
        assert t.weekday() != 6 and "09:00" <= t.strftime("%H:%M") < "17:00", t
    per_day = {}
    for t in times:
        per_day[t.date()] = per_day.get(t.date(), 0) + 1
    assert sorted(per_day.values())[0] >= 39 and len(per_day) == 6      # the day's 40 on each of the 6 days
