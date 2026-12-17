"""Pakistani plate format correction + fuzzy database match.

OCR confuses O/0, I/1, S/5, B/8, Z/2, G/6. Pakistani plates are usually
letters then digits (e.g. LEA1234, ABC123), so fix each position by type,
then fuzzy-match against registered plates for the guard.
"""
import difflib
import re

TO_DIGIT = {"O": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5",
            "G": "6", "B": "8", "A": "4", "T": "7"}
TO_LETTER = {"0": "O", "1": "I", "2": "Z", "5": "S", "6": "G", "8": "B",
             "4": "A", "7": "T"}


def normalize(text):
    return re.sub(r"[^A-Z0-9]", "", (text or "").upper())


def fix_format(text):
    """Letters first, digits after: fix each side by position."""
    t = normalize(text)
    m = re.match(r"^([A-Z0-9]{2,3})([A-Z0-9]{2,4})$", t)
    if not m:
        return t
    letters = "".join(TO_LETTER.get(c, c) for c in m.group(1))
    digits = "".join(TO_DIGIT.get(c, c) for c in m.group(2))
    return letters + digits


def fuzzy_match(text, registered, cutoff=0.75):
    """Return (best_registered_plate, ratio) or (None, 0)."""
    t = fix_format(text)
    best, best_ratio = None, 0.0
    for plate in registered:
        ratio = difflib.SequenceMatcher(None, t, normalize(plate)).ratio()
        if ratio > best_ratio:
            best, best_ratio = plate, ratio
    if best_ratio >= cutoff:
        return best, best_ratio
    return None, best_ratio
