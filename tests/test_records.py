# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Owner (faculty) and vehicle records, plate formats, photos, search (SRS FR-05, FR-20..24, FR-26, FR-27, FR-33, AT-08, AT-09, AT-12, AT-13)."""
import io

import cv2
import numpy as np
import pytest

import plates


def owner(**kw):
    base = {"full_name": "Dr Test Owner", "employee_id": "E-100", "department": "Computer Science", "designation": "Lecturer",
            "contact": "0300-1234567", "vehicles": [{"plate": "LEA-4521", "type": "Car", "make_model": "Toyota Corolla",
                                                    "color": "White", "province": "Punjab"}]}
    base.update(kw)
    return base


# ---------- plate formats (FR-05, AT-13) ----------
@pytest.mark.parametrize("raw,expected", [
    ("LEA-4521", "LEA-4521"), ("lea 4521", "LEA-4521"), ("LEA4521", "LEA-4521"),           # Punjab
    ("ABC-123", "ABC-123"), ("abc_123", "ABC-123"),                                           # Sindh / KPK / Balochistan style
    ("ICT-1234", "ICT-1234"), ("A-123", "A-123"), ("AB 12", "AB-12"),                          # Islamabad, older series
    ("LEA-21-1234", "LEA-21-1234"), ("LEA211234", "LEA-21-1234"), ("ICT21345", "ICT-21-345"),  # year format
    ("RIP778", "RIP-778"),                                                                    # letters I/P kept in the prefix
])
def test_supported_plate_formats(raw, expected):
    assert plates.normalize(raw) == expected


@pytest.mark.parametrize("raw", ["", "12345", "ABCD-123", "ABC", "ABC-1", "ABC-1234567", "A-123456", "LEA--", "<script>", "ABC-OI"])
def test_rejected_plates(raw):
    assert plates.normalize(raw) is None


def test_ocr_noise_is_not_a_plate():
    assert plates.normalize_ocr("HELLO") is None and plates.normalize_ocr("1234567") is None
    assert plates.normalize_ocr("5AU5341") == "SAU-5341"           # a read of S as 5 is repaired
    assert plates.normalize_ocr("LEA-2I-1234") == "LEA-21-1234"


# ---------- owner + vehicles ----------
def test_create_owner_with_several_vehicles(admin):
    r = admin.post("/api/faculty", json=owner(employee_id="E-200", full_name="Multi Vehicle", vehicles=[
        {"plate": "ABC-123", "type": "Car"}, {"plate": "ICT-21-345", "type": "Bike", "province": "Islamabad (ICT)"}]))
    assert r.status_code == 200, r.text                                                         # AT-08
    f = admin.get(f"/api/faculty/{r.json()['id']}").json()
    assert sorted(v["plate"] for v in f["vehicles"]) == ["ABC-123", "ICT-21-345"]
    assert f["employee_id"] == "E-200" and all(v["owner"] == "Multi Vehicle" for v in f["vehicles"])


def test_required_fields_and_duplicates(admin):
    assert admin.post("/api/faculty", json=owner(vehicles=[])).status_code == 400              # at least one plate
    assert admin.post("/api/faculty", json=owner(full_name="")).status_code == 422
    assert admin.post("/api/faculty", json=owner(department="")).status_code == 422
    assert admin.post("/api/faculty", json=owner(employee_id="")).status_code == 422
    r = admin.post("/api/faculty", json=owner(employee_id="E-300", vehicles=[{"plate": "NOT A PLATE", "type": "Car"}]))
    assert r.status_code == 400 and "valid plate" in r.json()["detail"] and "LEA-4521" in r.json()["detail"]
    ok = admin.post("/api/faculty", json=owner(employee_id="E-301", vehicles=[{"plate": "DUP-111", "type": "Car"}]))
    assert ok.status_code == 200
    r = admin.post("/api/faculty", json=owner(employee_id="E-302", vehicles=[{"plate": "dup 111", "type": "Car"}]))
    assert r.status_code == 400 and "already registered" in r.json()["detail"]                 # same plate, other spelling
    r = admin.post("/api/faculty", json=owner(employee_id="e-301", vehicles=[{"plate": "NEW-222", "type": "Car"}]))
    assert r.status_code == 400 and "Employee ID" in r.json()["detail"]                        # case-insensitive
    r = admin.post("/api/faculty", json=owner(employee_id="E-303", vehicles=[{"plate": "SAM-333", "type": "Car"}, {"plate": "sam333", "type": "Car"}]))
    assert r.status_code == 400
    assert all(f["employee_id"] not in ("E-302", "E-303") for f in admin.get("/api/faculty").json())   # nothing half-saved
    assert admin.post("/api/faculty", json=owner(employee_id="E-304", vehicles=[{"plate": "ABC-124", "type": "Truck"}])).status_code == 422


