from __future__ import annotations

from android import patch_deploy


def test_adds_the_java_bridge_source_directory(tmp_path) -> None:
    deploy = tmp_path / "deploy_lib" / "android"
    deploy.mkdir(parents=True)
    spec_writer = deploy / "buildozer.py"
    spec_writer.write_text(
        '        requirements = "python3,shiboken6,PySide6"\n'
        '        permissions = ", ".join(permissions)\n'
        '        self.set_value("app", "android.permissions", permissions)\n',
        encoding="utf-8",
    )

    handled, patched = patch_deploy._patch_deploy_tool({tmp_path})

    assert handled == [spec_writer]
    assert patched == [spec_writer]
    text = spec_writer.read_text(encoding="utf-8")
    assert '"android.add_src"' in text
    assert patch_deploy.JAVA_SRC_DIR in text
    assert '"android.extra_manifest_application_arguments"' in text
    assert patch_deploy.EXTRA_MANIFEST in text

    # Running it again must not duplicate the settings.
    _, again = patch_deploy._patch_deploy_tool({tmp_path})
    assert again == []
    assert text.count('"android.add_src"') == 1
    assert text.count('"android.extra_manifest_application_arguments"') == 1
