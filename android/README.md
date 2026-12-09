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
- the compute pipeline has an OpenGL ES 3.0 backend: the same shader bodies are
  compiled with an ES header, 16-bit images travel as `RGBA16F` textures and
  framebuffers (requires `EXT_color_buffer_float` or the half-float variant), and
  the canvas viewport uses Qt's GLES context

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

## Device validation

The compute path was exercised directly on the development phone's GPU
(Qualcomm Adreno 830, OpenGL ES 3.2) through a raw EGL probe, without PySide6:

- all eight ES shaders (vertex + seven fragment) compiled and linked
- RGBA8 framebuffer round-trip OK
- RGBA16F framebuffer round-trip OK with both `GL_FLOAT` and `GL_HALF_FLOAT`
  readback
- `EXT_color_buffer_float` and `EXT_color_buffer_half_float` are both present

This validates the driver, the shader conversion and the texture formats. The
Qt wrappers (`QOffscreenSurface`, `QOpenGLTexture`, `QOpenGLFramebufferObject`)
still need one device run once APK packaging resumes.

## Known limitations

- Qt Widgets runs on Android but is not designed for touch; the UI still needs a
  compact/touch pass.
- 16-bit GPU rendering on Android needs `EXT_color_buffer_float` or
  `EXT_color_buffer_half_float`. Without it, 16-bit images take the CPU path
  while 8-bit images still use the GPU. `RGBA16F` also has a 10-bit mantissa, so
  16-bit GPU output is not bit-exact with the CPU path.
- `opencv-contrib` (face detection), `onnxruntime` (matting) and `rawpy` (camera
  RAW) have no python-for-android recipes, so those features are expected to be
  unavailable in the APK.
- Android scoped storage may block `QFile` paths returned by file dialogs; a SAF
  bridge is planned before saving is considered stable.
