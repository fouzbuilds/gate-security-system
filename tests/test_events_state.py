# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Entry/exit consistency: a repeated ENTRY or an EXIT with no ENTRY is still recorded, but it is flagged with an
alert, never overwrites the stay start, and the stay time of the later EXIT is correct. Also: retention purge
leaves no 'phantom inside' vehicle."""
import database
import main
from test_events import BOX, cross, plate_img  # noqa: F401  (reuses the project's own crossing simulator)

import pytest

T = 60_000


@pytest.fixture(scope="module", autouse=True)
def owners(admin):
    r = admin.post("/api/faculty", json={"full_name": "State Tester", "employee_id": "ST-1", "department": "Law", "designation": "Staff",
                                         "vehicles": [{"plate": "STM-100", "type": "Car"}, {"plate": "STM-200", "type": "Car"},
                                                      {"plate": "STM-300", "type": "Car"}]})
    assert r.status_code == 200, r.text


def _alerts_of(ev):
    return [a for a in database.list_alerts(limit=500) if a["event_id"] == ev["id"]]


def test_consistent_entry_then_exit_raises_no_alert():
    a = cross("STM-100", "ENTRY")
    b = cross("STM-100", "EXIT")
    assert a["alert_id"] is None and b["alert_id"] is None


def test_repeated_entry_is_flagged_and_keeps_original_since():
    first = cross("STM-200", "ENTRY")
    since = database.get_state("STM-200")["since"]
    second = cross("STM-200", "ENTRY")
    assert second["status"] == "MATCHED" and second["alert_id"]                      # still recorded + flagged
    al = _alerts_of(second)
    assert al and al[0]["type"] == "Entry/Exit Mismatch" and al[0]["severity"] == "a" and al[0]["status"] == "ACTIVE"
    assert database.get_state("STM-200")["since"] == since                          # not overwritten
    ex = cross("STM-200", "EXIT")
    assert ex["stay_ms"] >= second["ts"] - first["ts"] and ex["alert_id"] is None   # stay counted from the FIRST entry


def test_exit_without_entry_is_flagged_and_stays_outside():
    ev = cross("STM-300", "EXIT")
    assert ev["status"] == "MATCHED" and ev["stay_ms"] is None and ev["alert_id"]
    assert _alerts_of(ev)[0]["type"] == "Entry/Exit Mismatch"
    assert database.get_state("STM-300")["inside"] == 0


def test_unknown_and_unclear_never_get_the_mismatch_alert():
    u = cross("QQQ-777", "EXIT")
    assert u["status"] == "UNKNOWN" and _alerts_of(u)[0]["type"] == "Unknown Vehicle"


def test_recompute_state_keeps_first_entry_of_the_stay():
    p = "STM-RC1"
    t0 = database.now_ms() - 10 * T
    database.record_event(t0, p, "Car", "ENTRY", "MATCHED", owner="x")
    database.record_event(t0 + T, p, "Car", "ENTRY", "MATCHED", owner="x")
    with database.get_conn() as c:
        database.recompute_state(p, c)
    st = database.get_state(p)
    assert st["inside"] == 1 and st["since"] == t0


def test_correction_stay_uses_first_entry_of_the_stay():
    p = "STM-RC2"
    t0 = database.now_ms() - 10 * T
    database.record_event(t0, p, "Car", "ENTRY", "MATCHED", owner="x")
    database.record_event(t0 + T, p, "Car", "ENTRY", "MATCHED", owner="x")
    eid, stay = database.record_event(t0 + 2 * T, p, "Car", "EXIT", "MATCHED", owner="x")
    assert stay == 2 * T
    database.correct_event(eid, p, "Car", "MATCHED", "x", None, None)               # the correction path recomputes the stay
    assert database.get_event(eid)["stay_ms"] == 2 * T


def test_retention_purge_leaves_no_phantom_inside():
    p = "STM-PUR"
    old = database.now_ms() - 40 * 86400000
    database.record_event(old, p, "Car", "ENTRY", "MATCHED", owner="x")
    assert database.get_state(p)["inside"] == 1
    database.purge_by_retention(30, 0)
    assert database.query_events(plate=p)[1] == 0
    assert database.get_state(p) is None
