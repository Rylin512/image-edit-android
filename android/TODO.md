# Android 格式与相册能力 TODO

最后更新：2026-12-11 凌晨

用法：

- 每完成一项，从「待办」删掉，并在「已完成」下记录：做了什么、日期/提交、已知缺陷、还需要什么验证。
- 下次开对话先读本文件和 memory 里的 `image-edit-android-apk`，再继续。
- `Android APK` workflow 目前手动触发；构建已能成功产出 debug APK。

## 当前进行中（下次先看这里）

- **2026-12-11 凌晨收工状态：**
  - 最终 APK 构建 run `48585882087`（commit `19ca0ac`）仍在进行；包含
    JNI 回调直接调用 + `PythonActivity.mActivity`、系统照片选择器、
    「分享图片…」、Ubuntu 24.04 runner pin。完成后下载：
    `gh run download 48585882087 -R Rylin512/image-edit-android -n image-edit-android-debug`
  - 手机上当前安装的是 `4aa00d9`（**不是最终包**）；下次先
    `adb uninstall org.imageedit.imageedit` 再安装最终包。
  - 用户已在 2026-12-11 凌晨断开 adb；下次连接后继续。
  - **待清理的手机测试文件**：`/sdcard/Download/test-heic.heic`、
    `test-heic2.heic`、`test-avif.avif`、`face-test.jpg`、`face-test.webp`，
    以及 `Pictures/ImageEdit/face-test.jpg`（含 MediaStore 行）。
  - **下次真机回归顺序**：安装最终包 → 返回键（会话取消/主界面关闭）→
    系统照片选择器 → 运行中新分享 Intent →「分享图片…」→ MENU 键 →
    双指缩放 → 裁剪应用 → 文字/识别面板。
