# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Recognition events: entry/exit, unknown, unreadable, pictures, corrections, decisions, alerts
(SRS FR-01, FR-04, FR-06, FR-07, FR-09, FR-10..19, FR-25, FR-40, AT-01..AT-07, AT-15)."""
import os
import time

import numpy as np
import pytest
from conftest import new_frame

import database
import main

BOX = (200, 100, 450, 300)


def plate_img():
    return np.full((40, 140, 3), 235, np.uint8)


def cross(plate, direction="ENTRY", vtype="Car", conf=0.93, source="camera", last_seen=None, crop=True):
    """Simulate one vehicle crossing the gate line, exactly as ai_worker does."""
    before = database.query_events(limit=1)[0]
    main.handle_crossing(plate, vtype, conf, new_frame(), BOX, plate_img() if crop else None, direction, source, 42,
                         {} if last_seen is None else last_seen, 45)
    ev = database.query_events(limit=1)[0]
    assert ev and (not before or ev[0]["id"] != before[0]["id"]), "no event was saved"
    return ev[0][0] if isinstance(ev[0], list) else ev[0]


@pytest.fixture(scope="module", autouse=True)
def owners(admin):
    for emp, name, dept, plates_ in [("EV-1", "Evelyn Registered", "Law", [("EVT-100", "Car"), ("EVT-300", "Van")]),
                                     ("EV-2", "Edward Rider", "Arts", [("EVT-200", "Bike")])]:
        r = admin.post("/api/faculty", json={"full_name": name, "employee_id": emp, "department": dept, "designation": "Staff",
                                             "vehicles": [{"plate": p, "type": t} for p, t in plates_]})
        assert r.status_code == 200, r.text


def event_list(c, **params):
    r = c.get("/api/events", params=params)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- AT-01 / AT-02 / AT-03 / AT-07 ----------
def test_matched_vehicle_entry_then_exit(admin, guard):
    ev = cross("EVT-100", "ENTRY")
    assert ev["status"] == "MATCHED" and ev["direction"] == "ENTRY" and ev["owner"] == "Evelyn Registered"
    assert ev["department"] == "Law" and ev["employee_id"] == "EV-1" and ev["alert_id"] is None
    assert ev["source"] == "camera" and ev["process_ms"] == 42
    # the pictures were saved and only signed-in users can open them (FR-16, AT-01, NFR-05)
    r = guard.get(f"/api/events/{ev['id']}/image")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    assert guard.get(f"/api/events/{ev['id']}/image", params={"kind": "plate"}).status_code == 200
    from fastapi.testclient import TestClient
    assert TestClient(main.app).get(f"/api/events/{ev['id']}/image").status_code == 401
    dash = guard.get("/api/dashboard").json()
    assert any(v["plate"] == "EVT-100" and v["full_name"] == "Evelyn Registered" for v in dash["inside"])

    time.sleep(0.05)
    ex = cross("EVT-100", "EXIT")
    assert ex["direction"] == "EXIT" and ex["status"] == "MATCHED" and ex["stay_ms"] is not None and ex["stay_ms"] >= 0
    assert ex["id"] != ev["id"]                                                              # separate records (FR-18, AT-07)
    assert not any(v["plate"] == "EVT-100" for v in guard.get("/api/dashboard").json()["inside"])


def test_exit_right_after_entry_is_not_swallowed_by_duplicate_filter():
    seen = {}
    a = cross("EVT-300", "ENTRY", "Van", last_seen=seen)
    b = cross("EVT-300", "EXIT", "Van", last_seen=seen)
    assert a["direction"] == "ENTRY" and b["direction"] == "EXIT"


def test_same_plate_same_direction_is_filtered_inside_the_window():
    seen = {}
    cross("EVT-200", "ENTRY", "Bike", last_seen=seen)
    n = database.query_events()[1]
    main.handle_crossing("EVT-200", "Bike", 0.9, new_frame(), BOX, None, "ENTRY", "camera", 1, seen, 45)
    assert database.query_events()[1] == n
    cross("EVT-200", "EXIT", "Bike")                                                           # leave it outside again


def test_exit_without_entry_has_no_stay_and_is_outside():
    database.record_event(database.now_ms() - 10, "EVT-300", "Van", "ENTRY", "MATCHED", owner="x")   # make sure it is inside
    ev = cross("EVT-300", "EXIT", "Van")
    assert ev["status"] == "MATCHED"
    ex2 = cross("EVT-300", "EXIT", "Van")                                                      # second exit: not inside any more
    assert ex2["stay_ms"] is None
    assert database.get_state("EVT-300")["inside"] == 0


# ---------- AT-04 unknown ----------
def test_unknown_plate_is_saved_alerted_and_never_approved(admin, guard):
    ev = cross("ZZZ-999", "ENTRY")
    assert ev["status"] == "UNKNOWN" and ev["owner"] is None and ev["direction"] == "ENTRY" and ev["decision"] is None
    assert ev["alert_id"]
    a = next(x for x in guard.get("/api/alerts", params={"open": True}).json() if x["id"] == ev["alert_id"])
    assert a["type"] == "Unknown Vehicle" and a["severity"] == "r" and a["status"] == "ACTIVE" and a["event_id"] == ev["id"]
    assert not any(v["plate"] == "ZZZ-999" for v in guard.get("/api/dashboard").json()["inside"])   # unknown is never "inside/approved"
    assert guard.get(f"/api/evidence/{a['id']}").status_code == 200                            # FR-25 picture is kept
    d = guard.get("/api/dashboard").json()
    assert d["open_alerts_count"] >= 1 and d["unknown_today"] >= 1


def test_deactivated_vehicle_is_not_an_approved_match(admin):
    fid = admin.post("/api/faculty", json={"full_name": "Dormant Owner", "employee_id": "EV-9", "department": "X",
                                           "vehicles": [{"plate": "OLD-909", "type": "Car"}]}).json()["id"]
    admin.post(f"/api/faculty/{fid}/active", json={"active": False})
    ev = cross("OLD-909", "ENTRY")
    assert ev["status"] == "UNKNOWN"
    assert "deactivated" in database.get_alert(ev["alert_id"])["note"]


# ---------- AT-05 unreadable ----------
def test_unreadable_plate_asks_for_manual_check_and_is_never_a_match(guard):
    a = cross(None, "ENTRY", crop=False)
    b = cross(None, "ENTRY", crop=False)                                                       # two unreadable cars are two events
    assert a["id"] != b["id"] and a["status"] == b["status"] == "UNCLEAR" and a["plate"] == "-"
    al = database.get_alert(a["alert_id"])
    assert al["type"] == "Plate Unclear" and al["severity"] == "a"
    assert guard.get(f"/api/events/{a['id']}/image").status_code == 200                       # the vehicle picture is there to read by eye
    assert guard.get(f"/api/events/{a['id']}/image", params={"kind": "plate"}).status_code == 404


def test_event_source_is_tagged_for_test_video():
    ev = cross("TST-123", "ENTRY", source="test_video")
    assert ev["source"] == "test_video" and ev["is_demo"] == 1


# ---------- AT-06 corrections (FR-07, FR-09) ----------
def test_guard_correction_rematches_and_is_traceable(admin, guard):
    ev = cross("QQQ-111", "ENTRY", "Car")                                                      # misread of EVT-200
    assert ev["status"] == "UNKNOWN"
    r = guard.post(f"/api/events/{ev['id']}/correct", json={"plate": "evt 200", "vehicle_type": "Bike", "note": "checked photo"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "MATCHED" and out["owner"] == "Edward Rider"
    e = out["event"]
    assert e["plate"] == "EVT-200" and e["vehicle_type"] == "Bike" and e["corrected"] == 1 and e["original_plate"] == "QQQ-111"
    assert e["original_type"] == "Car" and e["status"] == "MATCHED"
    al = database.get_alert(ev["alert_id"])
    assert al["status"] == "CLEARED" and "EVT-200" in al["note"]                              # review queue stays consistent
    assert database.get_state("EVT-200")["inside"] == 1                                       # inside list follows the correction
    audit = [a for a in admin.get("/api/audit", params={"record_type": "event"}).json() if a["record_id"] == str(ev["id"])]
    assert audit and "QQQ-111" in audit[0]["old_value"] and "EVT-200" in audit[0]["new_value"] and audit[0]["username"] == "guard1"
    # second correction keeps the very first original
    r = guard.post(f"/api/events/{ev['id']}/correct", json={"plate": "NEW-777"})
    assert r.json()["status"] == "UNKNOWN"
    e = r.json()["event"]
    assert e["original_plate"] == "QQQ-111" and e["plate"] == "NEW-777"
    assert database.get_alert(ev["alert_id"])["status"] == "ACTIVE"                           # back in the queue
    assert database.get_state("EVT-200") is None or database.get_state("EVT-200")["inside"] == 0   # no longer inside


def test_unreadable_event_corrected_by_the_guard(guard):
    ev = cross(None, "EXIT", crop=False)
    r = guard.post(f"/api/events/{ev['id']}/correct", json={"plate": "EVT-100"})
    assert r.status_code == 200 and r.json()["status"] == "MATCHED"
    assert database.get_alert(ev["alert_id"])["status"] == "CLEARED"
    assert database.get_state("EVT-100")["inside"] == 0                                       # it was an EXIT


def test_vehicle_type_only_correction(guard):
    ev = cross("EVT-100", "ENTRY", "Bike", last_seen={})
    r = guard.post(f"/api/events/{ev['id']}/correct", json={"vehicle_type": "Car"})
    assert r.status_code == 200 and r.json()["event"]["vehicle_type"] == "Car" and r.json()["event"]["plate"] == "EVT-100"
    assert guard.post(f"/api/events/{ev['id']}/correct", json={"vehicle_type": "Car"}).status_code == 400   # nothing to change


def test_correction_validation(guard):
    ev = cross("VAL-111", "ENTRY")
    assert guard.post(f"/api/events/{ev['id']}/correct", json={"plate": "###"}).status_code == 400
    assert guard.post(f"/api/events/{ev['id']}/correct", json={"vehicle_type": "Truck"}).status_code == 422
    assert guard.post(f"/api/events/{ev['id']}/correct", json={}).status_code == 400
    assert guard.post("/api/events/99999/correct", json={"plate": "ABC-123"}).status_code == 404


def test_guard_correction_can_be_switched_off_by_the_admin(admin, guard):
    ev = cross("OFF-111", "ENTRY")
    assert admin.put("/api/settings", json={"guards_can_correct": False}).status_code == 200
    try:
        assert guard.get("/api/auth/me").json()["can_correct"] is False
        r = guard.post(f"/api/events/{ev['id']}/correct", json={"plate": "OFF-112"})
        assert r.status_code == 403
        assert admin.post(f"/api/events/{ev['id']}/correct", json={"plate": "OFF-112"}).status_code == 200   # admin still can
    finally:
        admin.put("/api/settings", json={"guards_can_correct": True})
    assert guard.get("/api/auth/me").json()["can_correct"] is True


def test_legacy_manual_plate_route_uses_the_same_logic(guard):
    ev = cross(None, "ENTRY", crop=False)
    r = guard.post(f"/api/alerts/{ev['alert_id']}/manual-plate", json={"plate": "EVT-200"})
    assert r.status_code == 200 and r.json()["matched_owner"] == "Edward Rider"
    assert guard.post(f"/api/alerts/99999/manual-plate", json={"plate": "EVT-200"}).status_code == 404


# ---------- FR-40: the guard decides ----------
def test_guard_decision_is_recorded_not_enforced(admin, guard):
    ev = cross("DEC-111", "ENTRY")
    assert guard.post(f"/api/events/{ev['id']}/decision", json={"decision": "REFERRED", "note": "sent to security office"}).status_code == 200
    e = guard.get(f"/api/events/{ev['id']}").json()
    assert e["decision"] == "REFERRED" and e["decision_by"] == "guard1" and e["decision_note"] == "sent to security office" and e["decision_at"]
    assert guard.post(f"/api/events/{ev['id']}/decision", json={"decision": "AUTO_APPROVE"}).status_code == 422
    assert guard.post("/api/events/99999/decision", json={"decision": "ALLOWED"}).status_code == 404
    assert e["status"] == "UNKNOWN"                                                           # a decision never turns unknown into matched


# ---------- listing / filters / paging ----------
def test_event_filters_and_paging(guard):
    total = event_list(guard, limit=1)["total"]
    assert total >= 10
    page1, page2 = event_list(guard, limit=5, offset=0), event_list(guard, limit=5, offset=5)
    ids1, ids2 = [e["id"] for e in page1["items"]], [e["id"] for e in page2["items"]]
    assert len(ids1) == 5 and not set(ids1) & set(ids2) and page1["total"] == page2["total"] == total
    assert ids1 == sorted(ids1, reverse=True)                                                 # newest first
    assert all(e["direction"] == "EXIT" for e in event_list(guard, direction="EXIT")["items"])
    assert all(e["status"] == "UNCLEAR" for e in event_list(guard, status="UNCLEAR")["items"])
    assert all("EVT" in e["plate"] for e in event_list(guard, plate="evt")["items"])
    assert all(e["source"] == "test_video" for e in event_list(guard, source="test_video")["items"])
    assert all(e["vehicle_type"] == "Bike" for e in event_list(guard, type="Bike")["items"])
    assert all("Edward" in e["owner"] for e in event_list(guard, owner="edward")["items"])
    now = database.now_ms()
    assert event_list(guard, start=now + 10_000)["total"] == 0 and event_list(guard, end=now + 10_000)["total"] == total
    for bad in ({"direction": "SIDEWAYS"}, {"status": "X"}, {"type": "Truck"}, {"source": "tv"}):
        assert guard.get("/api/events", params=bad).status_code == 400, bad
    assert len(event_list(guard, limit=500)["items"]) <= 500
    assert guard.get("/api/events", params={"limit": 100000}).status_code == 200              # clamped, not an error


def test_event_detail_has_history_and_alert_log(guard):
    ev = cross("EVT-100", "ENTRY", last_seen={})
    d = guard.get(f"/api/events/{ev['id']}").json()
    assert d["history"] and d["history"][0]["plate"] == "EVT-100" and "image_path" not in d
    unk = cross("HIS-111", "ENTRY")
    d2 = guard.get(f"/api/events/{unk['id']}").json()
    assert d2["alert"]["type"] == "Unknown Vehicle" and d2["alert_log"][0]["action"] == "Raised"


def test_image_route_cannot_be_tricked_into_leaking_files(guard):
    ev = cross("LEAK-11", "ENTRY")
    with database.get_conn() as c:
        c.execute("UPDATE events SET image_path=? WHERE id=?", ("../../../../etc/passwd", ev["id"]))
    assert guard.get(f"/api/events/{ev['id']}/image").status_code == 404
    with database.get_conn() as c:
        c.execute("UPDATE events SET image_path=? WHERE id=?", ("/etc/passwd", ev["id"]))
    assert guard.get(f"/api/events/{ev['id']}/image").status_code == 404


# ---------- alerts queue (UC-04) ----------
def test_alert_workflow(admin, guard):
    ev = cross("ALR-111", "ENTRY")
    aid = ev["alert_id"]
    assert guard.patch(f"/api/alerts/{aid}", json={"status": "INVESTIGATING", "note": "asked the driver"}).status_code == 200
    assert guard.patch(f"/api/alerts/{aid}", json={"status": "BOGUS"}).status_code == 422
    assert guard.patch(f"/api/alerts/{aid}", json={"mark_suspicious": True}).status_code == 200
    a = database.get_alert(aid)
    assert a["status"] == "INVESTIGATING" and a["type"] == "Suspicious Event" and a["note"] == "asked the driver"
    assert guard.patch(f"/api/alerts/{aid}", json={"status": "CLEARED"}).status_code == 200
    actions = [x["action"] for x in guard.get(f"/api/alerts/{aid}/log").json()]
    assert actions[0] == "Raised" and "Investigating" in actions and "Cleared" in actions and "Marked suspicious" in actions
    assert guard.patch("/api/alerts/99999", json={"status": "CLEARED"}).status_code == 404
    assert aid not in [x["id"] for x in guard.get("/api/alerts", params={"open": True}).json()]
    assert guard.get("/api/alerts", params={"status": "NOPE"}).status_code == 400


def test_no_endpoint_can_open_the_gate_or_auto_approve(admin):
    """AT-15 / NFR-14: NPRS only records; there is no route that approves, opens or closes anything."""
    for route in main.app.routes:
        path = getattr(route, "path", "").lower()
        assert not any(w in path for w in ("approve", "open-gate", "open_gate", "gate/open", "barrier", "allow-entry")), path
