# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""Fills a fresh data folder with realistic sample events (used by the browser tests and for screenshots).
Usage: UGV_DATA_DIR=/tmp/x python tests/seed_ui_data.py"""
import os, sys, time
import numpy as np
import cv2
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "backend"))
os.environ.setdefault("UGV_SKIP_AI", "1")
import database, main

database.init_db()
for d in (main.EVENT_IMG_DIR, main.PHOTO_DIR):
    os.makedirs(d, exist_ok=True)
database.load_demo()

def car_frame(color=(70, 90, 160), plate="LEA 4521"):
    f = np.full((360, 640, 3), (190, 200, 205), np.uint8)
    cv2.rectangle(f, (0, 250), (640, 360), (120, 125, 130), -1)
    cv2.rectangle(f, (150, 120), (500, 300), color, -1)
    cv2.rectangle(f, (190, 90), (460, 150), (200, 215, 225), -1)
    cv2.rectangle(f, (270, 240), (380, 280), (245, 245, 245), -1)
    cv2.putText(f, plate, (278, 268), cv2.FONT_HERSHEY_DUPLEX, 0.6, (20, 20, 20), 2)
    return f

def plate_img(text):
    p = np.full((60, 200, 3), 245, np.uint8)
    cv2.rectangle(p, (1, 1), (198, 58), (30, 30, 30), 2)
    cv2.putText(p, text, (14, 42), cv2.FONT_HERSHEY_DUPLEX, 1.1, (20, 20, 20), 2)
    return p

BOX = (150, 90, 500, 300)
seen = {}
def cross(plate, direction, vtype="Car", conf=0.92, source="camera", color=(70, 90, 160)):
    main.handle_crossing(plate, vtype, conf, car_frame(color, plate or "?"), BOX, plate_img(plate) if plate else None,
                         direction, source, 38, seen, 45)
    time.sleep(0.02)

cross("SAU-5341", "ENTRY"); cross("LEA-4521", "ENTRY", color=(200, 190, 190)); cross("ICT-1234", "ENTRY", color=(40, 40, 40))
cross("KHI-8890", "ENTRY", "Bike", 0.88, color=(40, 40, 120)); cross("PBA-402", "ENTRY", "Van", 0.9, color=(230, 230, 230))
cross("LEA-4521", "EXIT", color=(200, 190, 190))
cross("ZZZ-999", "ENTRY", "Car", 0.81, color=(30, 120, 60))
cross(None, "ENTRY", "Car", 0.0, color=(90, 60, 60))
cross("RIP-778", "EXIT", "Bike", 0.77, color=(60, 60, 60))
print("seeded:", database.query_events(limit=1)[1], "events,", database.count_open_alerts(), "open alerts")
