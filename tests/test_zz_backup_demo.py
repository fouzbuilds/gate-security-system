# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Backup / restore and demo data (SRS FR-37, FR-39, OI-09, AT-12, AT-14). Runs last: a restore signs everybody out."""
import json

import pytest
from conftest import ADMIN_PW, make_client, new_frame

import database
import main


def fresh_admin():
    c = make_client()
    r = c.post("/api/auth/login", json={"username": "admin", "password": ADMIN_PW})
    assert r.status_code == 200, r.text
    return c


def upload(c, payload, name="gate-backup.json"):
    raw = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
    return c.post("/api/restore", files={"file": (name, raw if isinstance(raw, bytes) else raw.encode(), "application/json")})


# ---------- demo data (FR-37, FR-39, AT-14) ----------
def test_demo_data_load_use_and_remove(admin, guard):
    assert guard.post("/api/demo/load").status_code == 403 and guard.post("/api/demo/remove").status_code == 403
    before_f = len(admin.get("/api/faculty", params={"limit": 1000}).json())
    r = admin.post("/api/demo/load")
    # ABC-123 and ICT-21-345 already belong to real test owners from earlier tests, so the demo never overwrites them:
    # 14 demo vehicles on a fresh database, 12 here; an owner whose only plate is taken is skipped, never left empty.
    assert r.status_code == 200 and r.json() == {"ok": True, "faculty": 11, "vehicles": 12}
    again = admin.post("/api/demo/load").json()
    assert again["faculty"] == 0 and again["vehicles"] == 0                                       # no duplicates when pressed twice
    assert admin.get("/api/demo").json()["vehicles"] == 12
    demo_owner = next(f for f in admin.get("/api/faculty", params={"q": "DEMO-001"}).json())
    assert "Demo" in demo_owner["full_name"] and demo_owner["employee_id"] == "DEMO-001"
    # a demo vehicle is recognised like any other, and its event is marked as demo
    main.handle_crossing("SAU-5341", "Car", 0.9, new_frame(), (200, 100, 450, 300), None, "ENTRY", "test_video", 5, {}, 45)
    main.handle_crossing("NOT-REAL", "Car", 0.9, new_frame(), (200, 100, 450, 300), None, "ENTRY", "test_video", 5, {}, 45)
    assert database.query_events(plate="SAU-5341")[0][0]["status"] == "MATCHED"
    real_before = database.query_events(source="camera")[1]
    n_alerts_before = database.count_open_alerts()
    r = admin.post("/api/demo/remove")                                                            # AT-14: removed before live use
    assert r.status_code == 200 and r.json()["faculty"] == 11 and r.json()["vehicles"] == 12 and r.json()["events"] >= 2
    assert admin.get("/api/demo").json() == {"faculty": 0, "vehicles": 0, "events": 0}
    assert database.find_vehicle("SAU-5341", active_only=False) is None
    assert database.query_events(source="test_video")[1] == 0
    assert database.query_events(source="camera")[1] == real_before                               # real events untouched
    assert len(admin.get("/api/faculty", params={"limit": 1000}).json()) == before_f              # real owners untouched
    assert database.count_open_alerts() < n_alerts_before                                         # test alerts are gone too
    assert not any(v["plate"] == "SAU-5341" for v in admin.get("/api/dashboard").json()["inside"])


# ---------- backup / restore ----------
def test_backup_contents(admin):
    r = admin.get("/api/backup")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    b = r.json()
    assert b["app"] == "ugvs" and b["v"] == 2
    assert set(b["data"]) == set(database.ALL_TABLES)
    assert "sessions" not in b["data"]
    assert "smtp_pass" not in {s["key"] for s in b["data"]["settings"]}
    assert any(u["username"] == "admin" for u in b["data"]["users"])


def test_restore_round_trip_and_everyone_signs_in_again(admin):
    backup = admin.get("/api/backup").json()
    n_before = len(database.list_faculty(limit=1000))
    admin.post("/api/faculty", json={"full_name": "Added After Backup", "employee_id": "ZZ-1", "department": "X",
                                     "vehicles": [{"plate": "AFT-111", "type": "Car"}]})
    assert len(database.list_faculty(limit=1000)) == n_before + 1
    r = upload(admin, backup)
    assert r.status_code == 200, r.text
    assert len(database.list_faculty(limit=1000)) == n_before and database.find_vehicle("AFT-111") is None
    assert admin.get("/api/auth/me").status_code == 401                                           # sessions were cleared (restored accounts may differ)
    c = fresh_admin()
    assert c.get("/api/dashboard").status_code == 200
    assert c.get("/api/settings").json()["timezone"] == "Asia/Karachi"                            # settings came back too


