# Android 移植交接说明

最后更新：2026-12-10（跨设备交接）

本文件给「换一台设备继续干活」用。进度和待办以
[`TODO.md`](TODO.md) 为准；这里只记那些不看代码很难重建的上下文。

## 目标与环境

- 仓库是桌面版 `Rylin512/image-edit` 的 Android 移植副本（不是 fork），
  P0 目标是用 Qt 官方的 `pyside6-android-deploy` 产出 debug APK。
- 构建只在 CI 上做（`.github/workflows/android.yml`，手动触发），
  因为该工具只支持 Linux/macOS；Termux/Android 本机没有 PySide6，
  桌面测试也只能靠 CI 的 `main CI` workflow。
- 构建链：PySide6/Shiboken 6.12.1 Android aarch64 wheel + NDK r28c
  (`28.2.13676358`) + JDK 21 + CPython 3.14。
- 当前 CI 包：run `48468611123`，artifact `image-edit-android-debug`
  （约 178 MiB）。每次构建都会新生成 debug keystore，**换包必须先卸载**。

## 常用命令

```bash
# 触发构建并下载
gh workflow run "Android APK"
gh run watch
gh run download <run-id> -n image-edit-android-debug

# 无线调试（无线调试主页的端口和配对弹窗的端口不同）
adb pair <ip>:<pair-port> <6 位配对码>
adb connect <ip>:<connect-port>
adb devices

# 安装（签名每次不同）
adb uninstall org.imageedit.imageedit
adb install <apk>

# 启动与日志
adb shell am start -n org.imageedit.imageedit/org.kivy.android.PythonActivity
adb shell pidof org.imageedit.imageedit
adb logcat -d | grep "python  :"        # Python 日志 tag
adb exec-out screencap -p > screen.png
adb shell run-as org.imageedit.imageedit \
  cat /data/data/org.imageedit.imageedit/files/logs/app.log
```

Termux 自己的 `logcat` 只能看到 Termux 的日志（Android 按 UID 过滤），
必须通过 `adb shell` 执行。`am start`/`pm` 用 Termux 的包装脚本可以，
但读不到别的应用日志。

## 运行时已经踩过的坑（都已在代码里修）

1. **启动即闪退**：APK 里的 `libc++_shared.so` 来自 Qt wheel（NDK r27-beta1），
   缺 `std::__ndk1::__hash_memory`，`libshiboken6.abi3.so` 加载失败。
   `android/postprocess_apk.py` 在打包后替换成 NDK r30（clang 21）的 libc++；
   注意 r28c（clang 19）的 libc++ 同样没有这个符号，不能用。
2. **`import jnius` 失败**：p4a 的 genericndkbuild 补丁让 `jnius.so` 依赖
   `WebView_AndroidGetJNIEnv`，qt bootstrap 的 `libmain` 不导出。
   `android/jnienv_shim.c` 通过 `QtAndroidPrivate::javaVM()` 提供该符号；
   postprocess 用 `patchelf --add-needed` 让 `jnius.so` 依赖 shim。
   注意：只靠 `ctypes.CDLL(..., RTLD_GLOBAL)` 预加载**不能**解析，
   必须写进 ELF 的 DT_NEEDED。
3. **JPEG 打不开**：Android Qt wheel 不带动态 imageformat 插件，
   `QImageReader.supportedImageFormats()` 只有 bmp/pbm/pgm/png/ppm/xbm/xpm。
   `app/core/formats.py` 在 Qt 失败且 Pillow 可用时回退 Pillow
   （`decoder="pillow"`）；相册缩略图改为 PNG 缓存。
4. **手机没有菜单入口**：Android 把 `QMenuBar` 变成原生 options menu，
   没有 MENU 键的手机打不开。紧凑工具栏新增「更多」（`overflow_menu_button`），
   用 `_clone_menu` 复用同一套 QAction。
5. **APK 内 `private.tar` 是 gzip 流的 tar**，p4a 用 jtar 读取；重建时必须用
   USTAR 格式（见 `android/postprocess_apk.py` 与本地验证），GNU tar 会让文件名错乱。
6. **`private.version` 缓存**：p4a 按资源里的版本决定是否解包 `private.tar`，
   本地替换 `assets/private.tar` 做实验时必须先卸载应用（或清数据），
   否则运行的还是旧的解包结果。
