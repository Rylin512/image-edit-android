"""Extend the generated Android manifest and requirement list.

``pyside6-android-deploy`` hard-codes buildozer's ``requirements`` line to
``python3,shiboken6,PySide6`` and derives permissions only from the Qt wheel.
image-edit needs numpy at runtime and pyjnius for MediaStore/SAF access, plus
the media read permissions. Keep this patch narrow and fail loudly if the
expected blocks are gone: that means a PySide6 upgrade changed the deployment
tool and this script needs revisiting.
"""

from __future__ import annotations

import sys
from pathlib import Path

OLD = '"python3,shiboken6,PySide6"'
NEW = '"python3,shiboken6,PySide6,numpy,pyjnius,Pillow,libwebp"'

PERMISSIONS_OLD = (
    '        permissions = ", ".join(permissions)\n'
    '        self.set_value("app", "android.permissions", permissions)'
)
PERMISSIONS_NEW = (
    '        permissions = ", ".join(permissions)\n'
    "        extra_permissions = (\n"
    '            "android.permission.READ_MEDIA_IMAGES,"\n'
    '            "android.permission.READ_MEDIA_VISUAL_USER_SELECTED,"\n'
    '            "android.permission.READ_EXTERNAL_STORAGE"\n'
    "        )\n"
    '        permissions = f"{permissions},{extra_permissions}" if permissions '
    "else extra_permissions\n"
    '        self.set_value("app", "android.permissions", permissions)'
)


def main() -> int:
    site_roots = {Path(entry) for entry in sys.path if entry and Path(entry).is_dir()}
    patched: list[Path] = []
    handled: list[Path] = []
    for root in site_roots:
        for path in root.glob("**/deploy_lib/android/buildozer.py"):
            original = path.read_text(encoding="utf-8")
            text = original
            requirements_ok = NEW in text
            if OLD in text:
                text = text.replace(OLD, NEW)
                requirements_ok = True
            permissions_ok = "READ_MEDIA_IMAGES" in text
            if not permissions_ok and PERMISSIONS_OLD in text:
                text = text.replace(PERMISSIONS_OLD, PERMISSIONS_NEW)
                permissions_ok = True
            if not (requirements_ok and permissions_ok):
                print(
                    f"Could not find the blocks to patch in {path}",
                    file=sys.stderr,
                )
                continue
            handled.append(path)
            if text != original:
                path.write_text(text, encoding="utf-8")
                patched.append(path)
    if not handled:
        print("Could not find the buildozer requirements line to patch", file=sys.stderr)
        return 1
    for path in handled:
        state = "patched" if path in patched else "already patched"
        print(f"{state} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
