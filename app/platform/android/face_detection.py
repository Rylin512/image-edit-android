"""Face detection through Android's built-in ``FaceDetector``.

The APK carries neither OpenCV nor ONNX Runtime, and the pure-NumPy fallback
in :mod:`app.core.faces` is unreliable on real photographs. Android's
``android.media.FaceDetector`` is part of the platform SDK (deprecated, but
still shipped) and needs only a small RGB_565 bitmap, so it gives the phone a
real detector without another Python package.

pyjnius converts a Java array to a Python list when it is *returned*, but
``FaceDetector.findFaces`` writes into an array that it was given. The small
Java bridge in ``android/java`` owns that array and returns a primitive
``float[]`` instead, which pyjnius turns into a normal Python list.
"""

from __future__ import annotations

import logging
import sys

import numpy as np
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

logger = logging.getLogger(__name__)

BRIDGE_CLASS = "org.imageedit.imageedit.FaceBridge"
MAX_FACES = 8
DETECTION_LIMIT = 640

# FaceDetector reports the midpoint between the eyes and the eye separation.
# These ratios turn that into a face box; they are deliberately a little loose
# because the crop UI pads the selection.
FACE_WIDTH_RATIO = 2.2
FACE_HEIGHT_RATIO = 2.8
EYE_TOP_RATIO = 1.15

_AVAILABLE: bool | None = None


def _autoclass(name: str):
    from jnius import autoclass

    return autoclass(name)


def _check_available() -> bool:
    if sys.platform != "android":
        return False
    try:
        import jnius  # noqa: F401, PLC0415 - Android-only dependency
        from jnius import autoclass
    except ImportError:
        logger.warning("pyjnius is unavailable; Android face detection is off")
        return False
    try:
        autoclass("android.media.FaceDetector")
        autoclass(BRIDGE_CLASS)
    except Exception:  # pragma: no cover - vendor/API specific
        logger.exception("Android face detection is not available")
        return False
    return True


def available() -> bool:
    """True on Android when pyjnius, the platform detector and the bridge exist."""
    global _AVAILABLE
    if _AVAILABLE is None:
        _AVAILABLE = _check_available()
    return _AVAILABLE


def _encode_png(image: QImage) -> bytes:
    buffer = QBuffer()
    if not buffer.open(QIODevice.OpenModeFlag.WriteOnly):
        raise RuntimeError("Could not open the bitmap buffer")
    try:
        if not image.save(buffer, "PNG"):
            raise RuntimeError("Could not encode the detector input")
        return bytes(buffer.data())
    finally:
        buffer.close()


def _detection_png(rgb: np.ndarray) -> bytes:
    height, width = rgb.shape[:2]
    pixels = np.ascontiguousarray((rgb * 255.0).round().clip(0, 255).astype(np.uint8))
    image = QImage(pixels.data, width, height, width * 3, QImage.Format.Format_RGB888).copy()
    return _encode_png(image)


def detect(image: QImage):
    """Detect faces at image resolution; raises when the platform bridge fails."""
    from app.core import faces  # local import avoids a module cycle

    rgb = faces._to_array(image)
    small, scale = faces._downscale(rgb, DETECTION_LIMIT)
    height, width = small.shape[:2]
    # FaceDetector expects even dimensions.
    width -= width & 1
    height -= height & 1
    if width < 24 or height < 24:
        return []
    png = _detection_png(small[:height, :width])

    bridge = _autoclass(BRIDGE_CLASS)
    values = bridge.detect(png, MAX_FACES)
    if not values:
        return []

    found = []
    for index in range(0, len(values) - 3, 4):
        midpoint_x, midpoint_y, eyes, confidence = values[index : index + 4]
        eyes = float(eyes)
        if eyes <= 0.0:
            continue
        box_width = eyes * FACE_WIDTH_RATIO
        box_height = eyes * FACE_HEIGHT_RATIO
        x = (float(midpoint_x) - box_width / 2.0) / scale
        y = (float(midpoint_y) - eyes * EYE_TOP_RATIO) / scale
        rect = faces._clamp_box(
            round(x),
            round(y),
            max(1, round(box_width / scale)),
            max(1, round(box_height / scale)),
            image,
        )
        if rect is None:
            continue
        found.append(faces.Face(rect, max(0.05, min(1.0, float(confidence))), "android"))
    return faces._merge_boxes(found)
