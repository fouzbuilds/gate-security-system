# Models

Model files (`.onnx`) are not committed to this repository. They are
downloaded automatically on first run, then used offline.

Run this once:

```bash
python3 download_models.py
```

Or just run `./setup.sh` / `./run.sh` - the app downloads any missing
model before it starts.

| Model | Source |
| --- | --- |
| `yolo11n.onnx` | YOLO11n, Ultralytics assets release v8.4.0 |
| `yolo-v9-t-384-license-plates-end2end.onnx` | YOLOv9-tiny plate detector, open-image-models |
| `en_PP-OCRv5_mobile_rec` | PP-OCRv5 mobile recognition, downloaded by RapidOCR on first use |

If you already have the `.onnx` files, copy them into this folder.
