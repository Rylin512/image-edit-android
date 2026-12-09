from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtGui import QColor, QImage

from app.core.document import ImageDocument
from app.platform import file_access


def test_content_uris_are_recognised() -> None:
    assert file_access.is_content_uri("content://media/external/images/media/42")
    assert not file_access.is_content_uri("/sdcard/photo.jpg")


def test_display_name_falls_back_to_the_uri_segment() -> None:
    uri = "content://com.android.providers.media.documents/document/image%3A42"

    name = file_access.display_name_for(uri)

    assert name == "image:42"


def test_suffix_comes_from_the_name_or_the_filter() -> None:
    assert file_access.suffix_for_name("photo.JPG") == ".jpg"
    assert file_access.suffix_for_name("photo", "JPEG 图片 (*.jpg *.jpeg)") == ".jpg"
    assert file_access.suffix_for_name("photo") == ".png"


def test_stage_file_uses_a_unique_writable_directory(qapp) -> None:
    first = file_access.stage_file("../../evil name.png")
    second = file_access.stage_file("../../evil name.png")
    try:
        assert first.parent != second.parent
        assert first.name.endswith("evil name.png")
        first.write_bytes(b"data")
        assert first.read_bytes() == b"data"
    finally:
        shutil.rmtree(first.parent, ignore_errors=True)
        shutil.rmtree(second.parent, ignore_errors=True)


def test_save_target_accepts_a_content_uri(qapp, monkeypatch) -> None:
    monkeypatch.setattr(
        file_access.QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (
            "content://com.android.providers.media.documents/document/photo%3A1",
            "PNG 图片 (*.png)",
        ),
    )

    target = file_access.choose_save_target(None, "photo.png", "PNG 图片 (*.png)", ".png")

    assert target is not None
    assert target.is_content_uri
    assert target.display_name == "photo:1.png"
    assert target.suffix == ".png"


def test_write_file_to_a_local_target_is_atomic(tmp_path: Path) -> None:
    source = tmp_path / "source.bin"
    source.write_bytes(b"payload")
    target = file_access.SaveTarget(
        display_name="out.png",
        suffix=".png",
        path=tmp_path / "out.png",
    )

    assert file_access.write_file_to_target(target, source)

    assert target.path is not None
    assert target.path.read_bytes() == b"payload"
    assert not (tmp_path / "out.png.tmp-image-edit").exists()


def test_document_can_encode_without_touching_the_current_path(qapp, tmp_path: Path) -> None:
    document = ImageDocument()
    image = QImage(8, 6, QImage.Format.Format_RGB32)
    image.fill(QColor("#336699"))
    document.replace_image(image, modified=True)
    original_path = document.path
    staging = tmp_path / "staging.png"

    assert document.save(staging, update_state=False)

    assert staging.is_file()
    assert document.path is original_path
    assert document.is_modified


def test_display_name_override_drives_the_title(qapp) -> None:
    document = ImageDocument()
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    image.fill(QColor("#000000"))
    document.replace_image(image, modified=False)

    document.set_display_name("IMG_0001.jpg")

    assert document.display_name == "IMG_0001.jpg"
