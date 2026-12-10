"""Android 13+ predictive-back callback.

Android 13 routes the back gesture through ``OnBackInvokedDispatcher`` instead
of delivering ``Qt.Key_Back`` to the window, so a widget-level event filter
never sees it and the system shows its own "press again to exit" behaviour.

Registering a callback here keeps Back inside the app on modern Android. The
callback only forwards to the navigation filter; that filter still decides
whether a popup, dialog or edit session should be dismissed first.
"""

from __future__ import annotations

import logging

from jnius import PythonJavaClass, java_method
from PySide6.QtCore import QTimer

logger = logging.getLogger(__name__)

# OnBackInvokedDispatcher.PRIORITY_DEFAULT
PRIORITY_DEFAULT = 0


class _BackCallback(PythonJavaClass):
    __javainterfaces__ = ["android/window/OnBackInvokedCallback"]

    def __init__(self, handler) -> None:
        self._handler = handler
        super().__init__()

    @java_method("()V")
    def onBackInvoked(self) -> None:
        # Runs on the Android UI thread, which is also the Qt GUI thread; let
        # Qt finish the current event before closing anything.
        try:
            QTimer.singleShot(0, self._handler)
        except Exception:  # pragma: no cover - shutdown timing
            logger.exception("Could not dispatch the Android back callback")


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


def register(handler):
    """Register ``handler`` for system Back; returns the callback to keep alive."""
    from jnius import autoclass

    version = autoclass("android.os.Build$VERSION")
    if int(version.SDK_INT) < 33:
        return None

    activity = _activity()
    if activity is None:
        logger.warning("No Android activity; falling back to key-event Back")
        return None
    dispatcher = activity.getOnBackInvokedDispatcher()
    if dispatcher is None:
        return None

    callback = _BackCallback(handler)
    dispatcher.registerOnBackInvokedCallback(PRIORITY_DEFAULT, callback)
    logger.info("Registered the Android predictive-back callback")
    return callback
