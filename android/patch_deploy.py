"""Patch the Android deployment tool and buildozer for image-edit.

``pyside6-android-deploy`` hard-codes buildozer's ``requirements`` line to
``python3,shiboken6,PySide6`` and derives permissions only from the Qt wheel.
image-edit needs numpy at runtime, pyjnius/Pillow for the Android file and
format features, plus the media read permissions.

The face detector also needs a tiny Java bridge (``android/java``): pyjnius
cannot hand a Java ``Face[]`` back to Python, so the bridge runs
``android.media.FaceDetector`` and returns a primitive ``float[]``. The
generated spec gets ``android.add_src`` pointing at that directory.

Android 13+ also needs ``android:enableOnBackInvokedCallback="true"`` on the
``<application>`` element so the predictive-back callback is honoured; the
buildozer option injects ``android/extra_manifest_application.xml``. The
activity filters in ``android/intent_filters.xml`` let other apps share images
into the editor (``ACTION_VIEW`` / ``ACTION_SEND``).

buildozer 1.6 also treats preview build-tools (``38.0.0rc1``) as the newest
stable package and fails to install it. Filter prereleases so it keeps a
stable build-tools version instead.

Keep these patches narrow and fail loudly if the expected blocks are gone: that
means an upgrade changed the tools and this script needs revisiting.
"""

from __future__ import annotations

import os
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

PERMISSIONS_ANCHOR = '        self.set_value("app", "android.permissions", permissions)'
JAVA_SRC_DIR = (Path(__file__).resolve().parent / "java").as_posix()
ADD_SRC_LINE = f'        self.set_value("app", "android.add_src", "{JAVA_SRC_DIR}")'
EXTRA_MANIFEST = (Path(__file__).resolve().parent / "extra_manifest_application.xml").as_posix()
EXTRA_MANIFEST_LINE = (
    f'        self.set_value("app", "android.extra_manifest_application_arguments", '
    f'"{EXTRA_MANIFEST}")'
)
INTENT_FILTERS = (Path(__file__).resolve().parent / "intent_filters.xml").as_posix()
INTENT_FILTERS_LINE = (
    f'        self.set_value("app", "android.manifest.intent_filters", "{INTENT_FILTERS}")'
)

BUILDOZER_OLD = (
    "            version = package_name.split(';')[1]\n"
    "\n"
    "            build_tools_versions.append(parse(version))"
)
BUILDOZER_NEW = (
    "            version = package_name.split(';')[1]\n"
    '            if any(tag in version for tag in ("rc", "alpha", "beta")):\n'
    "                continue\n"
    "\n"
    "            build_tools_versions.append(parse(version))"
)


def _patch_deploy_tool(site_roots: set[Path]) -> tuple[list[Path], list[Path]]:
    handled: list[Path] = []
    patched: list[Path] = []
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
            settings = [
                ("android.add_src", ADD_SRC_LINE),
                ("android.extra_manifest_application_arguments", EXTRA_MANIFEST_LINE),
                ("android.manifest.intent_filters", INTENT_FILTERS_LINE),
            ]
            p4a_source = os.environ.get("P4A_SOURCE_DIR", "").strip()
            if p4a_source:
                settings.append(
                    (
                        "p4a.source_dir",
                        f'        self.set_value("app", "p4a.source_dir", "{p4a_source}")',
                    )
                )
            settings_ok = True
            for key, line in settings:
                if key in text:
                    continue
                if PERMISSIONS_ANCHOR not in text:
                    settings_ok = False
                    break
                text = text.replace(PERMISSIONS_ANCHOR, PERMISSIONS_ANCHOR + "\n" + line, 1)
            if not (requirements_ok and permissions_ok and settings_ok):
                print(f"Could not find the blocks to patch in {path}", file=sys.stderr)
                continue
            handled.append(path)
            if text != original:
                path.write_text(text, encoding="utf-8")
                patched.append(path)
    return handled, patched


def _patch_buildozer(site_roots: set[Path]) -> tuple[list[Path], list[Path]]:
    handled: list[Path] = []
    patched: list[Path] = []
    for root in site_roots:
        for path in root.glob("**/buildozer/targets/android.py"):
            original = path.read_text(encoding="utf-8")
            if "any(tag in version for tag in" in original:
                handled.append(path)
                continue
            if BUILDOZER_OLD not in original:
                print(f"Could not find the build-tools block to patch in {path}", file=sys.stderr)
                continue
            path.write_text(original.replace(BUILDOZER_OLD, BUILDOZER_NEW), encoding="utf-8")
            handled.append(path)
            patched.append(path)
    return handled, patched


def main() -> int:
    site_roots = {Path(entry) for entry in sys.path if entry and Path(entry).is_dir()}

    deploy_handled, deploy_patched = _patch_deploy_tool(site_roots)
    buildozer_handled, buildozer_patched = _patch_buildozer(site_roots)

    if not deploy_handled:
        print("Could not find the deploy_lib/android/buildozer.py to patch", file=sys.stderr)
        return 1
    if not buildozer_handled:
        print("Could not find the installed buildozer to patch", file=sys.stderr)
        return 1

    for path in deploy_handled + buildozer_handled:
        state = "patched" if path in deploy_patched + buildozer_patched else "already patched"
        print(f"{state} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
