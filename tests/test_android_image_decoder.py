from __future__ import annotations

from app.platform.android import image_decoder


def test_android_decoder_is_desktop_safe() -> None:
    assert image_decoder.available() is False


def test_android_decoder_claims_heif_and_avif() -> None:
    assert {".heic", ".heif", ".avif"} <= image_decoder.SUFFIXES