- **2026-12-10 夜间修复（代码与本地测试完成，等待新 CI 包真机回归）：**
  - **相册选择器无法上下滑动**：`GalleryDialog` 的列表 viewport 没有触摸滚动器。
    已用 `QScroller.grabGesture(..., TouchGesture)` 接管手指拖动。
  - **人脸识别不可用**：APK 没有 OpenCV/onnxruntime，内置启发式检测器在真实人像上
    实测 8 张 0 命中（还有 3 张误检），不能作为可用入口。新增
    `app/platform/android/face_detection.py` 和 `android/java/.../FaceBridge.java`，
    通过 Android 自带的 `android.media.FaceDetector` 检测；pyjnius 无法把 Java
    `Face[]` 带回 Python，所以 Java 桥接类在 Java 侧持有数组并返回 `float[]`。
    `patch_deploy.py` 会给生成的 buildozer.spec 注入 `android.add_src`。
  - **自动抠图预览与图片错位**：`_mask_preview` 原来把整个预览压成
    720×720 方形并画在左上角，现按文档宽高比缩放，并把蒙版放回选区内。
  - **人脸面板「自动识别」错误进入抠图**：修正 `_on_recognition_panel_mode`
    的模式映射，faces 面板的「自动识别/手动框选」都留在人脸流程。
  - **WebP 另存为质量变成 1**：Pillow 回退把 Qt 的 `quality=-1` 当成真实值并夹到
    下限；`fallback_encode` 现在只在 `quality >= 0` 时覆盖参数。
  - **Android 返回键/菜单键**：新增 `app/platform/android/navigation.py` 应用级
    过滤器。返回键依次关闭弹出菜单、对话框、裁剪/文字/识别会话，最后在主界面
    走正常关闭流程（保留未保存提示）；MENU 硬件键打开「更多」菜单。
    Android 13+ 的预测性返回不经过 `Qt.Key_Back`，所以另加
    `app/platform/android/back_callback.py` 注册 `OnBackInvokedCallback`，并在
    manifest 注入 `android:enableOnBackInvokedCallback="true"`。部分 ROM
    （如 vivo Android 17）仍不派发该回调，因此 `patch_p4a.py` 还给
    `PythonActivity` 加了 `onBackPressed` 监听钩子，由
    `app/platform/android/back_listener.py` 注册。
    **更关键的是 p4a 的 `onKeyDown` 原本会拦截所有按键并弹「Click again to
    close the app」**；补丁现在只在 Back 时先通知监听器，其余按键交回 Qt，
    MENU 键也才能到达应用。
  - **从其他应用分享/打开图片**：manifest 注入 `ACTION_VIEW` / `ACTION_SEND`
    的 `image/*` 过滤器；`app/platform/android/intents.py` 读取启动/新到
    Intent 的 content URI，`MainWindow.open_shared_image` 复制到缓存后走正常
    打开流程（含未保存提示）。
  - **HEIF/HEIC/AVIF 打开**：Qt wheel 和 Pillow 都没有这些插件，新增
    `app/platform/android/image_decoder.py`，用 Android 系统的
    `ImageDecoder` 解码（HEIF API 28+、AVIF API 31+），再经临时 PNG 载入。
    结果为 8 位；保存 HEIF/AVIF 仍不支持。
  - **系统照片选择器**：相册入口优先使用 Android 13+ Photo Picker
    （`MediaStore.ACTION_PICK_IMAGES`），旧版回退 `ACTION_OPEN_DOCUMENT`，
    不再强制申请 `READ_MEDIA_IMAGES`；自带网格保留为 pyjnius 不可用时的兜底。
    结果通过 p4a `ActivityResultListener` 返回。
  - **系统分享面板**：Android 端「分享图片…」把当前图编码后经 MediaStore
    发布，再 `ACTION_SEND` 打开系统分享选择器（`app/platform/android/share.py`）。
  - **CI runner**：`ubuntu-latest` 已切到 26.04，`libegl1`/`libltdl-dev` 包名
    不可用导致构建在 apt 步骤失败；Android 和普通 CI 的 Ubuntu job 已固定到
    `ubuntu-24.04`。
  - **代理类加载器与回调线程**：p4a 的 `BackPressedListener` /
    `NewIntentListener` / `ActivityResultListener` 是应用内接口，pyjnius 代理
    必须设置 `__javacontext__ = "app"`，否则启动时报
    `interface ... is not visible from class loader`。JNI 回调里
    `QTimer.singleShot` 派发不可靠，直接在 Android UI 线程调用 handler；
    `storage.activity()` 返回 `android.app.Activity` 代理，实例方法
    （`registerNewIntentListener` / `registerActivityResultListener`）要改用
    `PythonActivity.mActivity`。
  - **另存为/文件管理器 SAF 卡死**：p4a 的 Qt `PythonActivity.onActivityResult`
    没有调用 `super`，Qt 的文件对话框永远收不到 SAF 结果，应用卡在模态循环。
    workflow 现在固定 p4a `v2026.05.09`，用 `android/patch_p4a.py` 注入
    `super.onActivityResult`，`patch_deploy.py` 通过 `P4A_SOURCE_DIR` 写入
    `p4a.source_dir`。
  - 本地验证：`330 passed / 11 skipped`，black/ruff 通过；Java 桥接类已用
    SDK 35 的 `android.jar` 通过 `javac` 编译检查。
  - **已真机验证（build `028a1a4`，vivo V2408A / Android 17）：**
    - 相册选择器手指拖动上下滚动 ✅
    - 人脸检测：真实人像框选准确（`人脸 1`）✅
    - 人脸面板「自动识别」留在人脸流程 ✅
    - 自动抠图预览与人物位置对齐 ✅
    - SAF 另存为：JPEG 2,015,571 B、WebP 2,024,242 B，格式/尺寸正确，
      应用不再卡在模态循环 ✅
    - WebP 默认质量正确：本地同图 quality 92 为 2,024,096 B，quality 1 仅
      约 170 KB；设备产物与 92 一致 ✅
  - **返回键/按键（`537dec4`）**：`OnBackInvokedCallback` 已成功注册，但
    vivo Android 17 仍不派发；根因是 p4a 的 `onKeyDown` 拦截所有按键并弹
    「Click again to close the app」。补丁现在只处理 Back 并通知 Python 监听器，
    MENU 键也交回 Qt。
  - **最终 CI 包已构建成功**：run `48570893048`（commit `537dec4`），artifact
    `ImageEdit-0.1-arm64-v8a-debug.apk`（306,889,992 字节）。
    已静态校验：manifest 含 `enableOnBackInvokedCallback` 和
    `ACTION_VIEW`/`ACTION_SEND` `image/*`；`classes7.dex` 含
    `BackPressedListener`/`notifyBackPressed` 且旧的 toast 字符串已消失；
    `classes4.dex` 含 `FaceBridge`；`private.tar` 含
    intents/image_decoder/back_listener/navigation；libc++ 含 `__hash_memory`；
    debug 签名正常。
  - **已真机验证（build `537dec4`）**：
    - HEIC 与 AVIF 均可通过 Android `ImageDecoder` 打开（日志 `via android`，
      分别为 1172×1600 / 800×533）。libheif 的 `example.heic` 在该 ROM 的
      平台解码器上报 `invalid input`（样本 profile 不受支持）；用本地
      pillow-heif 生成的 8-bit HEVC Main 样本正常。
    - MENU 硬件键（`input keyevent 82`）能打开「更多」菜单。
    - 用 `am start -a android.intent.action.VIEW -d content://... -t image/jpeg
      --grant-read-uri-permission` 冷启动可把图片直接送入编辑器
      （日志 `image-edit-share-*`）。
    - 返回键在只打了 p4a onKeyDown 补丁、监听器尚未注册时会直接退出
      （不再弹 p4a 的 toast），说明按键拦截已解除。
  - **尚未真机验证（最终包 run `48585882087`，commit `19ca0ac`）**：返回键的
    会话取消/主界面关闭（直接回调 + `PythonActivity.mActivity`）、系统照片
    选择器、运行中收到新分享 Intent、系统分享面板、双指缩放、裁剪应用、
    文字/识别面板。
