from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolBar, QToolButton

from app.platform import (
    ANDROID_PROFILE,
    DESKTOP_PROFILE,
    PROFILE_ENV,
    detect_profile,
)
from app.platform.android.navigation import AndroidNavigationFilter
from app.ui.canvas import CanvasView
from app.ui.main_window import MainWindow


def test_profile_environment_override(monkeypatch) -> None:
    monkeypatch.setenv(PROFILE_ENV, "android")
    assert detect_profile() is ANDROID_PROFILE

    monkeypatch.setenv(PROFILE_ENV, "desktop")
    assert detect_profile() is DESKTOP_PROFILE


def test_android_profile_uses_the_gles_backend() -> None:
    assert ANDROID_PROFILE.gpu_backend == "gles"
    assert ANDROID_PROFILE.allow_gpu
    assert ANDROID_PROFILE.is_android
    assert DESKTOP_PROFILE.gpu_backend == "gl"
    assert DESKTOP_PROFILE.allow_gpu
    assert not DESKTOP_PROFILE.is_android


@pytest.fixture()
def mobile_window(qapp, settings):
    window = MainWindow(settings=settings, profile=ANDROID_PROFILE)
    yield window
    window.document.set_modified(False)
    window.close()


def test_mobile_window_uses_phone_defaults(mobile_window: MainWindow) -> None:
    assert mobile_window.minimumSize() == QSize(360, 480)
    assert mobile_window.undo_stack.undoLimit() == ANDROID_PROFILE.max_undo_steps

    action = mobile_window.actions.action("view.opengl")
    assert action.isEnabled()
    assert "OpenGL ES" in action.text()
    # The headless test platform cannot create a context, so it falls back.
    assert not action.isChecked()


def test_mobile_toolbar_keeps_only_frequent_actions(mobile_window: MainWindow) -> None:
    toolbar = mobile_window.findChild(QToolBar, "main_toolbar")
    assert toolbar is not None

    texts = [action.text() for action in toolbar.actions() if not action.isSeparator()]
    assert "打开(&O)…" in texts
    # Zoom and the rare actions live in the "more" menu so every visible
    # button, including that menu, fits on a phone-width toolbar.
    assert "适应窗口" not in texts
    assert "向左旋转 90°" not in texts


def test_mobile_toolbar_has_an_on_screen_menu(mobile_window: MainWindow) -> None:
    """Phones without a MENU key need a visible entry point for the menus."""
    button = mobile_window.findChild(QToolButton, "overflow_menu_button")
    assert button is not None
    menu = button.menu()
    assert menu is not None
    texts = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert "保存到相册" in texts
    assert "适应窗口" in texts
    assert "向左旋转 90°" in texts


def test_mobile_menu_exposes_save_to_album(mobile_window: MainWindow, sample_image_path) -> None:
    action = mobile_window.actions.action("file.save_album")
    assert not action.isEnabled()

    assert mobile_window.load_path(sample_image_path)

    assert action.isEnabled()


def test_mobile_previews_use_the_smaller_budget(mobile_window: MainWindow) -> None:
    image = QImage(4000, 3000, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    mobile_window.document.replace_image(image, modified=False)

    preview = mobile_window._preview_source("coarse")

    assert preview.width() == ANDROID_PROFILE.preview_coarse


def test_touch_profile_scales_drag_handles(qapp) -> None:
    canvas = CanvasView(profile=ANDROID_PROFILE)
    try:
        expected = 9.0 * ANDROID_PROFILE.touch_scale
        assert canvas._crop_overlay._handle_size == pytest.approx(expected)
        assert canvas._crop_overlay._hit_radius == pytest.approx(expected)
        assert canvas._text_overlay._handle_size == pytest.approx(expected)
        assert canvas._text_overlay._hit_radius == pytest.approx(11.0 * ANDROID_PROFILE.touch_scale)
    finally:
        canvas.deleteLater()


def test_double_tap_zooms_on_a_touch_canvas(qapp) -> None:
    canvas = CanvasView(profile=ANDROID_PROFILE)
    try:
        canvas.resize(400, 300)
        image = QImage(1200, 800, QImage.Format.Format_RGB32)
        image.fill(QColor("#336699"))
        canvas.set_image(image, reset_view=True)
        before = canvas.zoom_factor

        QTest.mouseDClick(
            canvas.viewport(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(200, 150),
        )
        canvas.finish_animations()

        assert canvas.zoom_factor > before
    finally:
        canvas.deleteLater()


def test_double_tap_is_ignored_on_desktop(qapp) -> None:
    canvas = CanvasView(profile=DESKTOP_PROFILE)
    try:
        canvas.resize(400, 300)
        image = QImage(1200, 800, QImage.Format.Format_RGB32)
        image.fill(QColor("#336699"))
        canvas.set_image(image, reset_view=True)
        before = canvas.zoom_factor

        QTest.mouseDClick(
            canvas.viewport(),
            Qt.MouseButton.LeftButton,
            pos=QPoint(200, 150),
        )
        canvas.finish_animations()

        assert canvas.zoom_factor == pytest.approx(before)
    finally:
        canvas.deleteLater()


def test_face_panel_buttons_stay_in_the_face_workflow(
    mobile_window: MainWindow, monkeypatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(mobile_window, "_begin_face_auto", lambda: calls.append("faces"))
    monkeypatch.setattr(mobile_window, "_begin_face_manual", lambda: calls.append("manual"))
    monkeypatch.setattr(mobile_window, "_begin_cutout_auto", lambda: calls.append("subject"))

    mobile_window._on_recognition_panel_mode("auto")
    mobile_window._on_recognition_panel_mode("manual")

    assert calls == ["faces", "manual"]


def test_menu_key_opens_the_mobile_overflow_menu(qapp, mobile_window: MainWindow) -> None:
    handler = AndroidNavigationFilter(qapp)
    qapp.installEventFilter(handler)
    mobile_window.show()
    try:
        QTest.keyClick(mobile_window._canvas, Qt.Key.Key_Menu)
        qapp.processEvents()
        menu = mobile_window._overflow_menu
        assert menu is not None and menu.isVisible()
    finally:
        if mobile_window._overflow_menu is not None:
            mobile_window._overflow_menu.close()
        qapp.removeEventFilter(handler)
