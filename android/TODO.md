# Android 格式与相册能力 TODO

最后更新：2026-12-10 08:00 CST

用法：

- 每完成一项，从「待办」删掉，并在「已完成」下记录：做了什么、日期/提交、已知缺陷、还需要什么验证。
- 下次开对话先读本文件和 memory 里的 `image-edit-android-apk`，再继续。
- `Android APK` workflow 目前手动触发；构建已能成功产出 debug APK。

## 当前进行中（下次先看这里）

- **APK 已安装到真机**：vivo V2408A / Android 17 (API 37)，包名
  `org.imageedit.imageedit`，run `48428313073`（commit `219f291`）。
  - https://github.com/Rylin512/image-edit-android/actions/runs/48428313073
  - artifact：`image-edit-android-debug`，约 **177.5 MiB**
  - 安装方式：`cp` 到 `/sdcard/Download/ImageEdit-debug.apk`，再用系统安装器
    （chooser / `am start` file URI）安装。
  - **已知坑**：直接从 Termux 私有目录用 `termux-open` 打开会报
    “解析软件包时出现问题”；APK 本身已校验（zip 完整、v2 摘要匹配、RSA 签名有效、
    16KB ELF 对齐），共享存储副本可以正常安装。
- **构建期间修复的问题**（详见下方 Done 记录）：
  1. wheel 文件名被改导致 ABI 解析失败
  2. sdkmanager 旧路径
  3. buildozer 误装预览版 build-tools
  4. libffi 缺少 libltdl-dev
- **运行时验证进行中**：已用 `am start` 启动，等待确认是否正常进入界面；
  重点测 pyjnius、相册权限、SAF 读写、保存到相册、Pillow 编码、GLES Qt 封装。
- 桌面 CI 与 APK 构建独立；最新 commit 的桌面测试以 Actions 最新 CI run 为准。

## 待办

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
- [ ] **真机验证：Pillow + 保存到相册 + SAF 读写**
  - 构建 APK 后检查：pyjnius 导入、权限弹窗、相册缩略图、content URI 打开/保存、
    MediaStore 插入、Ctrl+S 写回。
  - 关注 logcat 中的 `ImageEdit` 日志和 AndroidRuntime 异常。

## 已完成

### 2026-12-10 — APK 真机安装成功（vivo V2408A / Android 17）

- 包名 `org.imageedit.imageedit`，来源 run `48428313073`。
- 可用安装路径：把 APK 复制到 `/sdcard/Download/`，通过系统安装器选择
  “软件包安装程序”安装；`am start -n org.imageedit.imageedit/org.kivy.android.PythonActivity`
  能启动。
- 已知缺陷：
  - 从 Termux 私有目录直接 `termux-open` 会报“解析软件包时出现问题”；
    APK 校验本身正常（见上），推测与 FileProvider/厂商安装器有关，改用共享存储即可。
  - 运行时功能尚未验证。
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