- **2026-12-10 傍晚的真机回归结果（本地构建包，全部修复已进 main）：**
  - 已通过：启动、相册缩略图、打开 4096×3072 JPEG（Pillow）、16 位画布、
    自动增强、双击放大/再双击回适应窗口、「更多」菜单与叶子动作（关于对话框）、
    **保存到相册**（文件写入 `Pictures/ImageEdit/`，MediaStore 可查）。
  - 未验证：双指缩放（adb 难以注入多点触控）、另存为/SAF、裁剪应用、文字/识别面板。
  - 旧 CI artifact（run `48468611123`）里的 libc++ 是 r28c，**缺 `__hash_memory`，
    启动会闪退**，已被本次修复取代；需要重新触发 `Android APK` 产出新包。
  - **安装前必须先卸载旧版**：CI 每次构建都用新生成的 debug keystore。
- **用户已转到另一台电脑 + USB 调试继续工作**：新机器上安装 platform-tools，
  `adb devices` 确认授权后即可安装/抓日志；应用日志仍可用
  `adb shell run-as org.imageedit.imageedit cat files/logs/app.log`。
- 2026-12-10 已在真机（vivo V2408A / Android 17）上定位并修复了以下运行时问题：
  1. **启动崩溃**：APK 里的 `libc++_shared.so` 是 Qt wheel 自带的 NDK r27-beta1 版本，
     缺 `std::__ndk1::__hash_memory`，导致 `libshiboken6.abi3.so` 加载失败、进程闪退。
     → 改用 NDK r30（clang 21）的 `libc++_shared.so`；r28c（clang 19）同样缺这个符号，
     不能直接用。
  2. **pyjnius 导入失败**：p4a 的 genericndkbuild 补丁让 `jnius.so` 依赖
     `WebView_AndroidGetJNIEnv`，但 qt bootstrap 的 `libmain` 不导出它。
     → 新增 `android/jnienv_shim.c`（通过 Qt 的 `QtAndroidPrivate::javaVM()` 取 JNIEnv），
       并用 `patchelf --add-needed` 让 `jnius.so` 依赖这个 shim。
  3. **JPEG 打不开**：Android Qt wheel 里没有动态 imageformat 插件（只有内置
     bmp/pbm/pgm/png/ppm/xbm/xpm），`QImageReader` 读不了 JPEG。
     → `formats.load_image` 在 Qt 失败后回退 Pillow；相册缩略图改为 PNG 缓存，
       Qt 内置 PNG 可直接显示。
  4. **手机端没有菜单入口**：Android 把 `QMenuBar` 变成原生 options menu，
     没有 MENU 键的手机无法打开。→ 紧凑工具栏新增「更多」按钮，弹出同一套菜单树。
