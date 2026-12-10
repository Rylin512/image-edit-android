"""Android album picker and the source chooser shown before opening."""

from __future__ import annotations

import logging
import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QScroller,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from app.platform.android import storage

logger = logging.getLogger(__name__)

SOURCE_ALBUM = "album"
SOURCE_FILES = "files"


def ask_open_source(parent: QWidget) -> str | None:
    box = QMessageBox(parent)
    box.setWindowTitle("打开图片")
    box.setText("选择图片来源")
    album = box.addButton("相册", QMessageBox.ButtonRole.AcceptRole)
    files = box.addButton("文件管理器", QMessageBox.ButtonRole.ActionRole)
    box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
    box.exec()
    clicked = box.clickedButton()
    if clicked is album:
        return SOURCE_ALBUM
    if clicked is files:
        return SOURCE_FILES
    return None


def ensure_permission(parent: QWidget) -> bool:
    """Ask for READ_MEDIA_IMAGES (or the legacy storage permission)."""
    try:
        if storage.has_media_permission():
            return True
        if not storage.request_media_permission():
            return False
        if _wait_for_permission():
            return True
    except Exception:  # pragma: no cover - device specific
        logger.exception("Could not obtain the media permission")
    QMessageBox.information(
        parent,
        "需要照片权限",
        "未获得照片访问权限，将改用系统文件选择器。\n你仍然可以从文件管理器里选择照片。",
    )
    return False


def _wait_for_permission(timeout: float = 25.0) -> bool:
    loop = QEventLoop()
    deadline = time.monotonic() + timeout
    timer = QTimer()
    timer.setInterval(200)

    def poll() -> None:
        if storage.has_media_permission() or time.monotonic() >= deadline:
            timer.stop()
            loop.quit()

    timer.timeout.connect(poll)
    timer.start()
    poll()
    if timer.isActive():
        loop.exec()
    return storage.has_media_permission()


def pick_from_album(parent: QWidget) -> storage.MediaItem | None:
    # Android 13+ has a permissionless system Photo Picker; prefer it over the
    # in-app grid. The grid remains as a fallback when pyjnius is unavailable.
    from app.platform.android import photo_picker

    if photo_picker.available():
        uri = photo_picker.pick()
        if not uri:
            return None
        name = ""
        try:
            name = storage.display_name_for_uri(uri)
        except Exception:  # pragma: no cover - provider specific
            logger.debug("Could not query the picked image name", exc_info=True)
        return storage.MediaItem(uri=uri, name=name or "photo")

    if not ensure_permission(parent):
        return None

    try:
        items = storage.query_images()
    except Exception:  # pragma: no cover - device specific
        logger.exception("MediaStore query failed")
        QMessageBox.warning(parent, "无法读取相册", "查询本机照片失败，请改用文件管理器。")
        return None
    if not items:
        QMessageBox.information(parent, "相册为空", "没有找到照片，或照片访问权限未开启。")
        return None

    dialog = GalleryDialog(items, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return dialog.selected


class GalleryDialog(QDialog):
    """Thumbnail grid over MediaStore; thumbnails load lazily."""

    def __init__(self, items: list[storage.MediaItem], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("选择照片")
        self._items = items
        self._selected: storage.MediaItem | None = None
        self._next_index = 0

        from app.platform.file_access import cache_dir

        self._thumb_dir = Path(tempfile.mkdtemp(prefix="image-edit-thumbs-", dir=cache_dir()))
        self._placeholder = self.style().standardIcon(QStyle.StandardPixmap.SP_FileIcon)

        hint = QLabel(f"共 {len(items)} 张照片，点击选择，双击直接打开", self)
        hint.setWordWrap(True)

        self._list = QListWidget(self)
        self._list.setViewMode(QListWidget.ViewMode.IconMode)
        self._list.setIconSize(self._list.iconSize().expandedTo(self._icon_size()))
        self._list.setGridSize(self._grid_size())
        self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list.setMovement(QListWidget.Movement.Static)
        self._list.setSpacing(4)
        self._list.setWordWrap(False)
        self._list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self._list.setUniformItemSizes(True)
        # Qt item views do not scroll by finger drag on Android until a
        # QScroller owns the touch gesture; without this the album grid only
        # responds to the scrollbar, which phones do not show.
        self._scroll_gesture = QScroller.grabGesture(
            self._list.viewport(), QScroller.ScrollerGestureType.TouchGesture
        )
        for index, item in enumerate(items):
            entry = QListWidgetItem(self._placeholder, item.name)
            entry.setData(Qt.ItemDataRole.UserRole, item)
            entry.setData(Qt.ItemDataRole.UserRole + 1, index)
            entry.setToolTip(f"{item.name}\n{item.width} × {item.height}")
            self._list.addItem(entry)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        ok = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("打开")
        ok.setEnabled(False)
        self._buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        self._buttons.accepted.connect(self._accept_selection)
        self._buttons.rejected.connect(self.reject)
        self._list.currentItemChanged.connect(self._selection_changed)
        self._list.itemDoubleClicked.connect(lambda *_: self._accept_selection())

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addWidget(self._list, 1)
        layout.addWidget(self._buttons)

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            geometry = screen.availableGeometry()
            self.resize(
                min(520, max(320, geometry.width() - 24)),
                min(760, max(480, geometry.height() - 24)),
            )
        else:
            self.resize(420, 640)

        self._timer = QTimer(self)
        self._timer.setInterval(12)
        self._timer.timeout.connect(self._load_next_thumbnail)

    @staticmethod
    def _icon_size():
        from PySide6.QtCore import QSize

        return QSize(112, 112)

    @staticmethod
    def _grid_size():
        from PySide6.QtCore import QSize

        return QSize(124, 148)

    @property
    def selected(self) -> storage.MediaItem | None:
        return self._selected

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._timer.isActive() and self._next_index < len(self._items):
            self._timer.start()

    def closeEvent(self, event) -> None:
        self._timer.stop()
        shutil.rmtree(self._thumb_dir, ignore_errors=True)
        super().closeEvent(event)

    def _selection_changed(self, *_: object) -> None:
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
            self._list.currentItem() is not None
        )

    def _accept_selection(self) -> None:
        entry = self._list.currentItem()
        if entry is None:
            return
        self._selected = entry.data(Qt.ItemDataRole.UserRole)
        self.accept()

    def _load_next_thumbnail(self) -> None:
        if self._next_index >= len(self._items):
            self._timer.stop()
            return
        index = self._next_index
        self._next_index += 1
        item = self._items[index]
        thumbnail = self._thumb_dir / f"{index}.png"
        try:
            if storage.thumbnail_to_file(item.uri, thumbnail):
                entry = self._list.item(index)
                if entry is not None:
                    entry.setIcon(QIcon(str(thumbnail)))
        except Exception:  # pragma: no cover - device specific
            logger.debug("Thumbnail failed for %s", item.name, exc_info=True)
