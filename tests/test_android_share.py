from __future__ import annotations

from app.platform.android import share


def test_share_is_desktop_safe() -> None:
    assert share.available() is False


def test_share_image_stages_and_calls_the_system_share(
    window, sample_image_path, monkeypatch
) -> None:
    assert window.load_path(sample_image_path)
    calls = []

    def fake_share(path, name, mime_type):
        calls.append((path, name, mime_type))
        return True

    monkeypatch.setattr(share, "share_file", fake_share)

    window.share_image()

    assert len(calls) == 1
    path, name, mime_type = calls[0]
    assert path.suffix == ".jpg"
    assert name.endswith(".jpg")
    assert mime_type == "image/jpeg"
