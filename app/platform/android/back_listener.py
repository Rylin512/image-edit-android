"""Legacy Back hook on p4a's PythonActivity.

Some Android 13+ builds (vivo's Android 17, for instance) do not dispatch
``OnBackInvokedCallback`` even when the manifest opts in. Qt has no
``onBackPressed`` override, so the activity would finish without the app
seeing the key.

``android/patch_p4a.py`` adds a ``BackPressedListener`` hook to the p4a
``PythonActivity``; this module implements it and forwards to the same
navigation filter used by the predictive-back callback.
"""

from __future__ import annotations

import logging

from jnius import PythonJavaClass, java_method

logger = logging.getLogger(__name__)


class _BackPressedListener(PythonJavaClass):
    __javainterfaces__ = ["org/kivy/android/PythonActivity$BackPressedListener"]
    # The interface lives in the APK's classloader, not the boot classpath.
    __javacontext__ = "app"

    def __init__(self, handler) -> None:
        self._handler = handler
        super().__init__()

    @java_method("()Z")
    def onBackPressed(self) -> bool:
        # The callback runs on the Android UI thread, which is also Qt's GUI
        # thread, so the handler can run directly. Posting through QTimer from
        # this JNI callback was not reliable on Android.
        logger.debug("Android onBackPressed hook")
        try:
            self._handler()
        except Exception:  # pragma: no cover - shutdown timing
            logger.exception("Android onBackPressed handler failed")
        return True


def register(handler):
    """Register ``handler`` on PythonActivity; returns the listener to keep alive."""
    from jnius import autoclass

    activity_class = autoclass("org.kivy.android.PythonActivity")
    listener = _BackPressedListener(handler)
    activity_class.registerBackPressedListener(listener)
    logger.info("Registered the Android onBackPressed listener")
    return listener
