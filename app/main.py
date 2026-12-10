"""Process entry point.

Keeping bootstrap in a short module makes the packaged executable, the
``python -m app`` entry point and the tests share the same startup path.
"""

from __future__ import annotations

import logging
import os
import sys

from PySide6.QtCore import QTimer

from app.application import create_application
from app.platform import detect_profile
from app.ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    """Start the Qt event loop and return its exit code."""
    args = list(sys.argv if argv is None else argv)
    smoke_test = "--smoke-test" in args
    if smoke_test:
        args = [arg for arg in args if arg != "--smoke-test"]

    if smoke_test:
        # Let the exception hook fail fast instead of opening a modal dialog.
        os.environ["IMAGE_EDIT_SMOKE_TEST"] = "1"
    app = create_application(args)
    window = MainWindow()
    window.show()

    if detect_profile().is_android:
        try:
            from app.platform.android import intents

            intents.install(window.open_shared_image)
            shared = intents.initial_uri()
        except Exception:  # pragma: no cover - activity/JNI specific
            logging.getLogger(__name__).exception("Could not handle shared images")
        else:
            if shared:
                QTimer.singleShot(0, lambda: window.open_shared_image(shared))

    if smoke_test:
        # Used by packaging scripts to verify that a frozen build can boot.
        QTimer.singleShot(300, app.quit)

    return app.exec()
