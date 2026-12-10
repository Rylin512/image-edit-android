from __future__ import annotations

from android import patch_p4a


def test_forwards_activity_results_to_qt(tmp_path) -> None:
    activity = tmp_path / patch_p4a.ACTIVITY
    activity.parent.mkdir(parents=True)
    activity.write_text(
        "class PythonActivity {\n"
        "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
        "        if (this.activityResultListeners == null) return;\n"
        "        this.onResume();\n"
        "    }\n}\n",
        encoding="utf-8",
    )

    assert patch_p4a.main([str(tmp_path)]) == 0

    text = activity.read_text(encoding="utf-8")
    assert "super.onActivityResult(requestCode, resultCode, intent);" in text
    # Running it again must not add a second call.
    assert patch_p4a.main([str(tmp_path)]) == 0
    assert text.count("super.onActivityResult") == 1
