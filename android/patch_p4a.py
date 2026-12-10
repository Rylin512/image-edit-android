"""Patch python-for-android's Qt bootstrap activity.

Two problems are fixed here:

* ``PythonActivity`` extends Qt's ``QtActivity`` but overrides
  ``onActivityResult`` without calling ``super``. Qt's file-dialog helper is
  waiting for that callback, so after the Android SAF picker returns, the Qt
  dialog never closes and the whole app stays in its modal event loop.
* Some Android 13+ builds (for example vivo's Android 17) do not dispatch
  ``OnBackInvokedCallback`` even when the manifest opts in. ``onBackPressed``
  is then the only legacy path, but Qt does not override it. A small listener
  hook lets Python consume Back before the activity finishes.

The workflow clones a pinned p4a revision and runs this script before buildozer;
``patch_deploy.py`` then points ``p4a.source_dir`` at the patched checkout.
"""

from __future__ import annotations

import sys
from pathlib import Path

ACTIVITY = Path(
    "pythonforandroid/bootstraps/qt/build/src/main/java/org/kivy/android/PythonActivity.java"
)

RESULT_OLD = (
    "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
    "        if (this.activityResultListeners == null) return;\n"
)
RESULT_NEW = (
    "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
    "        // Qt's activity delegate needs the SAF result too; p4a used to swallow it.\n"
    "        super.onActivityResult(requestCode, resultCode, intent);\n"
    "        if (this.activityResultListeners == null) return;\n"
)

BACK_ANCHOR = (
    "    // ----------------------------------------------------------------------------\n"
    "    // Listener interface for onActivityResult\n"
)
BACK_BLOCK = (
    "    // ----------------------------------------------------------------------------\n"
    "    // Listener interface for onBackPressed. Some Android 13+ builds do\n"
    "    // not dispatch OnBackInvokedCallback, so Python gets a legacy hook.\n"
    "    //\n\n"
    "    public interface BackPressedListener {\n"
    "        boolean onBackPressed();\n"
    "    }\n\n"
    "    private static List<BackPressedListener> backPressedListeners = null;\n\n"
    "    public static void registerBackPressedListener(BackPressedListener listener) {\n"
    "        if (PythonActivity.backPressedListeners == null)\n"
    "            PythonActivity.backPressedListeners =\n"
    "                    Collections.synchronizedList(new ArrayList<BackPressedListener>());\n"
    "        PythonActivity.backPressedListeners.add(listener);\n"
    "    }\n\n"
    "    public static void unregisterBackPressedListener(BackPressedListener listener) {\n"
    "        if (PythonActivity.backPressedListeners == null) return;\n"
    "        PythonActivity.backPressedListeners.remove(listener);\n"
    "    }\n\n"
    "    @Override\n"
    "    public void onBackPressed() {\n"
    "        if (PythonActivity.backPressedListeners != null) {\n"
    "            synchronized (PythonActivity.backPressedListeners) {\n"
    "                for (BackPressedListener listener : PythonActivity.backPressedListeners) {\n"
    "                    if (listener.onBackPressed()) return;\n"
    "                }\n"
    "            }\n"
    "        }\n"
    "        super.onBackPressed();\n"
    "    }\n\n" + BACK_ANCHOR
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
    changed = False

    if "super.onActivityResult(requestCode, resultCode, intent);" not in text:
        if RESULT_OLD not in text:
            print(f"Could not find the onActivityResult block in {path}", file=sys.stderr)
            return 1
        text = text.replace(RESULT_OLD, RESULT_NEW, 1)
        changed = True

    if "BackPressedListener" not in text:
        if BACK_ANCHOR not in text:
            print(f"Could not find the back-listener anchor in {path}", file=sys.stderr)
            return 1
        text = text.replace(BACK_ANCHOR, BACK_BLOCK, 1)
        changed = True

    if changed:
        path.write_text(text, encoding="utf-8")
        print(f"patched {path}")
    else:
        print(f"already patched {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