- **真机已验证过（本地补丁包）**：启动、相册缩略图、相册打开 4096×3072 JPEG、
  16 位画布显示、自动增强（GLES 上下文 `backend=gles deep=True`）。
- **尚未验证**：最终 CI 包、保存到相册、另存为（SAF）、双指缩放/双击回退、
  硬件加速开关、裁剪/文字/识别面板。
- **注意**：用户设备的无线调试在 2026-12-10 中午断开，重新连接后需要
  `adb connect <ip>:<port>`（配对密钥已保存在设备上，通常不用重新配对）。

## 待办

- [ ] **CI 构建与真机回归**
  - 推送后手动触发 `Android APK`，确认新增的 `Patch and sign the APK` 步骤成功
    （patchelf、shim 编译、libc++ 替换、重签名）。
  - 装包回归：启动、相册缩略图、打开大图、自动增强/裁剪、保存到相册、另存为。
- [ ] **保存/另存为（SAF）真机验证**
  - 已定位并修复根因：p4a 的 `PythonActivity.onActivityResult` 吞掉了 Qt 需要的
    activity result，SAF 返回后 Qt 对话框不关闭、主界面失去响应。
  - 待验证：另存为 JPEG / WebP 到 Downloads，文件非 0 字节且能正常打开；
    文件管理器打开也应恢复正常。
- [ ] **双指缩放真机验证**（代码已实现 QPinchGesture；adb 只能测双击）。
- [ ] **onnxruntime 与模型**
  - 当前 APK 没有 onnxruntime，所以即便把 `app/resources/models/*.onnx` 打包进来，
    人脸/抠图也不可用。需要先加 onnxruntime 的 p4a recipe，再在
    `patch_deploy.py` 里给 buildozer 默认 spec 的 `source.include_exts` 加 `onnx,ico`。
- [ ] **RAW 解码（LibRaw / rawpy）**
  - 现状：p4a 没有 libraw / rawpy / lcms2 recipe；rawpy 的 sdist 需要 C++ 编译 LibRaw。
  - 计划：在 `android/recipes` 下新增 libraw（链接 libjpeg/zlib）、rawpy recipe，并通过
    `android/patch_deploy.py` 注入生成的 recipe_dir；先跑 CI 构建，再真机验证
    CR2 / ARW / NEF / DNG。
  - 风险：NDK C++ ABI、LibRaw 依赖、rawpy Cython 与 Python 3.14、APK 体积增长。
- [ ] **Pillow 专属格式**
  - AVIF / JPEG 2000 需要 libavif / openjpeg 进入 Pillow 构建；
    HEIF / JPEG XL 需要 pillow-heif / pillow-jxl-plugin 及其原生依赖，目前都没有 p4a recipe。
  - PSD / JPEG 2000 的读取取决于 Pillow 插件是否被编译进来。
- [ ] **体积与打包清理**
  - APK 约 177 MiB；`private.tar` 目前还带上 `tests/`、`android/`、`scripts/` 等
    开发文件，可在 buildozer 默认 spec 里用 `source.exclude_dirs` 排除。

## 已完成

### 2026-12-10 — 相册滚动 / 人脸检测 / 抠图预览 / WebP 回退

- 相册选择器：列表 viewport 注册 QScroller 触摸手势，手指拖动可上下滚动。
- 人脸检测：Android 端新增 `android.media.FaceDetector` 后端（Java 桥接类），
  避免打包 OpenCV / onnxruntime；检测失败时仍回退内置检测器。
  `detect_faces` 不再在启发式检测器返回空后重复扫描，也把训练/原生检测器的
  空结果视为最终结果，避免误检和二次等待。
- 自动抠图预览：按文档宽高比生成预览，蒙版按选区矩形定位，不再缩到左上角。
- WebP：Pillow 回退不再把 Qt 的 `-1`（编码器默认）夹到质量 1。
- Android 导航：应用级过滤器处理 `Key_Back` / `Key_Menu`。返回键先关弹出菜单和
  对话框，再取消裁剪/文字/识别会话；在主界面触发正常关闭（含未保存提示）。
  MENU 键打开紧凑工具栏的「更多」菜单。Android 13+ 另注册
  `OnBackInvokedCallback`（预测性返回不发送 `Qt.Key_Back`），manifest 打开
  `enableOnBackInvokedCallback`；对不派发该回调的 ROM，p4a 补丁新增
  `BackPressedListener`/`onBackPressed` 钩子。新增
  `tests/test_android_navigation.py`。
