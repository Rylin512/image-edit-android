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

Touch gestures, hit-target sizing and optional feature degradation are the next
phases. File access is implemented (see below).

## How the APK is built

The build runs on GitHub Actions (`.github/workflows/android.yml`) because
`pyside6-android-deploy` only supports Linux/macOS hosts.

Requirements pinned by the tool:

- PySide6/Shiboken Android `aarch64` wheels from `download.qt.io` (not on PyPI)
- Android NDK `28.2.13676358` (r28c) to build, and `30.0.16248370` (r30)
  only for its `libc++_shared.so`, plus SDK platform 35
- JDK 21

`android/patch_deploy.py` extends the hard-coded buildozer requirements
(`python3,shiboken6,PySide6`) with `numpy`, `pyjnius`, `Pillow` and `libwebp`,
and adds the media read permissions to the generated manifest:

- `READ_MEDIA_IMAGES` (Android 13+)
- `READ_MEDIA_VISUAL_USER_SELECTED` (Android 14 partial access)
- `READ_EXTERNAL_STORAGE` (older releases)

### Packaging fixes

The raw `pyside6-android-deploy` output does not boot this app, so the APK is
post-processed before signing:

- the Qt wheel ships a `libc++_shared.so` built with NDK r27-beta1 while
  `libshiboken6.abi3.so` needs `std::__ndk1::__hash_memory`, so
  `android/postprocess_apk.py` swaps in the NDK r30 (clang 21) library
  (r28c's libc++ lacks the symbol);
- p4a's pyjnius patch expects the generic bootstrap to export
  `WebView_AndroidGetJNIEnv`, which the `qt` bootstrap does not, so
  `android/jnienv_shim.c` provides it through Qt's `QtAndroidPrivate::javaVM()`
  and the rebuilt `jnius.so` gets a `DT_NEEDED` entry on the shim.

The workflow builds the shim with the NDK, runs the postprocessor, then
`zipalign` + `apksigner` with a fresh debug keystore (install over an older
build requires uninstalling first).

Face detection has no OpenCV or ONNX Runtime in the APK, so the Android build
uses the platform's `android.media.FaceDetector`. A small Java bridge in
`android/java` runs it and returns a primitive `float[]`, because pyjnius
cannot hand the filled `Face[]` array back to Python; `patch_deploy.py` adds
that source directory to the generated buildozer spec.

The workflow pins python-for-android `v2026.05.09` and patches its Qt
`PythonActivity` to call `super.onActivityResult`. Without that, p4a swallows
the SAF picker result and the Qt file dialog never closes.

The Android Qt wheel also ships without the dynamic `imageformats` plugins, so
JPEG decoding falls back to Pillow inside `formats.load_image`, and gallery
thumbnails are cached as PNG (Qt's built-in handler).

### Touch UI

The compact layout keeps the frequent toolbar actions and adds a **更多** menu
button, because Android turns `QMenuBar` into an options menu that phones
without a MENU key cannot open. Two-finger pinch zooms the canvas; a double tap
toggles between the fitted view and a 2× zoom.

The hardware Back key dismisses the open popup or dialog first, then cancels
the current crop/text/recognition session, and only closes the window from the
root screen (with the usual unsaved-changes prompt). Android 13+ routes the
back gesture through `OnBackInvokedDispatcher`, so the app registers an
`OnBackInvokedCallback` and enables `android:enableOnBackInvokedCallback`.
Some ROMs do not dispatch that callback anyway, so the p4a patch also exposes
a `BackPressedListener` hook that Python registers; the Qt key filter remains
for hardware keyboards and older releases. A hardware MENU key opens the
**更多** menu.

## File access

`app/platform/file_access.py` is the single entry point; desktop keeps its
native dialogs while Android uses:

- **Open from album** — Android 13+ uses the system Photo Picker
  (`ACTION_PICK_IMAGES`); older releases fall back to `ACTION_OPEN_DOCUMENT`.
  Neither needs a storage permission. The built-in thumbnail grid remains as a
  fallback when pyjnius is unavailable. The selected content URI is copied into
  the app cache before the normal decoder runs.
- **Open from file manager** — the system picker; a returned `content://` URI is
  copied into the cache through `ContentResolver` (with a `QFile` fallback).
- **Save / Save As** — the system create-document picker. The image is encoded
  by the same `ImageDocument.save` path used on desktop (PNG/JPEG/WebP/BMP/TIFF,
  16-bit PNG/TIFF, EXIF), staged in the cache, then streamed into the chosen
  content URI. The first save remembers the URI so later Ctrl+S writes back to
  it; a failed write falls back to the picker.
- **Compress export** — uses the same encoder registry as desktop, including
  lossy/lossless modes and their parameters, then streams the bytes to the
  chosen destination.
- **Save to album** — inserts a fresh file into `Pictures/ImageEdit` through
  MediaStore (JPEG for opaque images, 8-bit PNG when transparency must survive),
  then publishes it by clearing `IS_PENDING`. The original gallery photo is
  never overwritten.
- **Share / open with** — the activity declares `ACTION_VIEW` and `ACTION_SEND`
  filters for `image/*`; a shared content URI is copied into the cache and
  opened through the normal document path, including the unsaved-changes
  prompt. A **分享图片…** menu action works in the other direction: it publishes
  an encoded copy through MediaStore and opens the system share chooser.

JNI lives in `app/platform/android/` and is imported lazily; without pyjnius the
UI falls back to the system pickers.

Format-addition work is tracked in [`TODO.md`](TODO.md).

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
- Face detection uses the platform `FaceDetector`. `onnxruntime` (u2netp
  matting) and `rawpy` (camera RAW) have no python-for-android recipes, so
  those features are expected to be unavailable in the APK. Qt's native
  formats (PNG/JPEG/BMP/WebP/GIF/TIFF/ICO/SVG/TGA/WBMP), the 16-bit PNG/TIFF
  writers and Pillow's core encoders all work.
- HEIF/HEIC/AVIF **decoding** goes through Android's platform `ImageDecoder`
  (HEIF API 28+, AVIF API 31+) and produces 8-bit pixels. Encoding those
  formats, plus JPEG 2000 and JPEG XL, still needs native recipes and is
  tracked in `TODO.md`.
- When the SAF picker returns a name without a suffix, the bytes are still
  encoded in the format chosen in the dialog, but the provider keeps the name
  the user typed. Saving with an explicit `.png`/`.jpg`/`.webp`/`.tif` suffix is
  recommended.
- The album grid reads at most 1000 newest MediaStore items; the file manager
  remains available for older photos.
