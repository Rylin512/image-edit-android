# Android build (technical preview)

This repository is an Android-focused copy of [Rylin512/image-edit](https://github.com/Rylin512/image-edit).
The desktop application is unchanged; Android deployment is built from the same
source tree with Qt's `pyside6-android-deploy` tool.

## Status

**Adaptation phase.** APK packaging is paused (the workflow is manual-only) while
the shared code gets its mobile profile:

- `app/platform/` stores desktop defaults and the Android overrides in one
  dataclass, so the same changes can be merged back into the desktop repository
- Android gets a compact toolbar, phone-sized window, shallower undo stack and
  smaller live previews
- the OpenGL compute path stays off on Android: its GLSL 3.30 shaders cannot be
  compiled by the GLES context, so the CPU pipeline runs instead

Touch gestures, hit-target sizing, Android file access (SAF) and optional
feature degradation are the next phases.

## How the APK is built

The build runs on GitHub Actions (`.github/workflows/android.yml`) because
`pyside6-android-deploy` only supports Linux/macOS hosts.

Requirements pinned by the tool:

- PySide6/Shiboken Android `aarch64` wheels from `download.qt.io` (not on PyPI)
- Android NDK `28.2.13676358` (r28c) and SDK platform 35
- JDK 21

`android/patch_deploy.py` appends `numpy` to the hard-coded buildozer
requirements (`python3,shiboken6,PySide6`) because image-edit imports numpy at
runtime.

## Local usage

```bash
gh workflow run "Android APK"   # packaging is manual while adaptation is in progress
gh run watch                    # follow the build
gh run download --name image-edit-android-debug
adb install <app>-arm64-v8a-debug.apk
```

Desktop usage is unchanged:

```bash
python scripts/launch.py    # or: python -m app
```

## Known limitations

- Qt Widgets runs on Android but is not designed for touch; the UI still needs a
  compact/touch pass.
- `opencv-contrib` (face detection), `onnxruntime` (matting) and `rawpy` (camera
  RAW) have no python-for-android recipes, so those features are expected to be
  unavailable in the APK.
- Android scoped storage may block `QFile` paths returned by file dialogs; a SAF
  bridge is planned before saving is considered stable.