- SAF 另存为卡死：p4a 的 Qt `PythonActivity` 覆盖 `onActivityResult` 时没有调用
  `super`。workflow 固定 p4a `v2026.05.09` 并用 `android/patch_p4a.py` 补上
  `super.onActivityResult`；`patch_deploy.py` 写入 `p4a.source_dir`。
  新增 `tests/test_patch_p4a.py`。
- 按键与分享：p4a 的 `onKeyDown` 会吞掉所有按键（包括 MENU），已改为只处理
  Back 并先通知 Python 监听器。manifest 增加 `ACTION_VIEW`/`ACTION_SEND`
  `image/*` 过滤器，新增 `app/platform/android/intents.py` 和
  `MainWindow.open_shared_image`，可从相册/其他应用直接分享进编辑器。
  新增 `tests/test_android_intents.py`。
- HEIF/HEIC/AVIF：注册 Android `ImageDecoder` 解码器
  （`app/platform/android/image_decoder.py`），Qt/Pillow 都读不了时由系统解码；
  8 位输出，保存仍不支持。新增 `tests/test_android_image_decoder.py`。
- 原生照片选择器：相册入口优先走 `MediaStore.ACTION_PICK_IMAGES`（API 33+）
  或 `ACTION_OPEN_DOCUMENT`（旧版），免权限；结果经 p4a
  `ActivityResultListener` 返回。自带网格保留兜底。应用内接口的 pyjnius 代理
  使用 `__javacontext__="app"`，修复类加载器不可见的问题。新增
  `tests/test_android_photo_picker.py`。
- 系统分享面板：Android 菜单新增「分享图片…」，编码到缓存后经 MediaStore
  发布，再用 `ACTION_SEND` 拉起系统分享选择器；新增
  `tests/test_android_share.py`。
- 已知缺陷：
  - 以上改动尚未真机验证（用户 adb 已断开）；需要用新 CI 包确认相册滚动、
    人脸框位置、抠图对齐和 WebP 另存为。
  - `android.media.FaceDetector` 已弃用但 Android 17 仍提供；若某厂商移除该类，
    `available()` 会返回 False 并自动回退内置检测器。
  - 内置检测器在真实照片上仍不可靠，只作为最后兜底；正式使用应优先原生检测器。

### 2026-12-10 — 保存到相册 / 编码回退 / 扁平菜单（真机回归）

- JPEG 保存失败：`ImageDocument.save` 走 `QImage.save`，Android Qt 没有 JPEG 写插件。
  → `codecs.fallback_encode` 在 Qt 写失败时用 Pillow 重新编码（JPEG/WebP/TIFF）。
- MediaStore 插入失败：Android 17 的 `ContentValues` 没有 `put(String,int)`，
  pyjnius 传 Python int 匹配不到 `put(String,Integer)`。
  → 去掉 `IS_PENDING`，插入后立即可见（写入完成前的短暂不完整文件可接受）。
- 「更多」菜单叶子动作不触发：**Android 上嵌套 QMenu 子菜单收不到合成触摸**；
  → 改成扁平菜单（直接列 QAction），叶子动作恢复正常。
- 已真机验证保存到相册：`Pictures/ImageEdit/IMG_...jpg` + MediaStore 行。

### 2026-12-10 — 启动崩溃 / pyjnius / JPEG 解码 / 手机菜单 / 触摸缩放

- **启动崩溃（libc++）**：替换为 NDK r30（clang 21）的 `libc++_shared.so`（r28c 不够新）。
- **pyjnius**：新增 `android/jnienv_shim.c`，`android/postprocess_apk.py` 负责
  替换 libc++、加入 shim、重建 `libpybundle.so` 并给 `jnius.so` 加 DT_NEEDED；
  workflow 最后用 `zipalign` + `apksigner` 重签。
- **JPEG 解码**：`formats.load_image` 在 Qt 返回空图且 Pillow 可用时回退 Pillow；
  `known_suffixes`/`supported_suffixes` 在 Pillow 可用时补上常见后缀。
