from __future__ import annotations

from android import patch_p4a


def test_patches_results_back_and_key_handling(tmp_path) -> None:
    activity = tmp_path / patch_p4a.ACTIVITY
    activity.parent.mkdir(parents=True)

    prefix = (
        "class PythonActivity {\n"
        "    long lastBackClick = SystemClock.elapsedRealtime();\n"
        "\n"
        "    @Override\n"
        "    public boolean onKeyDown(int keyCode, KeyEvent event) {\n"
        "        // If it wasn't the Back key or there's no web page history, bubble up to "
        "the default\n"
        "        // system behavior (probably exit the activity)\n"
        "        if (SystemClock.elapsedRealtime() - lastBackClick > 2000) {\n"
        "            lastBackClick = SystemClock.elapsedRealtime();\n"
        '            Toast.makeText(this, "Click again to close the app", '
        "Toast.LENGTH_LONG).show();\n"
        "            return true;\n"
        "        }\n"
        "\n"
        "        lastBackClick = SystemClock.elapsedRealtime();\n"
        "        return super.onKeyDown(keyCode, event);\n"
        "    }\n"
        "\n"
    )
    suffix = (
        "    // ----------------------------------------------------------------------------\n"
        "    // Listener interface for onActivityResult\n"
        "\n"
        "    protected void onActivityResult(int requestCode, int resultCode, Intent intent) {\n"
        "        if (this.activityResultListeners == null) return;\n"
        "        this.onResume();\n"
        "    }\n"
        "}\n"
    )
    activity.write_text(prefix + suffix, encoding="utf-8")

    assert patch_p4a.main([str(tmp_path)]) == 0

    text = activity.read_text(encoding="utf-8")
    assert "super.onActivityResult(requestCode, resultCode, intent);" in text
    assert "Click again to close the app" not in text
    assert "keyCode == KeyEvent.KEYCODE_BACK && notifyBackPressed()" in text
    assert "BackPressedListener" in text
    assert "private static boolean notifyBackPressed()" in text
    assert "public void onBackPressed()" in text

    # Running it again must not duplicate either patch.
    assert patch_p4a.main([str(tmp_path)]) == 0
    assert activity.read_text(encoding="utf-8") == text
