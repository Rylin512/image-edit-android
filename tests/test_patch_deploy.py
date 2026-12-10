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
    assert '"android.manifest.intent_filters"' in text
    assert patch_deploy.INTENT_FILTERS in text

    # Running it again must not duplicate the settings.
    _, again = patch_deploy._patch_deploy_tool({tmp_path})
    assert again == []
    assert text.count('"android.add_src"') == 1
    assert text.count('"android.extra_manifest_application_arguments"') == 1
    assert text.count('"android.manifest.intent_filters"') == 1


def test_injects_a_pinned_p4a_source_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("P4A_SOURCE_DIR", "/tmp/patched-p4a")
    deploy = tmp_path / "deploy_lib" / "android"
    deploy.mkdir(parents=True)
    spec_writer = deploy / "buildozer.py"
    spec_writer.write_text(
        '        requirements = "python3,shiboken6,PySide6"\n'
        '        permissions = ", ".join(permissions)\n'
        '        self.set_value("app", "android.permissions", permissions)\n',
        encoding="utf-8",
    )

    patch_deploy._patch_deploy_tool({tmp_path})

    text = spec_writer.read_text(encoding="utf-8")
    assert '"p4a.source_dir"' in text
    assert "/tmp/patched-p4a" in text
