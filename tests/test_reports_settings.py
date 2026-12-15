# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Reports, settings, retention, test video (SRS FR-28..30, FR-36, NFR-12, AT-10, OI-05, OI-10)."""
import csv
import io
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import cv2
import numpy as np
import pytest
from conftest import new_frame

import database
import main

PKT = ZoneInfo("Asia/Karachi")


def ts(y, m, d, hh, mm):
    return int(datetime(y, m, d, hh, mm, tzinfo=PKT).timestamp() * 1000)


@pytest.fixture(scope="module", autouse=True)
def report_data(admin):
    admin.post("/api/faculty", json={"full_name": "=HYPERLINK(\"http://evil\")", "employee_id": "R-1", "department": "@Sales",
                                     "vehicles": [{"plate": "RPT-100", "type": "Car"}]})
    rec = database.record_event
    veh = database.find_vehicle("RPT-100")
    link = dict(owner="=HYPERLINK(\"http://evil\")", faculty_id=veh["faculty_id"], vehicle_id=veh["id"])
    rec(ts(2031, 11, 20, 23, 30), "RPT-100", "Car", "ENTRY", "MATCHED", **link)   # late evening, 20th
    rec(ts(2031, 11, 21, 0, 30), "RPT-100", "Car", "EXIT", "MATCHED", **link)     # just after midnight, 21st
    rec(ts(2031, 11, 21, 9, 0), "UNK-555", "Bike", "ENTRY", "UNKNOWN")
    rec(ts(2031, 11, 21, 9, 5), "-", "Car", "ENTRY", "UNCLEAR")
    rec(ts(2031, 11, 21, 9, 10), "TST-001", "Car", "ENTRY", "UNKNOWN", source="test_video", is_demo=True)
    rec(ts(2031, 10, 31, 23, 59), "OLD-001", "Car", "ENTRY", "UNKNOWN")
    rec(ts(2031, 12, 1, 0, 0), "NEW-001", "Car", "ENTRY", "UNKNOWN")


def report(c, **p):
    r = c.get("/api/reports/activity", params=p)
    assert r.status_code == 200, r.text
    return r.json()


def test_daily_report_uses_the_local_day_not_utc(guard):
    rep = report(guard, period="day", value="2031-11-21")
    plates = [r["plate"] for r in rep["rows"]]
    assert "RPT-100" in plates and plates.count("RPT-100") == 1                 # only the 00:30 exit; the 23:30 entry belongs to the 20th
    assert [r["direction"] for r in rep["rows"] if r["plate"] == "RPT-100"] == ["EXIT"]
    assert rep["rows"][0]["time"] == "00:30:00" and rep["rows"][0]["date"] == "2031-11-21"
    day20 = report(guard, period="day", value="2031-11-20")
    assert [r["plate"] for r in day20["rows"]] == ["RPT-100"] and day20["rows"][0]["time"] == "23:30:00"


def test_report_fields_and_totals(guard):
    rep = report(guard, period="day", value="2031-11-21")
    t = rep["totals"]
    assert (t["total"], t["entries"], t["exits"], t["matched"], t["unknown"], t["unclear"]) == (4, 3, 1, 1, 2, 1)
    assert t["unique_vehicles"] == 1 and t["by_type"] == {"Car": 3, "Bike": 1}
    row = next(r for r in rep["rows"] if r["plate"] == "UNK-555")
    assert row["status"] == "UNKNOWN" and row["vehicle_type"] == "Bike" and row["direction"] == "ENTRY"
    assert next(r for r in rep["rows"] if r["status"] == "UNCLEAR")["plate"] == ""                # no fake "-" plate in reports
    only_real = report(guard, period="day", value="2031-11-21", include_test="false")
    assert only_real["totals"]["total"] == 3 and all(r["source"] == "camera" for r in only_real["rows"])


def test_monthly_report(guard):
    nov = report(guard, period="month", value="2031-11")
    assert nov["totals"]["total"] == 5 and {r["date"][:7] for r in nov["rows"]} == {"2031-11"}
    assert report(guard, period="month", value="2031-10")["totals"]["total"] == 1                # 23:59 on the 31st stays in October
    assert report(guard, period="month", value="2031-12")["totals"]["total"] == 1                # midnight on the 1st is December
    assert report(guard, period="month", value="2025-01")["rows"] == []                          # empty report, not an error


