from __future__ import annotations

from app.platform.android import intents


class _Uri:
    def __init__(self, value: str) -> None:
        self.value = value

    def toString(self) -> str:
        return self.value


class _Item:
    def __init__(self, value: str) -> None:
        self.value = value

    def getUri(self) -> _Uri:
        return _Uri(self.value)


class _Clip:
    def __init__(self, value: str) -> None:
        self.value = value

    def getItemCount(self) -> int:
        return 1

    def getItemAt(self, index: int) -> _Item:
        return _Item(self.value)


class _Intent:
    def __init__(self, action, *, data=None, stream=None, clip=None) -> None:
        self.action = action
        self.data = data
        self.stream = stream
        self.clip = clip

    def getAction(self) -> str:
        return self.action

    def getData(self) -> _Uri | None:
        return _Uri(self.data) if self.data else None

    def getParcelableExtra(self, name: str) -> _Uri | None:
        return _Uri(self.stream) if self.stream else None

    def getClipData(self):
        return _Clip(self.clip) if self.clip else None


def test_view_intent_yields_the_content_uri() -> None:
    intent = _Intent(intents.ACTION_VIEW, data="content://img/1")

    assert intents.extract_image_uri(intent) == "content://img/1"


def test_send_intent_uses_the_stream_or_clip_data() -> None:
    assert (
        intents.extract_image_uri(_Intent(intents.ACTION_SEND, stream="content://img/2"))
        == "content://img/2"
    )
    assert (
        intents.extract_image_uri(_Intent(intents.ACTION_SEND, clip="content://img/3"))
        == "content://img/3"
    )


def test_other_intents_and_non_content_uris_are_ignored() -> None:
    assert intents.extract_image_uri(_Intent("android.intent.action.MAIN")) is None
    assert intents.extract_image_uri(_Intent(intents.ACTION_VIEW, data="file:///tmp/x")) is None
    assert intents.extract_image_uri(None) is None


def test_intents_are_desktop_safe() -> None:
    assert intents.available() is False


def test_shared_image_is_copied_and_opened(window, monkeypatch, sample_image) -> None:
    from app.platform.android import storage

    monkeypatch.setattr(storage, "display_name_for_uri", lambda uri: "shared.png")

    def fake_copy(uri, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        return sample_image.save(str(destination))

    monkeypatch.setattr(storage, "copy_uri_to_file", fake_copy)

    window.open_shared_image("content://img/shared")

    assert not window.document.is_empty
    assert window.document.display_name == "shared.png"