def test_restore_rejects_bad_files_and_changes_nothing():
    c = fresh_admin()
    good = c.get("/api/backup").json()
    snapshot = json.dumps(database.export_all(), sort_keys=True, default=str)

    def unchanged():
        assert json.dumps(database.export_all(), sort_keys=True, default=str) == snapshot

    assert upload(c, b"this is not json").status_code == 400
    assert upload(c, {"hello": "world"}).status_code == 400
    assert upload(c, {"app": "other", "data": {}}).status_code == 400
    assert upload(c, json.dumps([1, 2, 3])).status_code == 400
    unchanged()

    evil = json.loads(json.dumps(good))                                                           # SQL injection through a column name
    evil["data"]["vehicles"].append({"plate": "EVL-111", "type": "Car", "owner": "x", "id) VALUES(1);DROP TABLE users;--": 1})
    r = upload(c, evil)
    assert r.status_code == 400 and "unknown columns" in r.text
    unchanged()

    no_admin = json.loads(json.dumps(good))                                                       # would lock everyone out
    for u in no_admin["data"]["users"]:
        u["role"] = "Guard"
    r = upload(c, no_admin)
    assert r.status_code == 400 and "Admin" in r.text
    unchanged()

    broken = json.loads(json.dumps(good))                                                         # fails half way: must roll back
    broken["data"]["vehicles"].append({"plate": "BRK-111", "type": "Hoverboard", "owner": "x"})
    assert upload(c, broken).status_code == 400
    unchanged()
    assert c.get("/api/dashboard").status_code == 200                                             # the session is still valid: nothing happened


def test_old_version_backup_is_upgraded(tmp_path):
    """A backup made by the previous app version (Operator role, owners as plain text, kind column)."""
    c = fresh_admin()
    v1 = {"app": "ugvs", "v": 1, "data": {
        "users": [{"id": 1, "username": "admin", "password_hash": database.get_user_by_username("admin")["password_hash"], "role": "Admin",
                   "enabled": 1, "must_change_password": 0, "created_at": 1, "last_login": None},
                  {"id": 2, "username": "oldguard", "password_hash": "x", "role": "Operator", "enabled": 1, "must_change_password": 0,
                   "created_at": 1, "last_login": None}],
        "vehicles": [{"id": 1, "plate": "OLD-111", "type": "Car", "owner": "Old Owner", "phone": "0300", "created_at": 5, "updated_at": 5},
                     {"id": 2, "plate": "OLD-222", "type": "Van", "owner": "Old Owner", "phone": "0300", "created_at": 5, "updated_at": 5}],
        "vehicle_state": [{"plate": "OLD-111", "inside": 1, "since": 1000}],
        "events": [{"id": 1, "ts": 1000, "plate": "OLD-111", "vehicle_type": "Car", "kind": "ENTRY", "owner": "Old Owner", "confidence": 0.9},
                   {"id": 2, "ts": 2000, "plate": "QQQ-111", "vehicle_type": "Car", "kind": "UNKNOWN", "owner": None, "confidence": 0.8}],
        "alerts": [], "alert_log": [], "audit_log": [], "reports": [],
        "settings": [{"key": "retain_normal_days", "value": "7"}, {"key": "theme", "value": "dark"}]}}
    r = upload(c, v1)
    assert r.status_code == 200, r.text
    assert {u["username"]: u["role"] for u in database.list_users()} == {"admin": "Admin", "oldguard": "Guard"}
    f = database.list_faculty()
    assert len(f) == 1 and f[0]["full_name"] == "Old Owner" and sorted(v["plate"] for v in f[0]["vehicles"]) == ["OLD-111", "OLD-222"]
    ev = {e["plate"]: e for e in database.query_events()[0]}
    assert ev["OLD-111"]["direction"] == "ENTRY" and ev["OLD-111"]["status"] == "MATCHED"
    assert ev["QQQ-111"]["direction"] is None and ev["QQQ-111"]["status"] == "UNKNOWN"
    assert database.get_setting("retain_events_days") == "0"                                      # the old 7-day auto-delete is gone
    assert [r["plate"] for r in database.all_inside()] == ["OLD-111"]                           # the inside list came back with the backup
