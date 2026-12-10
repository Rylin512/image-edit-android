"""Share the current image through Android's system share sheet.

The encoded file is inserted into ``Pictures/ImageEdit`` through MediaStore
(the same path as "save to album") so the receiving app gets a ``content://``
URI it can read, then ``ACTION_SEND`` opens the system chooser.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def available() -> bool:
    """True on Android when pyjnius made it into the APK."""
    if sys.platform != "android":
        return False
    try:
        import jnius  # noqa: F401, PLC0415 - Android-only dependency
    except ImportError:
        return False
    return True


def _activity():
    from jnius import autoclass

    try:
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        if activity is not None:
            return activity
    except Exception:  # pragma: no cover - activity layout specific
        logger.debug("PythonActivity.mActivity is unavailable", exc_info=True)
    from app.platform.android import storage

    return storage.activity()


def share_file(path: Path, display_name: str, mime_type: str) -> bool:
    """Publish ``path`` through MediaStore and open the system share chooser."""
    from jnius import autoclass

    from app.platform.android import storage

    uri = storage.save_to_album(path, display_name, mime_type)
    if uri is None:
        logger.warning("Could not publish the shared image to MediaStore")
        return False

    activity = _activity()
    if activity is None:
        logger.warning("No Android activity for the share sheet")
        return False

    intent_class = autoclass("android.content.Intent")
    intent = intent_class(intent_class.ACTION_SEND)
    intent.setType(mime_type)
    intent.putExtra(intent_class.EXTRA_STREAM, autoclass("android.net.Uri").parse(uri))
    intent.addFlags(intent_class.FLAG_GRANT_READ_URI_PERMISSION)
    chooser = intent_class.createChooser(intent, "分享图片")
    activity.startActivity(chooser)
    logger.info("Opened the Android share sheet for %s", uri)
    return True
