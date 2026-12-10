from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QScroller

from app.platform.android.gallery import GalleryDialog
from app.platform.android.storage import MediaItem


def test_album_grid_has_touch_scrolling(qapp) -> None:
    dialog = GalleryDialog([MediaItem(uri="content://photo/1", name="photo.jpg")])
    try:
        dialog.show()
        # Qt assigns a fresh custom gesture id per grabGesture call, so compare
        # against the id the dialog itself registered.
        assert dialog._scroll_gesture != Qt.GestureType.CustomGesture
        assert QScroller.grabbedGesture(dialog._list.viewport()) == dialog._scroll_gesture
    finally:
        dialog.close()