7. **Android 返回键**：Android 13+ 的预测性返回走 `OnBackInvokedDispatcher`，
   不会给 Qt 发送 `Qt.Key_Back`；只写 `keyPressEvent`/事件过滤器时，返回键会被
   系统接管（真机表现为「再按一次退出」）。`app/platform/android/back_callback.py`
   注册 `OnBackInvokedCallback`，`android/extra_manifest_application.xml` 打开
   `enableOnBackInvokedCallback`。**部分 ROM（vivo Android 17）即使 manifest 打开
   标志也不派发该回调**，系统仍打印 `OnBackInvokedCallback is not enabled`。
   更关键的是 **p4a 的 `PythonActivity.onKeyDown` 会拦截所有按键**并弹
   「Click again to close the app」，所以 Back/MENU 根本到不了 Qt。
   `patch_p4a.py` 现在把 `onKeyDown` 改为只对 Back 调用
   `notifyBackPressed()`，其余按键交回 Qt；并给 `PythonActivity` 注入
   `BackPressedListener`/`onBackPressed` 覆盖，由 `back_listener.py` 注册。
   两条路径共用 `navigation.py` 的顺序：「弹出菜单 → 对话框 →
   裁剪/文字/识别会话 → 主窗口关闭」。MENU 硬件键打开「更多」菜单。
   改这里后跑 `tests/test_android_navigation.py` 和 `tests/test_patch_p4a.py`。
8. **人脸检测**：APK 不带 OpenCV/onnxruntime，内置启发式检测器在真实人像上
   基本不可用。Android 端改用 `android.media.FaceDetector`：pyjnius 无法把
   Java `Face[]` 回传给 Python，所以 `android/java/.../FaceBridge.java` 在 Java
   侧持有数组并返回 `float[]`。`android/patch_deploy.py` 会往生成的
   buildozer.spec 注入 `android.add_src`。改这里后先用 SDK 的 `android.jar`
   跑一遍 `javac` 检查桥接类，否则只剩内置检测器兜底。
9. **SAF 另存为卡死**：p4a 的 Qt `PythonActivity` 覆盖 `onActivityResult` 时
   **没有调用 `super`**，Qt 的文件对话框永远收不到系统选择器的结果，界面卡在
   模态循环（真机表现：保存后文件 0 字节，主界面点击无响应）。workflow 固定
   p4a `v2026.05.09`，用 `android/patch_p4a.py` 注入 `super.onActivityResult`，
   再通过 `P4A_SOURCE_DIR` 让 `patch_deploy.py` 写入 `p4a.source_dir`。
   升级 p4a 后先检查这个补丁是否仍匹配。
10. **分享/打开方式**：`android/intent_filters.xml` 给主 Activity 加了
    `ACTION_VIEW` / `ACTION_SEND` 的 `image/*` 过滤器，由
    `patch_deploy.py` 写入 `android.manifest.intent_filters`。
    `app/platform/android/intents.py` 读启动 Intent 和 p4a 的
    `NewIntentListener`，把 content URI 交给 `MainWindow.open_shared_image`
    复制到缓存再打开。真机测试时从系统相册点「分享 → Image Edit」或
    「打开方式」即可验证。
11. **HEIF/AVIF**：Qt wheel 和 Pillow 都不带解码器。`app/platform/android/
    image_decoder.py` 用系统 `ImageDecoder` 解码 HEIF（API 28+）/AVIF
    （API 31+），再压缩成临时 PNG 交给 Qt。结果是 8 位；保存 HEIF/AVIF 仍不支持。
    新增格式时记得按 `sys.platform == "android"` 注册，避免影响桌面端。
12. **系统照片选择器**：相册入口优先用 Android 13+ Photo Picker
    （`MediaStore.ACTION_PICK_IMAGES`），旧版回退 `ACTION_OPEN_DOCUMENT`，
    不需要媒体权限；自带网格只在 pyjnius 不可用时兜底。结果通过 p4a
    `ActivityResultListener` 和嵌套 QEventLoop 返回。
    **应用内 Java 接口的 pyjnius 代理必须设置 `__javacontext__ = "app"`**，
    否则报 `interface ... is not visible from class loader`
    （`back_listener.py`、`intents.py`、`photo_picker.py` 都有这个坑）。
    另外，**JNI 回调里用 `QTimer.singleShot` 派发不可靠**，直接在 UI 线程调用
    Python handler；`storage.activity()` 返回的是 `android.app.Activity` 代理，
    访问 `PythonActivity` 的实例方法（`registerNewIntentListener`、
    `registerActivityResultListener`）要用 `PythonActivity.mActivity`。
