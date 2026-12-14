# Copyright (c) 2026 Muhammad Ahmar. See LICENSE.
"""
ai_models.py
The two detection models of the pipeline, both as ONNX files run by ONNX Runtime
on the CPU. No PyTorch, no Ultralytics package, no CUDA.

  OnnxVehicleDetector : YOLO11n (nano) -> car / motorcycle / bus / truck boxes
  OnnxPlateDetector   : YOLOv9-tiny (384px) -> number-plate box, used ONLY on a vehicle crop

Both return plain Python tuples so detector.py / main.py / tracker.py stay unchanged.
Missing model files are downloaded once from GitHub (first run only) and then used offline.
"""
import logging
import os
import urllib.request
from typing import List, Optional, Tuple

import cv2
import numpy as np

import config

log = logging.getLogger("ugv.ai")
if not log.handlers:
    import sys
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter("[AI] %(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False

# Where to fetch a model from if the file is not in models/ yet (first run only).
_DOWNLOADS = {
    "yolo11n.onnx": "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n.onnx",
    "yolo-v9-t-384-license-plates-end2end.onnx":
        "https://github.com/ankandrew/open-image-models/releases/download/assets/yolo-v9-t-384-license-plates-end2end.onnx",
}

# COCO ids used by the vehicle model, and the type names the rest of the software already uses
# (the dashboard/database know Car / Bike / Van, so bus + truck are reported as "Van" as before).
COCO_IDS = {"car": 2, "motorcycle": 3, "bus": 5, "truck": 7}
TYPE_NAME = {2: "Car", 3: "Bike", 5: "Van", 7: "Van"}


def ensure_model_file(name_or_path: str) -> str:
    path = config.model_path(name_or_path)
    if os.path.isfile(path) and os.path.getsize(path) > 100_000:
        return path
    url = _DOWNLOADS.get(os.path.basename(path))
    if not url:
        raise FileNotFoundError(f"Model file not found: {path}")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    log.info("Downloading %s (first run only) ...", os.path.basename(path))
    tmp = path + ".part"
    urllib.request.urlretrieve(url, tmp)
    os.replace(tmp, path)
    return path


def _session(path: str):
    import onnxruntime as ort
    so = ort.SessionOptions()
    so.intra_op_num_threads = config.cpu_threads()
    so.inter_op_num_threads = 1
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.log_severity_level = 3
    # CPU only - the GPU providers are never requested.
    return ort.InferenceSession(path, sess_options=so, providers=["CPUExecutionProvider"])


def _letterbox(img: np.ndarray, size_hw: Tuple[int, int]):
    """Resize keeping aspect ratio and pad to size_hw (grey). -> image, scale, (pad_x, pad_y)"""
    h, w = img.shape[:2]
    th, tw = size_hw
    r = min(th / h, tw / w)
    nw, nh = int(round(w * r)), int(round(h * r))
    if (nw, nh) != (w, h):
        img = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
    dw, dh = (tw - nw) / 2.0, (th - nh) / 2.0
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    img = cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(114, 114, 114))
    return img, r, (dw, dh)


def _to_tensor(img_bgr: np.ndarray) -> np.ndarray:
    x = img_bgr[:, :, ::-1].transpose(2, 0, 1)            # BGR->RGB, HWC->CHW
    return np.ascontiguousarray(x, dtype=np.float32)[None] / 255.0


