"""Receive images shared or opened from other Android apps.

The manifest declares ``ACTION_VIEW`` and ``ACTION_SEND`` filters for
``image/*``. A share/open-with launches the activity with that intent (or
delivers it to ``onNewIntent`` when the editor is already running); this module
extracts the content URI and hands it to the window, which copies it into the
cache and opens it through the normal document path.
"""

from __future__ import annotations

import logging
import sys

logger = logging.getLogger(__name__)

ACTION_VIEW = "android.intent.action.VIEW"
ACTION_SEND = "android.intent.action.SEND"
EXTRA_STREAM = "android.intent.extra.STREAM"

_LISTENER = None


def available() -> bool:
    """True on Android when pyjnius made it into the APK."""
    if sys.platform != "android":
        return False
    try:
        import jnius  # noqa: F401, PLC0415 - Android-only dependency
    except ImportError:
        logger.warning("pyjnius is unavailable; share/open-with is disabled")
        return False
    return True


def extract_image_uri(intent) -> str | None:
    """The ``content://`` image URI in a VIEW/SEND intent, or None."""
    if intent is None:
        return None
    action = str(intent.getAction() or "")
    if action == ACTION_SEND:
        data = intent.getParcelableExtra(EXTRA_STREAM)
        if data is None:
            clip = intent.getClipData()
            if clip is not None and clip.getItemCount() > 0:
                data = clip.getItemAt(0).getUri()
    elif action == ACTION_VIEW:
        data = intent.getData()
    else:
        return None
    if data is None:
        return None
    uri = str(data.toString())
    return uri if uri.startswith("content://") else None


def _activity():
    """The PythonActivity instance, which exposes the p4a listener methods.

    ``storage.activity()`` is typed as ``android.app.Activity``, so pyjnius
    does not expose PythonActivity's own methods on it.
    """
    from jnius import autoclass

    try:
        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        if activity is not None:
            return activity
    except Exception:  # pragma: no cover - activity layout specific
        logger.debug("PythonActivity.mActivity is unavailable", exc_info=True)
    from app.platform.android import storage

    return storage.activity()


def initial_uri() -> str | None:
    """The image URI that launched the activity, if it was a share/open-with."""
    if not available():
        return None
    try:
        activity = _activity()
        return extract_image_uri(activity.getIntent() if activity is not None else None)
    except Exception:  # pragma: no cover - activity/API specific
        logger.exception("Could not read the Android launch intent")
        return None


def install(handler):
    """Register a handler for new intents; returns the listener to keep alive."""
    global _LISTENER
    if not available():
        return None

    from jnius import PythonJavaClass, java_method

    class _NewIntentListener(PythonJavaClass):
        __javainterfaces__ = ["org/kivy/android/PythonActivity$NewIntentListener"]
        # The interface lives in the APK's classloader, not the boot classpath.
        __javacontext__ = "app"

        def __init__(self, callback) -> None:
            self._callback = callback
            super().__init__()

        @java_method("(Landroid/content/Intent;)V")
        def onNewIntent(self, intent) -> None:
            uri = extract_image_uri(intent)
            if not uri:
                return
            logger.info("Android new image intent: %s", uri)
            try:
                self._callback(uri)
            except Exception:  # pragma: no cover - UI timing
                logger.exception("New-intent handler failed")

    try:
        activity = _activity()
        if activity is None:
            return None
        listener = _NewIntentListener(handler)
        activity.registerNewIntentListener(listener)
    except Exception:  # pragma: no cover - activity/API specific
        logger.exception("Could not register the Android new-intent listener")
        return None

    _LISTENER = listener
    logger.info("Registered the Android new-intent listener")
    return listener
