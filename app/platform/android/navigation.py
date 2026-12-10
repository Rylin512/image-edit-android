"""Android navigation keys: hardware Back and Menu.

Qt maps Android's back gesture/button to ``Qt.Key_Back`` and the rare MENU key
to ``Qt.Key_Menu``. Qt widgets do not handle either by default, so Back can
reach the platform and finish the activity while a dialog, the album picker or
a crop/recognition session is still open.

The filter installed here first closes the nearest thing the user can see
(popup, dialog, overlay session) and only closes the main window at the root
screen, where the usual unsaved-changes prompt applies. Menu opens the compact
toolbar's "更多" menu, so a device with a MENU key gets the same entries as the
overflow button.
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QDialog, QWidget

logger = logging.getLogger(__name__)


class AndroidNavigationFilter(QObject):
    """Application-wide handler for Key_Back and Key_Menu."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        key = event.key()
        if key == Qt.Key.Key_Menu:
            return self._open_menu()
        if key == Qt.Key.Key_Back:
            return self._go_back(watched)
        return False

    def _open_menu(self) -> bool:
        if QApplication.activePopupWidget() is not None:
            return False
        window = self._main_window(None)
        opener = getattr(window, "open_mobile_menu", None)
        if opener is None:
            return False
        return bool(opener())

    def _go_back(self, watched: QObject | None) -> bool:
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
            return True

        modal = QApplication.activeModalWidget()
        if isinstance(modal, QDialog):
            modal.reject()
            return True

        # Modeless dialogs (colour/text) do not count as modal, but Back while
        # one is focused should still dismiss it.
        active = QApplication.activeWindow()
        if isinstance(active, QDialog):
            active.reject()
            return True

        # A key event can be delivered straight to a (modeless) dialog or one of
        # its children; close that dialog before looking at the main window.
        target = self._top_level(watched)
        if isinstance(target, QDialog):
            target.reject()
            return True

        # The predictive-back callback has no widget to inspect; reject a
        # visible dialog directly if the platform did not mark one as active.
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible() and isinstance(widget, QDialog):
                widget.reject()
                return True

        window = self._main_window(target if target is not None else active)
        handler = getattr(window, "handle_android_back", None)
        if handler is not None:
            return bool(handler())
        return False

    def dispatch_back(self) -> None:
        """Entry point for the predictive-back callback (Android 13+)."""
        self._go_back(None)

    @staticmethod
    def _top_level(watched: QObject) -> QWidget | None:
        if isinstance(watched, QWidget):
            return watched.window()
        return None

    @staticmethod
    def _main_window(watched: QWidget | None):
        window = QApplication.activeWindow()
        if window is not None:
            return window
        if watched is not None:
            candidate = watched.window()
            if candidate is not None:
                return candidate
        for widget in QApplication.topLevelWidgets():
            if widget.isVisible() and hasattr(widget, "handle_android_back"):
                return widget
        return None


def install(app: QApplication) -> AndroidNavigationFilter:
    """Install the key filter and, on Android 13+, the predictive-back callback."""
    handler = AndroidNavigationFilter(app)
    app.installEventFilter(handler)
    if sys.platform == "android":
        handler._native_callback = None
        handler._legacy_listener = None
        try:
            from app.platform.android import back_callback

            handler._native_callback = back_callback.register(handler.dispatch_back)
        except Exception:  # pragma: no cover - activity/API specific
            logger.exception("Could not register the predictive-back callback")
        try:
            from app.platform.android import back_listener

            handler._legacy_listener = back_listener.register(handler.dispatch_back)
        except Exception:  # pragma: no cover - APK built without the p4a patch
            logger.exception("Could not register the onBackPressed listener")
    return handler