- **相册缩略图**：`storage.thumbnail_to_file` 改为输出 PNG，`gallery.py` 使用 `.png`。
- **手机菜单**：紧凑工具栏新增 `overflow_menu_button`，用 `_clone_menu` 复用同一套
  QAction；新增 `menu` 图标。
- **触摸缩放**：`CanvasView` 通过 `grabGesture(PinchGesture)` 实现双指缩放；
  双击在「适应窗口」与放大之间切换（第二次双击回到适应窗口）。
- 已知缺陷：
  - 以上触摸手势与 MENU 按钮尚未真机验证（设备暂时断开）。
  - Pillow 回退把 JPEG 解码成 8 位再升到 16 位工作格式；桌面有 Qt 插件时行为不变。
  - 重签名用的是每次构建新生成的 debug keystore，换包前需要先卸载旧版
    （或后续改成持久化 keystore）。

### 2026-12-10 — APK 真机安装成功（vivo V2408A / Android 17）

- 包名 `org.imageedit.imageedit`，来源 run `48428313073`（commit `219f291`）。
- 可用安装路径：把 APK 复制到 `/sdcard/Download/`，通过系统安装器选择
  “软件包安装程序”安装；`am start -n org.imageedit.imageedit/org.kivy.android.PythonActivity`
  能启动。
- 已知缺陷：
  - 从 Termux 私有目录直接 `termux-open` 会报“解析软件包时出现问题”；
    APK 校验本身正常（见上），推测与 FileProvider/厂商安装器有关，改用共享存储即可。
  - 该包实际会在启动时闪退（本次已修复，原因见上）。
  - 这是 debug 签名、arm64-v8a 包。

### 2026-12-10 — APK debug 构建成功

- run `48428313073`（commit `219f291`）产出 `image-edit-android-debug`（约 177.5 MiB）。
- 构建链：PySide6 6.12.1 Android wheel + NDK r28c + JDK 21 + CPython 3.14；
  buildozer requirements 含 numpy、pyjnius、Pillow、libwebp。
- 期间修复：wheel 文件名、sdkmanager 旧路径、buildozer 预览版 build-tools、libltdl-dev。
- 已知缺陷：
  - debug 签名，仅 arm64-v8a。
  - 运行时功能未验证（pyjnius/MediaStore/SAF/相册、Pillow 编码、GLES Qt 封装）。
  - APK 约 177 MiB；Pillow/libwebp 增加体积。

### 2026-12-10 — 保存到相册（MediaStore insert）

- 文件菜单新增「保存到相册」，写入 `Pictures/ImageEdit`，不覆盖原图。
- 不透明图片保存 JPEG（质量 92）；带透明通道保存 8 位 PNG。
- 成功后标记文档已保存，并把 MediaStore URI 记成当前保存目标，Ctrl+S 可写回。
- 已知缺陷：
  - 仅 Android 10+（`RELATIVE_PATH` / `IS_PENDING`）；旧版本会提示失败。
  - 文件名自动加时间戳，避免重名。
  - 真机验证待做。

### 2026-12-10 — Pillow 编码后端接入

- `android/patch_deploy.py` 在 buildozer requirements 中加入 `Pillow` 和 `libwebp`。
- 现有 `codecs` 注册表会自动优先使用 Pillow 的 PNG/JPEG/WebP/TIFF 编码器；
  桌面没有 Pillow 时行为不变。
- 已知缺陷：
  - APK 构建已验证（Pillow 11.3.0 在 CPython 3.14 下编译通过）；运行时编码尚未真机验证。
  - AVIF / JPEG 2000 / HEIF / JPEG XL 仍不可用（见待办）。
  - APK 体积会增加；`libwebp` 让 Pillow 支持 WebP，Qt 仍是回退。

### 2026-12-10 — 文件读写（相册 + 文件管理器 + SAF 保存）

- 相册权限、MediaStore 缩略图网格、缓存复制、文件管理器回退。
- 保存复用 `ImageDocument.save` / `codecs`，支持桌面端的格式与有损/无损参数；
  staging 后流式写入 content URI。
- 已知缺陷：Pillow/RAW 之外的可选格式仍缺；真机验证待做。
