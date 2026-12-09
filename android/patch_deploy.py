"""Allow numpy in the python-for-android requirement list.

``pyside6-android-deploy`` hard-codes buildozer's ``requirements`` line to
``python3,shiboken6,PySide6``. image-edit imports numpy at runtime, so append it
before buildozer runs. Keep this patch narrow and fail loudly if the expected
line is gone: that means a PySide6 upgrade changed the deployment tool and this
script needs revisiting.
"""

from __future__ import annotations

import sys
from pathlib import Path

OLD = '"python3,shiboken6,PySide6"'
NEW = '"python3,shiboken6,PySide6,numpy"'


def main() -> int:
    site_roots = {Path(entry) for entry in sys.path if entry and Path(entry).is_dir()}
    patched: list[Path] = []
    for root in site_roots:
        for path in root.glob("**/deploy_lib/android/buildozer.py"):
            text = path.read_text(encoding="utf-8")
            if OLD in text:
                path.write_text(text.replace(OLD, NEW), encoding="utf-8")
                patched.append(path)
    if not patched:
        print("Could not find the buildozer requirements line to patch", file=sys.stderr)
        return 1
    for path in patched:
        print(f"patched {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
