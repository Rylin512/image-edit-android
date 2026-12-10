from __future__ import annotations

from android import patch_p4a


def test_patches_activity_results_and_back_hook(tmp_path) -> None:
    activity = tmp_path / patch_p4a.ACTIVITY
    activity.parent.mkdir(parents=True)
    activity.write_text(
        "class PythonActivity {\n"
        "    // ----------------------------------------------------------------------------\n"
        "    // Listener interface for onActivityResult\n"
        "\n"
        "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
        "        if (this.activityResultListeners == null) return;\n"
        "        this.onResume();\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )

    assert patch_p4a.main([str(tmp_path)]) == 0

    text = activity.read_text(encoding="utf-8")
    assert "super.onActivityResult(requestCode, resultCode, intent);" in text
    assert "BackPressedListener" in text
    assert "public void onBackPressed()" in text
    assert text.count("super.onActivityResult") == 1
    assert text.count("public void onBackPressed()") == 1

    # Running it again must not duplicate either patch.
    assert patch_p4a.main([str(tmp_path)]) == 0
    assert activity.read_text(encoding="utf-8") == text