def test_edit_keeps_vehicle_copies_in_step(admin):
    fid = admin.post("/api/faculty", json=owner(employee_id="E-400", full_name="Old Name", vehicles=[{"plate": "EDT-400", "type": "Car"}])).json()["id"]
    r = admin.put(f"/api/faculty/{fid}", json={"full_name": "New Name", "employee_id": "E-400", "department": "Physics",
                                                "designation": "Professor", "contact": "0311-0000000"})
    assert r.status_code == 200
    v = admin.get("/api/vehicles", params={"q": "EDT-400"}).json()[0]
    assert v["owner"] == "New Name" and v["phone"] == "0311-0000000"
    clash = admin.put(f"/api/faculty/{fid}", json={"full_name": "x", "employee_id": "E-200", "department": "d"})
    assert clash.status_code == 400 and "already registered" in clash.json()["detail"]
    audit = admin.get("/api/audit", params={"record_type": "faculty"}).json()
    edit = next(a for a in audit if a["action"].startswith("Edited owner New Name"))
    assert "Old Name" in edit["old_value"] and "New Name" in edit["new_value"]                  # FR-35 old/new values


def test_vehicle_edit_add_and_plate_change(admin):
    fid = admin.post("/api/faculty", json=owner(employee_id="E-500", vehicles=[{"plate": "VEH-500", "type": "Car"}])).json()["id"]
    vid = admin.get(f"/api/faculty/{fid}").json()["vehicles"][0]["id"]
    assert admin.put(f"/api/vehicles/{vid}", json={"plate": "VEH-501", "type": "Van", "make_model": "HiAce", "color": "White"}).status_code == 200
    assert admin.put(f"/api/vehicles/{vid}", json={"plate": "bad plate!", "type": "Van"}).status_code == 400
    assert admin.put(f"/api/vehicles/{vid}", json={"plate": "ABC-123", "type": "Van"}).status_code == 400   # taken by another owner
    assert admin.post(f"/api/faculty/{fid}/vehicles", json={"plate": "VEH-502", "type": "Bike"}).status_code == 200
    assert len(admin.get(f"/api/faculty/{fid}").json()["vehicles"]) == 2
    assert admin.put("/api/vehicles/99999", json={"plate": "VEH-503", "type": "Car"}).status_code == 404


def test_deactivate_and_delete(admin):
    import database
    fid = admin.post("/api/faculty", json=owner(employee_id="E-600", vehicles=[{"plate": "OFF-600", "type": "Car"}, {"plate": "OFF-601", "type": "Car"}])).json()["id"]
    assert database.find_vehicle("OFF-600") is not None
    assert admin.post(f"/api/faculty/{fid}/active", json={"active": False}).status_code == 200
    assert database.find_vehicle("OFF-600") is None and database.find_vehicle("OFF-600", active_only=False) is not None   # FR-33
    assert admin.post(f"/api/faculty/{fid}/active", json={"active": True}).status_code == 200
    vid = admin.get(f"/api/faculty/{fid}").json()["vehicles"][0]["id"]
    assert admin.post(f"/api/vehicles/{vid}/active", json={"active": False}).status_code == 200
    assert database.find_vehicle("OFF-600") is None and database.find_vehicle("OFF-601") is not None
    assert admin.delete(f"/api/faculty/{fid}").status_code == 200
    assert database.find_vehicle("OFF-601", active_only=False) is None                          # cascade
    assert admin.get(f"/api/faculty/{fid}").status_code == 404
    assert admin.delete(f"/api/faculty/{fid}").status_code == 404


