"""Handwriting practice feedback: stroke guidance and best-effort OCR text matching."""

import base64
import io
import logging
import os
import re
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

try:
    import pytesseract
    if os.environ.get("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
    elif os.name == "nt" and Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file():
        pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
except ImportError:
    pytesseract = None

logger = logging.getLogger(__name__)


def _decode_canvas_image(data_url):
    """Turn a 'data:image/png;base64,....' string into a grayscale PIL image."""
    header, encoded = data_url.split(",", 1)
    raw = base64.b64decode(encoded)
    image = Image.open(io.BytesIO(raw))
    if image.width * image.height > 4_000_000:
        raise ValueError("Drawing is too large")
    image = image.convert("RGBA")

    # Canvas exports a transparent background; flatten onto white first so
    # ink (drawn in a dark colour) reads correctly after grayscale conversion.
    background = Image.new("RGBA", image.size, (255, 255, 255, 255))
    background.paste(image, mask=image.split()[3])
    return background.convert("L")  # grayscale


def _shape_feedback(gray_image, target_text):
    """Heuristic, OCR-free feedback based on ink coverage and bounding box."""
    arr = np.array(gray_image)
    ink_mask = arr < 200  # dark pixels = ink, on a white background
    ink_pixels = int(ink_mask.sum())
    total_pixels = arr.size

    if ink_pixels < total_pixels * 0.002:
        return {
            "score": 0,
            "feedback": "It looks like nothing was written yet. Try writing "
            f"'{target_text}' on the canvas, then submit again.",
        }

    rows = np.where(ink_mask.any(axis=1))[0]
    cols = np.where(ink_mask.any(axis=0))[0]
    height = rows.max() - rows.min() + 1
    width = cols.max() - cols.min() + 1
    canvas_h, canvas_w = arr.shape

    coverage_ratio = ink_pixels / (height * width)  # how "filled in" the bounding box is
    height_ratio = height / canvas_h
    width_ratio = width / canvas_w

    notes = []
    score = 70  # baseline: something reasonable was written

    if height_ratio < 0.15:
        notes.append("Your writing is quite small — try making your letters a little bigger.")
        score -= 10
    elif height_ratio > 0.85:
        notes.append("Your writing is very large for the box — try to keep it a bit more contained.")
        score -= 5
    else:
        notes.append("Good letter size!")
        score += 10

    if width_ratio < 0.2 and len(target_text.replace(" ", "")) > 2:
        notes.append("Try to space your letters out a bit more evenly.")
        score -= 5

    if coverage_ratio < 0.04:
        notes.append("Your strokes look quite thin or broken — try writing a bit slower and more smoothly.")
        score -= 5
    elif coverage_ratio > 0.35:
        notes.append("Your strokes are nice and clear.")
        score += 5

    score = max(5, min(100, score))
    return {"score": score, "feedback": " ".join(notes)}


def _normalise(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _ocr_feedback(gray_image, target_text):
    """Return (recognition result, engine available). No guessed text score."""
    if pytesseract is None:
        return None, False
    # Crop away unused canvas space, upscale, and add a white border.
    ink = gray_image.point(lambda p: 255 if p < 200 else 0)
    bbox = ink.getbbox()
    if not bbox:
        return None, True
    cropped = gray_image.crop(bbox)
    scale = min(4, max(1, 96 / cropped.height), 1800 / cropped.width)
    size = (max(1, round(cropped.width * scale)), max(1, round(cropped.height * scale)))
    enlarged = cropped.resize(size, Image.Resampling.LANCZOS)
    bw = ImageOps.expand(enlarged.point(lambda p: 0 if p < 190 else 255), border=24, fill=255)
    psm = 10 if len(_normalise(target_text)) == 1 else (7 if " " in target_text.strip() else 8)
    try:
        recognised = pytesseract.image_to_string(
            bw, lang="eng", config=f"--psm {psm} -c load_system_dawg=0 -c load_freq_dawg=0", timeout=8
        ).strip()
    except Exception as exc:
        logger.warning("Handwriting OCR failed: %s", type(exc).__name__)
        return None, False
    cleaned, target = _normalise(recognised), _normalise(target_text)
    if not cleaned or not target:
        return None, True
    return {
        "recognised_text": recognised,
        "matched": cleaned == target,
        "similarity": round(100 * SequenceMatcher(None, target, cleaned, autojunk=False).ratio(), 1),
    }, True


def analyse_handwriting(data_url, target_text):
    gray_image = _decode_canvas_image(data_url)
    shape_result = _shape_feedback(gray_image, target_text)
    feedback = shape_result["feedback"]
    score = None
    ocr_result = None
    available = True
    if shape_result["score"] > 0:
        ocr_result, available = _ocr_feedback(gray_image, target_text)
        if ocr_result:
            score = ocr_result["similarity"]
            if ocr_result["matched"]:
                feedback += " The letters I recognised match the target!"
            else:
                feedback += " Compare the recognised text with the target. The recognition may be imperfect."
        elif available:
            feedback += " I couldn't read the letters clearly this time. Try writing again."
        else:
            feedback += " Automatic recognition is temporarily unavailable. You can still practise."
    return {
        "score": score,
        "feedback": feedback,
        "ocr": ocr_result,
        "ocr_available": available,
    }
