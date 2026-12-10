from __future__ import annotations

from app.platform.android import gallery, photo_picker, storage


def test_system_picker_is_desktop_safe() -> None:
    assert photo_picker.available() is False


def test_album_prefers_the_system_picker(monkeypatch) -> None:
    monkeypatch.setattr(photo_picker, "available", lambda: True)
    monkeypatch.setattr(photo_picker, "pick", lambda: "content://img/picked")
    monkeypatch.setattr(storage, "display_name_for_uri", lambda uri: "picked.jpg")

    item = gallery.pick_from_album(None)

    assert item is not None
    assert item.uri == "content://img/picked"
    assert item.name == "picked.jpg"
