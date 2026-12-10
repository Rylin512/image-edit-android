from __future__ import annotations

from PySide6.QtGui import QImage

from app.platform.android import face_detection


def test_bridge_results_are_mapped_to_image_boxes(monkeypatch) -> None:
    class Bridge:
        @staticmethod
        def detect(png, max_faces):
            assert png.startswith(b"\x89PNG")
            assert max_faces == face_detection.MAX_FACES
            return [100.0, 100.0, 40.0, 0.9]

    monkeypatch.setattr(face_detection, "_autoclass", lambda name: Bridge)
    image = QImage(480, 360, QImage.Format.Format_RGB888)
    image.fill(0)

    found = face_detection.detect(image)

    assert len(found) == 1
    rect = found[0].rect
    assert (rect.x(), rect.y(), rect.width(), rect.height()) == (56, 54, 88, 112)
    assert found[0].detector == "android"
    assert found[0].score == 0.9


def test_zero_eye_distance_is_ignored(monkeypatch) -> None:
    class Bridge:
        @staticmethod
        def detect(png, max_faces):
            return [100.0, 100.0, 0.0, 0.9]

    monkeypatch.setattr(face_detection, "_autoclass", lambda name: Bridge)
    image = QImage(480, 360, QImage.Format.Format_RGB888)
    image.fill(0)

    assert face_detection.detect(image) == []
