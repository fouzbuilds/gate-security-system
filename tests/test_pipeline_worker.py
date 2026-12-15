# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Regression tests for the live event pipeline (ai_worker) using a scripted camera and detector."""
import numpy as np
import pytest
import sqlite3

import database
import detector as detector_mod
import main


class Stop(BaseException):
    pass


def run(monkeypatch, script):
    """script: list of (session, source, detections) - one per processed frame."""
    calls = {"events": [], "plate": 0}

    class Cam:
        status, i = "live", -1
        session = property(lambda s: script[s.i][0])
        source = property(lambda s: script[s.i][1])

        @property
        def frame_id(s):
            s.i += 1
            if s.i >= len(script):
                raise Stop
            return (s.i + 1) * 100

        def get_frame(s):
            return np.zeros((480, 640, 3), np.uint8)

    cam = Cam()

    class Det:
        ready = ocr_ready = True

        def detect_vehicles(s, f):
            return script[cam.i][2]

        def extract_plate(s, f, box):
            calls["plate"] += 1
            return None, 0.0

    monkeypatch.setattr(main, "camera_obj", cam)
    monkeypatch.setattr(main, "detector_obj", Det())
    monkeypatch.setattr(main, "_cached_settings", lambda: {"line_position": 0.55})
    monkeypatch.setattr(main, "handle_crossing", lambda *a: calls["events"].append(a[6]))
    with pytest.raises(Stop):
        main.ai_worker()
    return calls


def car(cy):
    return [((100, cy - 50, 300, cy + 50), "Car", 0.9)]


def test_normal_entry(monkeypatch):
    assert run(monkeypatch, [(1, "camera", car(200)), (1, "camera", car(300))])["events"] == ["ENTRY"]


def test_no_false_event_when_source_or_video_restarts(monkeypatch):
    assert run(monkeypatch, [(1, "camera", car(200)), (2, "test_video", car(300))])["events"] == []


def test_lost_track_is_not_processed(monkeypatch):
    assert run(monkeypatch, [(1, "camera", car(250)), (1, "camera", []), (1, "camera", [])])["plate"] == 1


def test_saved_model_missing_falls_back_to_light(monkeypatch):
    def build(cat, tier):
        if tier != "light":
            raise FileNotFoundError("weights missing")
        return type("M", (), {"ready": True})()
    det = detector_mod.Detector()
    monkeypatch.setattr(det, "build", build)
    monkeypatch.setattr(det, "selection", lambda: {"vehicle": "heavy", "plate": "medium", "ocr": "light"})
    det._load()
    assert det.ready and det.plate_ready and "weights missing" in det.loading_error


def test_failed_save_does_not_block_the_next_one(monkeypatch):
    def boom(*a, **k):
        raise sqlite3.OperationalError("locked")
    monkeypatch.setattr(database, "find_vehicle", lambda *a, **k: None)
    monkeypatch.setattr(database, "record_event", boom)
    seen = {}
    with pytest.raises(sqlite3.Error):
        main.handle_crossing("LEA-4521", "Car", 0.9, None, (0, 0, 9, 9), None, "ENTRY", "camera", 1, seen, 45)
    assert seen == {}