def test_guards_see_no_contact_numbers(admin, guard):
    fid = admin.post("/api/faculty", json=owner(employee_id="E-700", contact="0333-9998887", vehicles=[{"plate": "PRV-700", "type": "Car"}])).json()["id"]
    a = admin.get(f"/api/faculty/{fid}").json()
    assert a["contact"] == "0333-9998887"
    g = guard.get(f"/api/faculty/{fid}").json()
    assert "contact" not in g and all("phone" not in v for v in g["vehicles"])
    assert "0333-9998887" not in guard.get("/api/search", params={"q": "PRV-700"}).text
    assert "0333-9998887" not in guard.get("/api/vehicles", params={"q": "PRV"}).text
    assert "0333-9998887" not in guard.get("/api/vehicles/plate/PRV-700").text


# ---------- search (AT-09) ----------
def test_search_by_plate_name_employee_department(admin, guard):
    admin.post("/api/faculty", json=owner(employee_id="S-1", full_name="Zubair Searchable", department="Marine Biology",
                                          vehicles=[{"plate": "SRC-8801", "type": "Car"}]))
    by = lambda q, how="all": [f["employee_id"] for f in guard.get("/api/search", params={"q": q, "by": how}).json()]
    assert by("SRC-8801", "plate") == ["S-1"]
    assert by("src88", "plate") == ["S-1"] and by("8801") == ["S-1"]                           # partial plate, any spelling
    assert by("zubair", "name") == ["S-1"] and by("SEARCHABLE") == ["S-1"]
    assert by("s-1", "employee") == ["S-1"]
    assert by("marine", "department") == ["S-1"]
    assert by("marine", "name") == []                                                         # field-specific
    assert by("nothing-like-this") == [] and by("") == []
    assert by("%") == [] and by("_") == []                                                    # wildcards are literal, not "match all"
    r = guard.get("/api/search", params={"q": "x", "by": "bogus"})
    assert r.status_code == 422


# ---------- photo (FR-21) ----------
def _png(w=50, h=40):
    ok, buf = cv2.imencode(".png", np.full((h, w, 3), 200, np.uint8))
    return buf.tobytes()


def test_photo_upload_rules(admin, guard):
    fid = admin.post("/api/faculty", json=owner(employee_id="P-1", vehicles=[{"plate": "PHO-100", "type": "Car"}])).json()["id"]
    assert guard.get(f"/api/faculty/{fid}/photo").status_code == 404
    bad = admin.post(f"/api/faculty/{fid}/photo", files={"file": ("x.png", io.BytesIO(b"not a picture"), "image/png")})
    assert bad.status_code == 400
    big = admin.post(f"/api/faculty/{fid}/photo", files={"file": ("x.png", io.BytesIO(b"0" * (2 * 1024 * 1024 + 10)), "image/png")})
    assert big.status_code == 400 and "2 MB" in big.json()["detail"]
    ok = admin.post(f"/api/faculty/{fid}/photo", files={"file": ("me.png", io.BytesIO(_png()), "image/png")})
    assert ok.status_code == 200
    r = guard.get(f"/api/faculty/{fid}/photo")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8"
    assert guard.post(f"/api/faculty/{fid}/photo", files={"file": ("me.png", io.BytesIO(_png()), "image/png")}).status_code == 403
    assert admin.delete(f"/api/faculty/{fid}/photo").status_code == 200
    assert guard.get(f"/api/faculty/{fid}/photo").status_code == 404
