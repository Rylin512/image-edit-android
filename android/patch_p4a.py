"""Patch python-for-android's Qt bootstrap activity.

``PythonActivity`` extends Qt's ``QtActivity`` but overrides
``onActivityResult`` without calling ``super``. Qt's file-dialog helper is
waiting for that callback, so after the Android SAF picker returns, the Qt
dialog never closes and the whole app stays in its modal event loop.

The workflow clones a pinned p4a revision and runs this script before buildozer;
``patch_deploy.py`` then points ``p4a.source_dir`` at the patched checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

ACTIVITY = Path(
    "pythonforandroid/bootstraps/qt/build/src/main/java/org/kivy/android/PythonActivity.java"
)

OLD = (
    "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
    "        if (this.activityResultListeners == null) return;\n"
)
NEW = (
    "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
    "        // Qt's activity delegate needs the SAF result too; p4a used to swallow it.\n"
    "        super.onActivityResult(requestCode, resultCode, intent);\n"
    "        if (this.activityResultListeners == null) return;\n"
)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: patch_p4a.py <python-for-android checkout>", file=sys.stderr)
        return 2
    path = Path(args[0]) / ACTIVITY
    if not path.is_file():
        print(f"Could not find {path}", file=sys.stderr)
        return 1
    text = path.read_text(encoding="utf-8")
    if "super.onActivityResult(requestCode, resultCode, intent);" in text:
        print(f"already patched {path}")
        return 0
    if OLD not in text:
        print(f"Could not find the onActivityResult block in {path}", file=sys.stderr)
        return 1
    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print(f"patched {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