@pytest.mark.parametrize("params", [{"period": "day", "value": "2031-13-01"}, {"period": "day", "value": "yesterday"},
                                    {"period": "month", "value": "2031-00"}, {"period": "month", "value": "2031-11-21"}])
def test_bad_dates_are_rejected(guard, params):
    assert guard.get("/api/reports/activity", params=params).status_code == 400
    assert guard.get("/api/reports/activity.csv", params=params).status_code == 400
    assert guard.get("/api/reports/activity", params={"period": "year", "value": "2026"}).status_code == 422


def test_csv_report_is_safe_for_excel(guard):
    r = guard.get("/api/reports/activity.csv", params={"period": "day", "value": "2031-11-20"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and "2031-11-20" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeff")                                                                # BOM: Excel shows Urdu names right
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert rows[0][:4] == ["Date", "Time", "Plate", "Owner"]
    data = rows[1]
    assert data[3].startswith("'=HYPERLINK")                                                        # formula neutralised
    full = guard.get("/api/reports/activity.csv", params={"period": "day", "value": "2031-11-21"}).content.decode().lstrip("\ufeff")
    body = list(csv.reader(io.StringIO(full)))
    unreadable = next(r for r in body if r[7:9] == ["Entry", "Unreadable"])
    assert unreadable[2] == "(unreadable)" and unreadable[3] == "Not registered"
    assert any(r and r[0] == "Totals" for r in body)
    for r in body[1:]:
        for cell in r:
            assert not cell.startswith(("=", "+", "@")), cell
    assert any(c.startswith("'@Sales") for rr in rows for c in rr)


def test_stored_daily_reports(admin, guard):
    assert admin.post("/api/reports/generate", json={"date": "2031-11-21"}).status_code == 200
    assert admin.post("/api/reports/generate", json={"date": "2031-11-21"}).status_code == 200      # regenerate: replaces, no "once a day" limit
    lst = [r for r in admin.get("/api/reports").json() if r["date"] == "2031-11-21"]
    assert len(lst) == 1 and lst[0]["row_count"] == 4 and lst[0]["sent"] == 0 and "No recipient" in lst[0]["fail_reason"]
    d = admin.get(f"/api/reports/{lst[0]['id']}/download")
    assert d.status_code == 200 and "UNK-555" in d.text
    assert admin.get("/api/reports/99999/download").status_code == 404
    assert admin.post("/api/reports/generate", json={"date": "2031-02-30"}).status_code == 400
    assert guard.post("/api/reports/generate", json={}).status_code == 403


# ---------- settings ----------
def test_settings_validation(admin):
    bad = [{"camera_url": "ftp://x"}, {"camera_url": "javascript:alert(1)"}, {"dedupe_seconds": 1}, {"dedupe_seconds": 99999},
           {"retain_events_days": -1}, {"retain_images_days": 99999}, {"idle_minutes": 0}, {"report_time": "25:00"},
           {"report_time": "7pm"}, {"timezone": "Mars/Base"}, {"line_position": 2}, {"line_position": 0}, {"smtp_port": 0},
           {"smtp_port": 70000}, {"report_recipients": "a@b.com, nonsense"}]
    for body in bad:
        assert admin.put("/api/settings", json=body).status_code == 400, body
    for body in ({"entry_direction": "left"}, {"theme": "purple"}):
        assert admin.put("/api/settings", json=body).status_code == 422, body
    good = {"camera_url": "rtsp://user:pw@10.0.0.5:554/stream1", "dedupe_seconds": 30, "idle_minutes": 15, "report_time": "18:30",
            "timezone": "Asia/Karachi", "line_position": 0.6, "entry_direction": "up", "report_recipients": "a@b.com, c@d.pk",
            "theme": "dark", "sound_alerts": False}
    assert admin.put("/api/settings", json=good).status_code == 200
    s = admin.get("/api/settings").json()
    assert s["camera_url"] == good["camera_url"] and s["dedupe_seconds"] == "30" and s["report_recipients"] == "a@b.com,c@d.pk"
    assert s["sound_alerts"] == "0" and s["entry_direction"] == "up" and s["line_position"] == "0.6"
    assert main.camera_obj._primary_url == good["camera_url"]                                       # camera re-read at once
    assert admin.put("/api/settings", json={"camera_url": "", "entry_direction": "down", "theme": "light", "sound_alerts": True,
                                            "line_position": 0.55}).status_code == 200


def test_mail_password_is_never_returned_or_wiped(admin, guard):
    assert admin.put("/api/settings", json={"smtp_host": "smtp.example.org", "smtp_user": "u", "smtp_pass": "s3cret-Pass"}).status_code == 200
    s = admin.get("/api/settings").json()
    assert "smtp_pass" not in s and s["smtp_pass_set"] is True
    assert admin.put("/api/settings", json={"smtp_pass": "", "smtp_port": 587}).status_code == 200   # blank box = keep
    assert database.get_setting("smtp_pass") == "s3cret-Pass"
    assert admin.put("/api/settings", json={"smtp_pass": "n3w-Pass-99"}).status_code == 200
    assert database.get_setting("smtp_pass") == "n3w-Pass-99"
    audit_text = admin.get("/api/audit", params={"limit": 500}).text
    assert "s3cret-Pass" not in audit_text and "n3w-Pass-99" not in audit_text                      # secrets never reach the audit log
    assert "smtp_pass" not in database.export_all()["settings"].__str__()                           # nor the backup file
    assert guard.get("/api/settings").status_code == 403


def test_timezone_setting_changes_the_day(admin):
    admin.put("/api/settings", json={"timezone": "UTC"})
    try:
        rep = report(admin, period="day", value="2031-11-21")
        assert rep["timezone"] == "UTC" and rep["totals"]["total"] != 4            # same events, different day boundaries
    finally:
        admin.put("/api/settings", json={"timezone": "Asia/Karachi"})


# ---------- retention (FR-36, OI-05) ----------
def _event_with_pictures(ts_ms, name):
    eid, _ = database.record_event(ts_ms, name, "Car", "ENTRY", "UNKNOWN")
    folder = os.path.join(main.EVENT_IMG_DIR, "ret")
    os.makedirs(folder, exist_ok=True)
    v, p = f"event_images/ret/{eid}_v.jpg", f"event_images/ret/{eid}_p.jpg"
    for rel in (v, p):
        open(os.path.join(main.DATA_DIR, rel), "wb").write(b"\xff\xd8x")
    database.set_event_images(eid, v, p)
    return eid, v, p


def test_retention_defaults_keep_everything():
    assert database.get_setting("retain_events_days") == "0" and database.get_setting("retain_images_days") == "0"
    assert database.purge_by_retention(0, 0) == (0, [])


def test_retention_deletes_old_pictures_then_old_records(admin):
    day = 86400000
    now = database.now_ms()
    old_id, ov, op = _event_with_pictures(now - 40 * day, "RET-OLD")
    mid_id, mv, mp = _event_with_pictures(now - 10 * day, "RET-MID")
    new_id, nv, np_ = _event_with_pictures(now - 1 * day, "RET-NEW")
    # pictures only: records stay, old pictures go
    deleted, paths = database.purge_by_retention(0, 30)
    assert deleted == 0 and main._delete_files(paths) >= 2
    assert not os.path.exists(os.path.join(main.DATA_DIR, ov)) and os.path.exists(os.path.join(main.DATA_DIR, mv))
    assert database.get_event(old_id)["image_path"] == "" and database.get_event(mid_id)["image_path"] == mv
    # records: older than 20 days are removed completely
    deleted, paths = database.purge_by_retention(20, 0)
    assert deleted >= 1
    main._delete_files(paths)
    assert database.get_event(old_id) is None and database.get_event(mid_id) is not None and database.get_event(new_id) is not None
    deleted, paths = database.purge_by_retention(5, 5)
    main._delete_files(paths)
    assert database.get_event(mid_id) is None and database.get_event(new_id) is not None
    assert not os.path.exists(os.path.join(main.DATA_DIR, mv)) and os.path.exists(os.path.join(main.DATA_DIR, nv))


def test_files_outside_the_data_folder_are_never_deleted(tmp_path):
    victim = tmp_path / "precious.txt"
    victim.write_text("keep me")
    assert main._delete_files(["../../../../" + str(victim).lstrip("/"), str(victim)]) == 0
    assert victim.exists()


# ---------- test video (kept for this version) ----------
def _tiny_video(path, frames=8):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
    for i in range(frames):
        f = np.full((120, 160, 3), i * 20, np.uint8)
        w.write(f)
    w.release()


def test_test_video_upload_rules(admin, guard, tmp_path):
    good = tmp_path / "clip.mp4"
    _tiny_video(good)
    assert guard.post("/api/settings/fallback-video", files={"file": ("clip.mp4", good.read_bytes(), "video/mp4")}).status_code == 403
    assert admin.post("/api/settings/fallback-video", files={"file": ("virus.exe", b"MZ", "application/octet-stream")}).status_code == 400
    assert admin.post("/api/settings/fallback-video", files={"file": ("fake.mp4", b"this is not a video at all", "video/mp4")}).status_code == 400
    assert not [f for f in os.listdir(main.FALLBACK_DIR) if f.endswith(".part")]                       # no leftovers
    old_limit = main.MAX_UPLOAD_MB
    main.MAX_UPLOAD_MB = 0
    try:
        r = admin.post("/api/settings/fallback-video", files={"file": ("clip.mp4", good.read_bytes(), "video/mp4")})
        assert r.status_code == 400 and "larger" in r.json()["detail"]
    finally:
        main.MAX_UPLOAD_MB = old_limit
    r = admin.post("/api/settings/fallback-video", files={"file": ("clip.mp4", good.read_bytes(), "video/mp4")})
    assert r.status_code == 200, r.text
    s = admin.get("/api/settings").json()
    assert s["fallback_video_set"] is True and s["fallback_video_name"].startswith("test_") and os.path.isfile(s["fallback_video"])
    first = s["fallback_video"]
    assert main.camera_obj._fallback_path == first
    # uploading again replaces (and deletes) the old copy: no disk filling up
    import time
    time.sleep(1.1)
    assert admin.post("/api/settings/fallback-video", files={"file": ("clip2.mp4", good.read_bytes(), "video/mp4")}).status_code == 200
    assert not os.path.exists(first)
    assert admin.delete("/api/settings/fallback-video").status_code == 200
    assert admin.get("/api/settings").json()["fallback_video_set"] is False
    assert [f for f in os.listdir(main.FALLBACK_DIR)] == []


def test_test_video_by_server_path(admin, tmp_path):
    good = tmp_path / "server.mp4"
    _tiny_video(good)
    assert admin.post("/api/settings/fallback-video-path", json={"path": str(tmp_path / "missing.mp4")}).status_code == 400
    assert admin.post("/api/settings/fallback-video-path", json={"path": "/etc/passwd"}).status_code == 400
    txt = tmp_path / "x.txt"; txt.write_text("hi")
    assert admin.post("/api/settings/fallback-video-path", json={"path": str(txt)}).status_code == 400
    assert admin.post("/api/settings/fallback-video-path", json={"path": str(good)}).status_code == 200
    assert admin.get("/api/settings").json()["fallback_video"] == str(good)
    assert admin.delete("/api/settings/fallback-video").status_code == 200
    assert good.exists()                                                                             # a file we do not own is never deleted


def test_camera_failure_is_visible_and_never_a_new_event(admin):
    """SRS 4.3 iv: a dead camera shows an error; the AI loop only reads real new frames."""
    import camera
    cam = camera.CameraManager()
    cam._set_status("error", "x")
    assert cam.frame_id == 0
    cam._set_placeholder("Camera error")
    assert cam.frame_id == 0                              # a placeholder is not a frame: the AI never counts it
    cam._set_frame(new_frame())
    assert cam.frame_id == 1
    d = admin.get("/api/dashboard").json()
    assert d["camera_status"] in ("idle", "connecting", "live", "reconnecting", "fallback", "error") and "system_error" in d
