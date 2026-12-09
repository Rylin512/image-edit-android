"""File access behind one interface for desktop and Android.

Desktop keeps the native ``QFileDialog`` and real filesystem paths. Android
cannot hand out writable paths for SAF/MediaStore content, so:

* opening copies the selected content URI into the app cache before the normal
  decoder pipeline sees it;
* saving encodes into a staging file and streams that file into the URI chosen
  through the system save dialog.

The Android-specific JNI helpers are imported lazily; when pyjnius is absent
(for example in the desktop test suite) the desktop path stays in use.
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from app.platform import detect_profile
from app.utils.files import suffix_from_filter

logger = logging.getLogger(__name__)

CONTENT_SCHEME = "content://"


@dataclass
class OpenedFile:
    """A file ready for the decoder, plus the name to display."""

    local_path: Path
    display_name: str
    uri: str = ""
    can_write: bool = False


@dataclass
class SaveTarget:
    """Where a finished image should go."""

    display_name: str
    suffix: str = ".png"
    path: Path | None = None
    uri: str = ""

    @property
    def is_content_uri(self) -> bool:
        return bool(self.uri)


def is_content_uri(value: str | Path) -> bool:
    return str(value).startswith(CONTENT_SCHEME)


def cache_dir() -> Path:
    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    path = Path(location) if location else Path(tempfile.gettempdir())
    path.mkdir(parents=True, exist_ok=True)
    return path


def _safe_name(name: str) -> str:
    cleaned = "".join(ch for ch in name if ch not in '\\/:*?"<>|').strip()
    return cleaned or "image"


def stage_file(name: str, *, prefix: str = "image-edit-open-") -> Path:
    """A fresh directory plus a safe filename for a cache copy."""
    directory = Path(tempfile.mkdtemp(prefix=prefix, dir=cache_dir()))
    return directory / _safe_name(name)


def suffix_for_name(name: str, selected_filter: str = "") -> str:
    suffix = Path(name).suffix.lower()
    return suffix or suffix_from_filter(selected_filter)


def display_name_for(value: str | Path, selected_filter: str = "") -> str:
    """Best-effort display name for a path or content URI."""
    text = str(value)
    if is_content_uri(text):
        from app.platform.android import storage

        try:
            name = storage.display_name_for_uri(text)
        except Exception:  # pragma: no cover - JNI/device specific
            logger.debug("Could not query the content URI display name", exc_info=True)
            name = ""
        if not name:
            name = unquote(urlparse(text).path.rsplit("/", 1)[-1])
        if name:
            return name
        return f"图片{suffix_for_name('', selected_filter)}"
    return Path(text).name


# -- opening -------------------------------------------------------------
def open_image(parent: QWidget, start_dir: Path, name_filter: str) -> OpenedFile | None:
    """Ask the user for an image and return a local path ready for decoding."""
    if detect_profile().is_android:
        return _open_android(parent, start_dir, name_filter)

    path, _ = QFileDialog.getOpenFileName(parent, "打开图片", str(start_dir), name_filter)
    if not path:
        return None
    target = Path(path)
    return OpenedFile(target, target.name)


def _open_android(parent: QWidget, start_dir: Path, name_filter: str) -> OpenedFile | None:
    from app.platform.android import gallery, storage

    if storage.available():
        choice = gallery.ask_open_source(parent)
        if choice == gallery.SOURCE_ALBUM:
            if gallery.ensure_permission(parent):
                item = gallery.pick_from_album(parent)
                if item is None:
                    return None
                destination = stage_file(item.name)
                try:
                    if storage.copy_uri_to_file(item.uri, destination):
                        return OpenedFile(destination, item.name, uri=item.uri)
                except Exception:  # pragma: no cover - device specific
                    logger.exception("Could not copy the gallery photo")
                QMessageBox.warning(
                    parent,
                    "打开失败",
                    f"无法读取相册里的照片：\n{item.name}",
                )
                return None
            # Permission denied: fall through to the system file picker.
        elif choice != gallery.SOURCE_FILES:
            return None

    path, _ = QFileDialog.getOpenFileName(parent, "打开图片", str(start_dir), name_filter)
    return _opened_from_selection(path, parent)


def _opened_from_selection(value: str, parent: QWidget) -> OpenedFile | None:
    if not value:
        return None
    if not is_content_uri(value):
        target = Path(value)
        return OpenedFile(target, target.name)

    name = display_name_for(value)
    destination = stage_file(name)
    from app.platform.android import storage

    try:
        if storage.available() and storage.copy_uri_to_file(value, destination):
            return OpenedFile(destination, name, uri=value)
    except Exception:  # pragma: no cover - device specific
        logger.exception("Could not copy the selected content URI")
    if _copy_with_qfile(value, destination):
        return OpenedFile(destination, name, uri=value)

    QMessageBox.warning(
        parent,
        "打开失败",
        "无法读取所选文件。\n请改用「文件管理器」重新选择，或换一张照片。",
    )
    return None


def _copy_with_qfile(uri: str, destination: Path) -> bool:
    """Last-resort content URI read through QFile (supported on newer Qt)."""
    from PySide6.QtCore import QFile, QIODevice

    source = QFile(uri)
    if not source.open(QIODevice.OpenModeFlag.ReadOnly):
        return False
    try:
        data = bytes(source.readAll())
    finally:
        source.close()
    if not data:
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    return True


# -- saving --------------------------------------------------------------
def choose_save_target(
    parent: QWidget,
    suggested: str | Path,
    name_filter: str,
    fallback_suffix: str = ".png",
) -> SaveTarget | None:
    """Ask for a save destination and describe how to write to it."""
    start = str(suggested)
    path, selected_filter = QFileDialog.getSaveFileName(parent, "保存图片", start, name_filter)
    if not path:
        return None

    if is_content_uri(path):
        name = display_name_for(path, selected_filter)
        suffix = Path(name).suffix.lower() or fallback_suffix
        if not Path(name).suffix:
            name = f"{name}{suffix}"
        return SaveTarget(display_name=name, suffix=suffix, uri=path)

    target = Path(path)
    suffix = suffix_for_name(target.name, selected_filter)
    if not target.suffix:
        target = target.with_suffix(suffix)
    return SaveTarget(display_name=target.name, suffix=suffix, path=target)


def write_file_to_target(target: SaveTarget, source: Path) -> bool:
    """Copy a finished staging file to the chosen destination."""
    if target.is_content_uri:
        from app.platform.android import storage

        try:
            if storage.available() and storage.copy_file_to_uri(source, target.uri):
                return True
        except Exception:  # pragma: no cover - device specific
            logger.exception("Could not stream the image to its content URI")
        return _write_with_qfile(target.uri, source)

    if target.path is None:
        return False
    try:
        _atomic_copy(source, target.path)
    except OSError:
        logger.exception("Could not write %s", target.path)
        return False
    return True


def write_bytes_to_target(target: SaveTarget, data: bytes) -> bool:
    staging = stage_file(target.display_name, prefix="image-edit-save-")
    try:
        staging.write_bytes(data)
        return write_file_to_target(target, staging)
    finally:
        shutil.rmtree(staging.parent, ignore_errors=True)


def _write_with_qfile(uri: str, source: Path) -> bool:
    """Last-resort content URI write through QFile."""
    from PySide6.QtCore import QFile, QIODevice

    try:
        data = source.read_bytes()
    except OSError:
        return False
    handle = QFile(uri)
    if not handle.open(QIODevice.OpenModeFlag.WriteOnly):
        return False
    try:
        handle.write(data)
    finally:
        handle.close()
    return True


def _atomic_copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_name(target.name + ".tmp-image-edit")
    try:
        shutil.copyfile(source, staging)
        os.replace(staging, target)
    finally:
        if staging.exists():
            staging.unlink(missing_ok=True)