# ---------------------------------------------------------------------------
class OnnxVehicleDetector:
    """YOLO11n (or YOLOv8n) exported to ONNX. Output [1, 84, N]: 4 box values + 80 class scores."""

    def __init__(self, model: str, imgsz: int, conf: float, classes: List[str]):
        self.path = ensure_model_file(model)
        self.sess = _session(self.path)
        self.input_name = self.sess.get_inputs()[0].name
        shp = self.sess.get_inputs()[0].shape
        # fixed-size exports keep their own size; dynamic ones use VEHICLE_IMGSZ
        self.size = (int(shp[2]), int(shp[3])) if isinstance(shp[2], int) and isinstance(shp[3], int) else (imgsz, imgsz)
        self.conf = conf
        self.class_ids = [COCO_IDS[c] for c in classes if c in COCO_IDS] or list(COCO_IDS.values())
        self.name = os.path.basename(self.path)
        self.sess.run(None, {self.input_name: np.zeros((1, 3, *self.size), np.float32)})   # warm-up

    def detect(self, frame: np.ndarray):
        """-> list of ((x1,y1,x2,y2), 'Car'|'Bike'|'Van', confidence)"""
        img, r, (dw, dh) = _letterbox(frame, self.size)
        out = self.sess.run(None, {self.input_name: _to_tensor(img)})[0]
        pred = out[0].T                                   # (N, 84)
        scores = pred[:, 4:][:, self.class_ids]           # only the classes we care about
        best = scores.argmax(1)
        conf = scores[np.arange(len(scores)), best]
        keep = conf >= self.conf
        if not keep.any():
            return []
        pred, conf, best = pred[keep], conf[keep], best[keep]
        cx, cy, w, h = pred[:, 0], pred[:, 1], pred[:, 2], pred[:, 3]
        boxes_xywh = np.stack([cx - w / 2, cy - h / 2, w, h], 1)
        idx = cv2.dnn.NMSBoxes(boxes_xywh.tolist(), conf.tolist(), self.conf, 0.5)
        H, W = frame.shape[:2]
        res = []
        for i in np.array(idx).flatten():
            x, y, bw, bh = boxes_xywh[i]
            x1 = int(max(0, (x - dw) / r)); y1 = int(max(0, (y - dh) / r))
            x2 = int(min(W - 1, (x + bw - dw) / r)); y2 = int(min(H - 1, (y + bh - dh) / r))
            if x2 - x1 < 8 or y2 - y1 < 8:
                continue
            res.append(((x1, y1, x2, y2), TYPE_NAME[self.class_ids[int(best[i])]], float(conf[i])))
        return res


# ---------------------------------------------------------------------------
class OnnxPlateDetector:
    """YOLOv9-tiny licence-plate detector (end-to-end ONNX, NMS already inside).
    Output rows: [batch_id, x1, y1, x2, y2, class_id, score] in the 384x384 letterboxed image."""

    def __init__(self, model: str, conf: float):
        self.path = ensure_model_file(model)
        self.sess = _session(self.path)
        self.input_name = self.sess.get_inputs()[0].name
        self.output_name = self.sess.get_outputs()[0].name
        shp = self.sess.get_inputs()[0].shape
        self.size = (int(shp[2]), int(shp[3]))
        self.conf = conf
        self.name = os.path.basename(self.path)
        self.sess.run(None, {self.input_name: np.zeros((1, 3, *self.size), np.float32)})   # warm-up

    def detect(self, vehicle_crop: np.ndarray):
        """-> list of ((x1,y1,x2,y2) in crop pixels, confidence), best first."""
        if vehicle_crop is None or vehicle_crop.size == 0:
            return []
        img, r, (dw, dh) = _letterbox(vehicle_crop, self.size)
        rows = np.asarray(self.sess.run([self.output_name], {self.input_name: _to_tensor(img)})[0])
        H, W = vehicle_crop.shape[:2]
        out = []
        for row in rows.reshape(-1, rows.shape[-1]):
            score = float(row[6])
            if score < self.conf:
                continue
            x1 = int(max(0, (row[1] - dw) / r)); y1 = int(max(0, (row[2] - dh) / r))
            x2 = int(min(W, (row[3] - dw) / r)); y2 = int(min(H, (row[4] - dh) / r))
            if x2 - x1 >= 12 and y2 - y1 >= 6:
                out.append(((x1, y1, x2, y2), score))
        out.sort(key=lambda t: -t[1])
        return out
