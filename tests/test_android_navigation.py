from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog

from app.platform.android.navigation import AndroidNavigationFilter


def test_back_cancels_a_recognition_session(qapp, window, sample_image_path) -> None:
    assert window.load_path(sample_image_path)
    window.show()
    window._begin_face_manual()
    assert window._canvas.is_recognising

    handler = AndroidNavigationFilter(qapp)
    qapp.installEventFilter(handler)
    try:
        QTest.keyClick(window._canvas, Qt.Key.Key_Back)
        qapp.processEvents()
    finally:
        qapp.removeEventFilter(handler)

    assert not window._canvas.is_recognising
    assert window._recognition_kind is None


def test_back_closes_a_modeless_dialog(qapp, window) -> None:
    window.show()
    dialog = QDialog(window)
    dialog.setModal(False)
    dialog.show()

    handler = AndroidNavigationFilter(qapp)
    qapp.installEventFilter(handler)
    try:
        QTest.keyClick(dialog, Qt.Key.Key_Back)
        qapp.processEvents()
    finally:
        qapp.removeEventFilter(handler)

    assert not dialog.isVisible()


def test_back_at_the_root_closes_the_window(window) -> None:
    window.show()

    assert window.handle_android_back() is True
    assert not window.isVisible()


def test_native_dispatch_cancels_a_recognition_session(qapp, window, sample_image_path) -> None:
    assert window.load_path(sample_image_path)
    window.show()
    window._begin_face_manual()
    assert window._canvas.is_recognising

    AndroidNavigationFilter(qapp).dispatch_back()
    qapp.processEvents()

    assert not window._canvas.is_recognising
    assert window._recognition_kind is None


def test_native_dispatch_rejects_a_visible_dialog(qapp, window) -> None:
    window.show()
    dialog = QDialog(window)
    dialog.setModal(False)
    dialog.show()

    AndroidNavigationFilter(qapp).dispatch_back()
    qapp.processEvents()

    assert not dialog.isVisible()
