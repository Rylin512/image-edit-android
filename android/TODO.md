# Android 格式与相册能力 TODO

最后更新：2026-12-10 02:45 CST

用法：

- 每完成一项，从「待办」删掉，并在「已完成」下记录：做了什么、日期/提交、已知缺陷、还需要什么验证。
- 下次开对话先读本文件和 memory 里的 `image-edit-android-apk`，再继续。
- 真机验证统一在 APK 构建恢复后进行（`Android APK` workflow 目前手动触发）。

## 当前进行中（下次先看这里）

- **APK 构建历史**
  - run `48377634711`（commit `86fd7b7`）失败：工作流把下载的 wheel 改名成
    `pyside6-android.whl`，`pyside6-android-deploy` 需要从 wheel 文件名里解析
    `aarch64`，因此报错 “PySide wheel corrupted. Wheel name should end with platform name”。
  - 修复：保留原始 wheel 文件名（commit `705749f`）。
  - run `48378982015`（commit `705749f`）失败：buildozer 1.6 只认
    `<sdk>/tools/bin/sdkmanager`，runner 的 sdkmanager 在 `cmdline-tools/latest/bin`，
    于是报 “sdkmanager is not installed”。
  - 修复：工作流新增兼容软链 `tools/bin`、`tools/lib` → `cmdline-tools/latest/...`（commit `d79a9e9`）。
  - run `48380876847`（commit `d79a9e9`）失败：buildozer 1.6 把预览包
    `build-tools;38.0.0rc1` 当成最新稳定版去安装，`sdkmanager` 报
    “Failed to find package”（预览包需要 `--channel=3`）。
  - 修复：`android/patch_deploy.py` 给已安装的 buildozer 打补丁，过滤
    rc/alpha/beta 版本的 build-tools；工作流预装 `buildozer==1.6.0` 以便补丁生效（commit `cfb2c23`）。
  - run `48383487392`（commit `cfb2c23`）失败：进入 p4a 编译后，`libffi` 的
    `autogen.sh` 报 `possibly undefined macro: LT_SYS_SYMBOL_USCORE`，缺少
    `libltdl-dev`。
  - 修复：工作流安装 `automake autoconf libtool libltdl-dev libffi-dev`，修复后重新触发。
  - 下次先执行：`gh run list -R Rylin512/image-edit-android --workflow "Android APK" --limit 3`
    找到最新 run。
  - 成功 → `gh run download <run-id> -R Rylin512/image-edit-android -n image-edit-android-debug`，
    然后按下面的「真机验证」项测试。
  - 失败 → `gh run view <run-id> -R Rylin512/image-edit-android --log-failed`。优先检查：
    1. `pyjnius` / `Pillow` / `libwebp` / `numpy` 在 CPython 3.14 下的编译
    2. `android/patch_deploy.py` 的两个 patch 是否匹配 PySide6 6.12.1 的实际源码
    3. manifest 里三个媒体权限是否生效
- **桌面 CI run `48377525005`**（commit `86fd7b7`）：触发时进行中，下次一并确认是否全绿。
- 2026-12-10 凌晨用户去睡觉；已留 15 分钟一次的轻量监控，构建结束后记录结果。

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
  - APK 尚未构建验证；p4a recipe 固定 Pillow 11.3.0（其 Python 3.14 支持是 preview）。
  - AVIF / JPEG 2000 / HEIF / JPEG XL 仍不可用（见待办）。
  - APK 体积会增加；`libwebp` 让 Pillow 支持 WebP，Qt 仍是回退。

### 2026-12-10 — 文件读写（相册 + 文件管理器 + SAF 保存）

- 相册权限、MediaStore 缩略图网格、缓存复制、文件管理器回退。
- 保存复用 `ImageDocument.save` / `codecs`，支持桌面端的格式与有损/无损参数；
  staging 后流式写入 content URI。
- 已知缺陷：Pillow/RAW 之外的可选格式仍缺；真机验证待做。
