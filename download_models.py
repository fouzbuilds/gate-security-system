# Copyright (c) 2026 Muhammad Ahmar. Licensed under the MIT License — see LICENSE.
"""
download_models.py - fetch every AI model once (needs internet), so the app can run fully offline later.

    python download_models.py

Vehicle (YOLO11n) and plate (YOLOv9-t) models are already in models/, this only re-downloads them if missing.
The OCR model en_PP-OCRv5_mobile_rec is downloaded into models/ on first use.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend"))
import ai_models
import config
import ocr_engine

ok = True
for name in (config.VEHICLE_MODEL, config.PLATE_MODEL):
    try:
        print("OK  ", ai_models.ensure_model_file(name))
    except Exception as e:
        ok = False
        print("FAIL", name, "-", e)

eng = ocr_engine.PlateOCR()
if eng.load():
    print("OK   OCR model", config.OCR_MODEL, "ready in", config.MODELS_DIR)
else:
    ok = False
    print("FAIL OCR model:", eng.error)
    print("     Check the internet connection and run this script again.")
if "--all" in sys.argv:          # the other six selectable models
    import detector
    for cat, tiers in ai_models.REGISTRY.items():
        for tier in ("medium", "heavy"):
            try:
                detector.Detector.build(cat, tier)
                print("OK  ", cat, tiers[tier][0])
            except Exception as e:
                ok = False
                print("FAIL", cat, tiers[tier][0], "-", e)
print("\nAll models ready - the app can now run offline." if ok else "\nSome models are missing (see above).")
sys.exit(0 if ok else 1)
