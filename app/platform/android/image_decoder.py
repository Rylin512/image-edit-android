"""Decode HEIF/HEIC/AVIF through Android's platform ``ImageDecoder``.

Qt's Android build has no HEIF/AVIF imageformat plugin and the APK does not
bundle Pillow's native HEIF/AVIF plugins. Android itself decodes HEIF (API 28+)
and AVIF (API 31+) through ``android.graphics.ImageDecoder``, so those photos
can still open on the phone.

The platform decoder returns a ``Bitmap``; it is compressed to a temporary PNG
and loaded through Qt, which avoids marshalling millions of pixels through
pyjnius. The result is 8-bit (the platform bitmap format), not 16-bit.
"""

from __future__ import annotations

import logging
import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtGui import QImage

from app.core.formats import DecodeResult

logger = logging.getLogger(__name__)

SUFFIXES = frozenset({".heic", ".heif", ".avif"})


def available() -> bool:
    """True on Android when pyjnius and ImageDecoder are usable."""
    if sys.platform != "android":
        return False
    try:
        from jnius import autoclass
    except ImportError:
        return False
    try:
        autoclass("android.graphics.ImageDecoder")
    except Exception:  # pragma: no cover - vendor/API specific
        logger.exception("android.graphics.ImageDecoder is unavailable")
        return False
    return True


def load(path: Path) -> DecodeResult:
    """Decode a HEIF/AVIF file through the platform codec."""
    from jnius import autoclass

    from app.platform.file_access import cache_dir

    platform_decoder = autoclass("android.graphics.ImageDecoder")
    source = platform_decoder.createSource(autoclass("java.io.File")(str(path)))
    bitmap = platform_decoder.decodeBitmap(source)
    if bitmap is None:
        return DecodeResult(QImage(), error="Android 解码器返回空图片")

    directory = Path(tempfile.mkdtemp(prefix="image-edit-decode-", dir=cache_dir()))
    target = directory / "decoded.png"
    try:
        output = autoclass("java.io.FileOutputStream")(str(target))
        try:
            compress_format = autoclass("android.graphics.Bitmap$CompressFormat")
            if not bitmap.compress(compress_format.PNG, 100, output):
                return DecodeResult(QImage(), error="Android 解码结果转换失败")
        finally:
            output.close()
        image = QImage(str(target))
        if image.isNull():
            return DecodeResult(QImage(), error="无法载入 Android 解码结果")
        return DecodeResult(image, orientation_applied=True, decoder="android")
    finally:
        shutil.rmtree(directory, ignore_errors=True)
