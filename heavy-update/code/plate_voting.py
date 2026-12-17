"""Multi-frame voting + best-frame selection for NPRS.

Collect OCR reads from many frames of the same vehicle, keep the sharpest
frames, and return the plate text that repeats most (weighted by OCR
confidence and frame sharpness). One blurry frame can no longer decide
the final plate.
"""
from collections import Counter, defaultdict


def sharpness_score(gray_image):
    """Variance of Laplacian. Higher = sharper. Needs numpy + opencv."""
    import cv2
    return float(cv2.Laplacian(gray_image, cv2.CV_64F).var())


class PlateVoter:
    def __init__(self, min_votes=2):
        self.reads = []  # (text, confidence, sharpness)
        self.min_votes = min_votes

    def add(self, text, confidence=0.0, sharpness=0.0):
        text = (text or "").strip().upper().replace(" ", "").replace("-", "")
        if text:
            self.reads.append((text, float(confidence), float(sharpness)))

    def result(self):
        """Return (plate_text, score, votes) or (None, 0, 0)."""
        if not self.reads:
            return None, 0.0, 0
        weights = defaultdict(float)
        votes = Counter()
        max_sharp = max(s for _, _, s in self.reads) or 1.0
        for text, conf, sharp in self.reads:
            votes[text] += 1
            weights[text] += 1.0 + conf + (sharp / max_sharp)
        best = max(weights, key=weights.get)
        return best, weights[best], votes[best]

    def confident(self, threshold=0.6):
        """True when the winning plate has enough support to trust."""
        if not self.reads:
            return False
        _, _, votes = self.result()
        return votes >= self.min_votes and (votes / len(self.reads)) >= threshold
