"""Use Android's system photo picker instead of a custom album grid.

Android 13+ has the system Photo Picker (``MediaStore.ACTION_PICK_IMAGES``),
which needs no storage permission and gives the user the familiar system UI.
Older releases fall back to the system document picker
(``Intent.ACTION_OPEN_DOCUMENT``). The built-in grid remains as a last resort
when pyjnius is unavailable.

The picker result arrives through p4a's ``ActivityResultListener`` hook, so the
proxy is created in the app classloader (``__javacontext__ = "app"``).
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QEventLoop, QTimer

logger = logging.getLogger(__name__)

REQUEST_CODE = 0x5049  # "PI"
PICK_IMAGES_MAX = "android.provider.extra.PICK_IMAGES_MAX"


def available() -> bool:
    """True on Android when pyjnius and the activity are usable."""
    if sys.platform != "android":
        return False
    try:
        import jnius  # noqa: F401, PLC0415 - Android-only dependency
    except ImportError:
        return False
    return True


def _autoclass(name: str):
    from jnius import autoclass

    return autoclass(name)


def _python_activity():
    """The PythonActivity instance, which owns the listener/result methods."""
    try:
        activity = _autoclass("org.kivy.android.PythonActivity").mActivity
        if activity is not None:
            return activity
    except Exception:  # pragma: no cover - activity layout specific
        logger.debug("PythonActivity.mActivity is unavailable", exc_info=True)
    from app.platform.android import storage

    return storage.activity()


def pick(timeout: float = 300.0) -> str | None:
    """Open the system picker and return the chosen content URI, if any."""
    if not available():
        return None

    from jnius import PythonJavaClass, java_method

    activity = _python_activity()
    if activity is None:
        return None

    loop = QEventLoop()
    result: dict[str, str | None] = {"uri": None}

    class _ResultListener(PythonJavaClass):
        __javainterfaces__ = ["org/kivy/android/PythonActivity$ActivityResultListener"]
        __javacontext__ = "app"

        @java_method("(IILandroid/content/Intent;)V")
        def onActivityResult(self, requestCode, resultCode, intent) -> None:
            if int(requestCode) != REQUEST_CODE:
                return
            try:
                if int(resultCode) == -1 and intent is not None:  # RESULT_OK
                    data = intent.getData()
                    if data is not None:
                        result["uri"] = str(data.toString())
                        logger.info("System photo picker returned %s", result["uri"])
            except Exception:  # pragma: no cover - provider specific
                logger.exception("Could not read the photo picker result")
            finally:
                # The callback runs on the Qt GUI thread; quit the nested loop
                # directly (posting a timer from the JNI callback was not
                # reliable on Android).
                loop.quit()

    listener = _ResultListener()
    try:
        activity.registerActivityResultListener(listener)

        intent_class = _autoclass("android.content.Intent")
        version = _autoclass("android.os.Build$VERSION")
        if int(version.SDK_INT) >= 33:
            media = _autoclass("android.provider.MediaStore")
            intent = intent_class(media.ACTION_PICK_IMAGES)
            intent.setType("image/*")
            try:
                intent.putExtra(PICK_IMAGES_MAX, 1)
            except Exception:  # pragma: no cover - vendor specific
                logger.debug("PICK_IMAGES_MAX is unavailable", exc_info=True)
        else:
            intent = intent_class(intent_class.ACTION_OPEN_DOCUMENT)
            intent.addCategory(intent_class.CATEGORY_OPENABLE)
            intent.setType("image/*")

        activity.startActivityForResult(intent, REQUEST_CODE)
    except Exception:  # pragma: no cover - activity/API specific
        logger.exception("Could not launch the system photo picker")
        try:
            activity.unregisterActivityResultListener(listener)
        except Exception:
            logger.debug("Could not unregister the picker listener", exc_info=True)
        return None

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(int(timeout * 1000))
    loop.exec()
    timer.stop()

    try:
        activity.unregisterActivityResultListener(listener)
    except Exception:  # pragma: no cover - activity lifecycle
        logger.debug("Could not unregister the picker listener", exc_info=True)
    return result["uri"]
