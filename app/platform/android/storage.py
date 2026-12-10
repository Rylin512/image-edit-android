"""MediaStore and SAF access through pyjnius.

The helpers deliberately keep the JNI surface small: bytes move between Java
streams directly, so large photos never have to be materialised as Python
objects twice.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

REQUEST_CODE = 0x494D
_BYTE_BUFFER = 1 << 16


@dataclass(frozen=True)
class MediaItem:
    uri: str
    name: str
    mime: str = ""
    date_added: int = 0
    width: int = 0
    height: int = 0


def available() -> bool:
    """True on Android when pyjnius made it into the APK."""
    if sys.platform != "android":
        return False
    try:
        import jnius  # noqa: F401
    except ImportError:
        logger.warning("pyjnius is unavailable; Android media access is limited")
        return False
    return True


def _autoclass(name: str):
    from jnius import autoclass

    return autoclass(name)


def sdk_int() -> int:
    return int(_autoclass("android.os.Build$VERSION").SDK_INT)


def activity():
    """The Qt Android activity, or an Application context as a fallback."""
    try:
        return _autoclass("org.qtproject.qt.android.QtNative").activity()
    except Exception:  # pragma: no cover - Qt version specific
        logger.debug("QtNative.activity() is not exposed", exc_info=True)

    # QtNative.activity() is package-private in Qt 6, so pyjnius' public-method
    # view cannot reach it. Reflection on our own app class is allowed.
    try:
        qt_class = _autoclass("java.lang.Class").forName("org.qtproject.qt.android.QtNative")
        methods = qt_class.getDeclaredMethods()
        for index in range(len(methods)):
            method = methods[index]
            if str(method.getName()) != "activity":
                continue
            if len(method.getParameterTypes()) != 0:
                continue
            method.setAccessible(True)
            found = method.invoke(None, [])
            if found is not None:
                return found
    except Exception:  # pragma: no cover - device specific
        logger.debug("Reflection could not reach QtNative.activity()", exc_info=True)

    try:
        thread = _autoclass("android.app.ActivityThread").currentActivityThread()
        return thread.getApplication()
    except Exception:  # pragma: no cover - device specific
        logger.debug("Could not resolve an Android context", exc_info=True)
        return None


def resolver():
    context = activity()
    if context is None:
        raise RuntimeError("Android context is unavailable")
    return context.getContentResolver()


def permission_names() -> list[str]:
    permission = _autoclass("android.Manifest$permission")
    if sdk_int() >= 33:
        names = [permission.READ_MEDIA_IMAGES]
        if sdk_int() >= 34:
            try:
                names.append(permission.READ_MEDIA_VISUAL_USER_SELECTED)
            except AttributeError:  # pragma: no cover - older headers
                pass
        return names
    return [permission.READ_EXTERNAL_STORAGE]


def has_media_permission() -> bool:
    context = activity()
    if context is None:
        return False
    package_manager = _autoclass("android.content.pm.PackageManager")
    for name in permission_names():
        try:
            if context.checkSelfPermission(name) == package_manager.PERMISSION_GRANTED:
                return True
        except Exception:  # pragma: no cover - device specific
            continue
    return False


def request_media_permission() -> bool:
    """Show the system permission dialog; the caller polls for the result."""
    context = activity()
    if context is None:
        return False
    try:
        context.requestPermissions(permission_names(), REQUEST_CODE)
    except Exception:  # pragma: no cover - no Activity, not declared, ...
        logger.exception("Could not request the media permission")
        return False
    return True


def query_images(limit: int = 1000) -> list[MediaItem]:
    """Newest-first images from the shared MediaStore."""
    media = _autoclass("android.provider.MediaStore$Images$Media")
    content_uris = _autoclass("android.content.ContentUris")
    collection = media.EXTERNAL_CONTENT_URI
    projection = ["_id", "_display_name", "mime_type", "date_added", "width", "height"]
    selection = "is_pending=0" if sdk_int() >= 29 else None

    cursor = resolver().query(collection, projection, selection, None, "date_added DESC")
    if cursor is None:
        return []
    items: list[MediaItem] = []
    try:
        id_column = cursor.getColumnIndexOrThrow("_id")
        name_column = cursor.getColumnIndexOrThrow("_display_name")
        mime_column = cursor.getColumnIndex("mime_type")
        date_column = cursor.getColumnIndex("date_added")
        width_column = cursor.getColumnIndex("width")
        height_column = cursor.getColumnIndex("height")
        while cursor.moveToNext() and len(items) < limit:
            media_id = int(cursor.getLong(id_column))
            uri = content_uris.withAppendedId(collection, media_id)
            name = cursor.getString(name_column) or f"photo-{media_id}"
            items.append(
                MediaItem(
                    uri=str(uri.toString()),
                    name=name,
                    mime=(cursor.getString(mime_column) if mime_column >= 0 else "") or "",
                    date_added=int(cursor.getLong(date_column)) if date_column >= 0 else 0,
                    width=int(cursor.getInt(width_column)) if width_column >= 0 else 0,
                    height=int(cursor.getInt(height_column)) if height_column >= 0 else 0,
                )
            )
    finally:
        cursor.close()
    return items


def display_name_for_uri(uri_string: str) -> str:
    uri = _autoclass("android.net.Uri").parse(uri_string)
    columns = _autoclass("android.provider.OpenableColumns")
    cursor = resolver().query(uri, [columns.DISPLAY_NAME], None, None, None)
    if cursor is None:
        return ""
    try:
        index = cursor.getColumnIndex(columns.DISPLAY_NAME)
        if index >= 0 and cursor.moveToFirst():
            return cursor.getString(index) or ""
    finally:
        cursor.close()
    return ""


def _transfer(reader, writer) -> None:
    """Copy one Java stream into another, avoiding Python byte[] churn."""
    if sdk_int() >= 33:
        try:
            reader.transferTo(writer)
            return
        except Exception:  # pragma: no cover - API/implementation specific
            logger.debug("InputStream.transferTo failed; using a buffer", exc_info=True)

    buffer = bytearray(_BYTE_BUFFER)
    while True:
        count = int(reader.read(buffer))
        if count <= 0:
            break
        try:
            writer.write(buffer, 0, count)
        except TypeError:  # pragma: no cover - binding differences
            writer.write(bytes(memoryview(buffer)[:count]))


def copy_uri_to_file(uri_string: str, destination: Path) -> bool:
    uri = _autoclass("android.net.Uri").parse(uri_string)
    source = resolver().openInputStream(uri)
    if source is None:
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    output = _autoclass("java.io.FileOutputStream")(str(destination))
    try:
        _transfer(source, output)
    finally:
        output.close()
        source.close()
    return destination.is_file() and destination.stat().st_size > 0


def copy_file_to_uri(source_path: Path, uri_string: str) -> bool:
    uri = _autoclass("android.net.Uri").parse(uri_string)
    output = resolver().openOutputStream(uri)
    if output is None:
        return False
    source = _autoclass("java.io.FileInputStream")(str(source_path))
    try:
        _transfer(source, output)
        output.flush()
    finally:
        source.close()
        output.close()
    return True


def save_to_album(
    source_path: Path,
    display_name: str,
    mime_type: str = "image/jpeg",
) -> str | None:
    """Insert a finished file into Pictures/ImageEdit and publish it.

    Returns the MediaStore content URI, or None on failure / unsupported
    Android versions (RELATIVE_PATH and IS_PENDING need Android 10+).
    """
    if sdk_int() < 29:
        logger.warning("MediaStore album insert requires Android 10 or newer")
        return None

    media = _autoclass("android.provider.MediaStore$Images$Media")
    columns = _autoclass("android.provider.MediaStore$MediaColumns")
    values = _autoclass("android.content.ContentValues")()
    values.put(columns.DISPLAY_NAME, display_name)
    values.put(columns.MIME_TYPE, mime_type)
    values.put(columns.RELATIVE_PATH, "Pictures/ImageEdit")
    values.put(columns.IS_PENDING, 1)

    content = resolver()
    uri = content.insert(media.EXTERNAL_CONTENT_URI, values)
    if uri is None:
        logger.warning("MediaStore rejected the album insert")
        return None

    output = None
    source = None
    try:
        output = content.openOutputStream(uri)
        if output is None:
            raise RuntimeError("MediaStore returned no output stream")
        source = _autoclass("java.io.FileInputStream")(str(source_path))
        _transfer(source, output)
        output.flush()
    except Exception:  # pragma: no cover - device/provider specific
        logger.exception("Could not write the album image")
        try:
            content.delete(uri, None, None)
        except Exception:
            logger.debug("Could not delete the failed album entry", exc_info=True)
        return None
    finally:
        if source is not None:
            source.close()
        if output is not None:
            output.close()

    try:
        values.clear()
        values.put(columns.IS_PENDING, 0)
        content.update(uri, values, None, None)
    except Exception:  # pragma: no cover - device/provider specific
        logger.exception("Could not publish the album image")
        try:
            content.delete(uri, None, None)
        except Exception:
            logger.debug("Could not delete the unpublished album entry", exc_info=True)
        return None
    return str(uri.toString())


def thumbnail_to_file(uri_string: str, destination: Path) -> bool:
    """Render a MediaStore thumbnail into a cache file with Java's decoder."""
    if sdk_int() < 29:
        return False
    uri = _autoclass("android.net.Uri").parse(uri_string)
    bitmap = resolver().loadThumbnail(uri, _autoclass("android.util.Size")(256, 256), None)
    if bitmap is None:
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    output = _autoclass("java.io.FileOutputStream")(str(destination))
    compress_format = _autoclass("android.graphics.Bitmap$CompressFormat")
    try:
        # PNG keeps the cache file readable by Qt's built-in PNG handler even
        # when the APK ships without the dynamic imageformat plugins.
        bitmap.compress(compress_format.PNG, 100, output)
    finally:
        output.close()
        bitmap.recycle()
    return destination.is_file() and destination.stat().st_size > 0
