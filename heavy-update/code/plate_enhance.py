"""Plate crop enhancement before OCR: upscale, contrast, sharpen.

Blurry / small plate crops read much better after this. Uses only
OpenCV + numpy, which the project already has.
"""


def enhance_plate(crop, target_width=320):
    import cv2
    import numpy as np

    if crop is None or crop.size == 0:
        return crop
    h, w = crop.shape[:2]
    if w < target_width:
        scale = target_width / max(w, 1)
        crop = cv2.resize(crop, (target_width, int(h * scale)),
                          interpolation=cv2.INTER_CUBIC)
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY) if len(crop.shape) == 3 else crop
    # Local contrast (helps faded / dusty plates)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray = clahe.apply(gray)
    # Unsharp mask (helps mild motion blur)
    blur = cv2.GaussianBlur(gray, (0, 0), 3)
    sharp = cv2.addWeighted(gray, 1.8, blur, -0.8, 0)
    return cv2.cvtColor(sharp, cv2.COLOR_GRAY2BGR)