13. **系统分享面板**：Android 菜单「分享图片…」把当前图编码到缓存，经
    `storage.save_to_album` 插入 `Pictures/ImageEdit` 得到 MediaStore URI，
    再用 `ACTION_SEND` + `FLAG_GRANT_READ_URI_PERMISSION` 打开系统分享选择器
    （`app/platform/android/share.py`）。分享会留下一个相册副本。
14. **CI runner**：2026-12-10 起 `ubuntu-latest` 切到 26.04，`libegl1` /
    `libltdl-dev` 在该镜像上不可用，Android 构建在 apt 步骤就失败。
    `android.yml` 和 `ci.yml` 的 Ubuntu job 已固定到 `ubuntu-24.04`；
    升级 runner 前先确认这些包名。

## 已验证 / 待验证

- 已验证（真机 vivo V2408A / Android 17，本地补丁包）：
  启动、相册 1000 张网格、缩略图、打开 4096×3072 JPEG（Pillow，16 位画布）、
  自动增强、GLES 上下文（`backend=gles deep=True`）。
- 已验证（真机，2026-12-10 下午的本地构建）：
  启动、相册缩略图、打开大图（Pillow）、双击放大/回适应窗口、
  「更多」扁平菜单的叶子动作、保存到相册（MediaStore）。
- 已验证（2026-12-10 夜间，build `028a1a4`）：相册选择器上下滚动、人脸检测框、
  人脸面板按钮映射、自动抠图预览对齐、SAF 另存为 JPEG/WebP（文件非 0、格式正确）、
  WebP 默认质量 92。
- 已验证（build `537dec4`）：HEIC 与 AVIF 通过 Android `ImageDecoder` 打开
  （`via android`）。libheif 的 `example.heic` 在 vivo 平台解码器上报
  `invalid input`，换成本地生成的标准 8-bit HEVC HEIC 即可正常打开。
  同一包上 MENU 硬件键能打开「更多」菜单；`ACTION_VIEW` 冷启动能把
  content URI 图片直接送进编辑器（`image-edit-share-*`）。返回键在
  onKeyDown 补丁下不再弹 p4a toast，监听器注册问题已在 `4aa00d9` 修复。
- 2026-12-11 凌晨收工：adb 已断开；手机当前装的是 `4aa00d9`。最终包
  run `48585882087`（commit `19ca0ac`）还在构建，包含 JNI 回调直接调用 +
  `PythonActivity.mActivity`、系统照片选择器、分享出去。下次先下载该
  artifact、`adb uninstall` 后安装，再回归。
- 待验证（最终包 `19ca0ac`）：返回键的会话取消/主界面关闭、系统照片选择器、
  运行中收到新分享 Intent、「分享图片…」系统分享面板、MENU 键，以及上一轮
  遗留的双指缩放（adb 难以注入多点触控）、裁剪应用、文字/识别面板。
- 注意：run `48468611123` 的 artifact 用的是 r28c libc++，启动会闪退，已过时。
- 已知未完成：onnxruntime（没有它，`.onnx` 模型打包也没用）、RAW、Pillow 专属格式；
  `tests/` 等开发文件仍被打进 APK；每次构建 keystore 不同。

## 建议的下一步顺序

1. 下载 run `48585882087` 的 artifact，安装后回归返回键/照片选择器/分享面板。
2. 回归双指缩放、裁剪应用、文字/识别面板；补 `TODO.md`。
3. 清理手机上的测试图片和 MediaStore 行（清单见 `TODO.md`）。
4. 给 buildozer 默认 spec 加 `source.exclude_dirs = tests,scripts,.github`，
   减小 APK（保留 `android/`，Java 桥接类和 manifest 片段从这里取）。
5. 评估 onnxruntime recipe（u2netp 抠图）；再决定是否打包模型。
6. 最后再碰 RAW / JPEG XL / JPEG 2000 / HEIF 编码。
