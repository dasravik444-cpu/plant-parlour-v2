"""Plant Parlour's sending hours (the owner, 18-19 Dec 2026), India time, Monday to Saturday: about 72% of the day's
e-mails between 9 AM and 5 PM; follow-ups and what is left over 7-9 AM and 5-8 PM; nothing at night or on Sunday; the
daily limit unchanged."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from test_outreach import IST, Clock, SmtpWorld, cfg_with, lead, runner, sheet_with, ts

from leadgen import tablet
from leadgen.config import load_config
from leadgen.outreach.engine import edge_weight
from leadgen.outreach.store import OutreachStore

ROOT = Path(__file__).resolve().parent.parent


def test_the_campaign_s_hours_and_the_tablet_s_runs():
    e = load_config(str(ROOT / "config" / "plant-parlour.toml"))["outreach"]["email"]
    assert (e["window_start"], e["window_end"], e["edge_start"], e["edge_end"], e["core_share"]) == \
        ("09:00", "17:00", "07:00", "20:00", 0.72)
    assert e["days"] == ["mon", "tue", "wed", "thu", "fri", "sat"]
    assert abs(8 / (8 + 5 * edge_weight(e)) - 0.72) < 1e-9
    assert tablet.OUTREACH_TIMES == [f"{h:02d}:11" for h in range(7, 20)]
    assert tablet.JOBS["outreach"].weekdays == (0, 1, 2, 3, 4, 5)


def test_a_week_of_hourly_runs_most_in_9_to_5_and_the_whole_day_s_limit(tmp_path):
    leads = [lead(i, f"Shop {i}", email=f"hi@shop{i}.in", priority="High") for i in range(1, 400)]
    _sess, client = sheet_with(leads)
    clock, log = Clock(ts(2026, 12, 14, 0, 11)), []
    smtp = SmtpWorld(fail=lambda msg: log.append((clock.t, msg["To"])))
    store = OutreachStore(str(tmp_path / "o.sqlite"))
    cfg = cfg_with(start_per_day=40, step=0, max_per_day=40, max_per_run=60, min_gap_seconds=30, max_gap_seconds=80,
                   run_budget_minutes=50, window_start="09:00", window_end="17:00", edge_start="07:00",
                   edge_end="20:00", core_share=0.72, follow_up_days=[4], days=["mon", "tue", "wed", "thu", "fri", "sat"])
    for d in range(7):                                       # Monday 14 to Sunday 20 December, a run every hour
        day = datetime(2026, 12, 14, tzinfo=IST) + timedelta(days=d)
        for h in range(24):
            clock.t = max(clock.t, ts(day.year, day.month, day.day, h, 11))
            runner(cfg, store, client, clock, smtp).run()
    times = [datetime.fromtimestamp(t, IST) for t, to in log if to != "owner@example.com"]
    assert times
    core, per_day = 0, {}
    for t in times:
        assert t.weekday() != 6 and "07:00" <= t.strftime("%H:%M") < "20:00", t
        core += "09:00" <= t.strftime("%H:%M") < "17:00"
        per_day[t.date()] = per_day.get(t.date(), 0) + 1
    assert 0.65 <= core / len(times) <= 0.8, core / len(times)
    assert sorted(per_day.values())[0] >= 39 and len(per_day) == 6      # the day's 40 on each of the 6 days
