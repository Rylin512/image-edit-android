"""Make the pyside6-android-deploy APK usable on a device.

The stock output of ``pyside6-android-deploy`` has two problems for this app:

* the bundled Qt libraries are built against a newer libc++ than the
  ``libc++_shared.so`` that ends up in the APK, so ``libshiboken6.abi3.so``
  fails to load (missing ``std::__ndk1::__hash_memory``). NDK r30's libc++
  (clang 21) has the symbol; r28c's does not;
* p4a's ``genericndkbuild`` pyjnius patch expects the bootstrap to export
  ``WebView_AndroidGetJNIEnv``, but the ``qt`` bootstrap does not, so
  ``import jnius`` fails and Android media access silently degrades.

This script rewrites the APK:

1. replaces ``libc++_shared.so`` with the one from the NDK the build used;
2. adds ``libjnienv_shim.so`` (built from ``android/jnienv_shim.c``);
3. rebuilds ``libpybundle.so`` with ``jnius.so`` given a ``DT_NEEDED`` entry
   on the shim, using the same USTAR + gzip layout as p4a's ``make_tar``.

The APK is left unsigned; the caller runs ``zipalign`` and ``apksigner``.
"""

from __future__ import annotations

import argparse
import gzip
import io
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path

LIBCXX_ENTRY = "lib/arm64-v8a/libc++_shared.so"
SHIM_ENTRY = "lib/arm64-v8a/libjnienv_shim.so"
BUNDLE_ENTRY = "lib/arm64-v8a/libpybundle.so"
JNIUS_SUFFIX = "site-packages/jnius/jnius.so"


def patch_bundle(source: Path, patchelf: str, needed: str, workdir: Path) -> Path:
    """Return a rebuilt libpybundle with jnius.so depending on the shim."""
    patched = workdir / "jnius.so"
    destination = workdir / "libpybundle.so"
    with (
        tarfile.open(source, "r:gz") as source_tar,
        gzip.GzipFile(filename=str(destination), mode="wb", mtime=0) as compressed,
    ):
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as out:
            seen = False
            for member in source_tar:
                if member.isfile() and member.name.endswith(JNIUS_SUFFIX):
                    data = source_tar.extractfile(member).read()
                    patched.write_bytes(data)
                    if needed.encode() not in _needed_libraries(patched):
                        subprocess.run(
                            [patchelf, "--add-needed", needed, str(patched)],
                            check=True,
                        )
                    data = patched.read_bytes()
                    member.size = len(data)
                    out.addfile(member, io.BytesIO(data))
                    seen = True
                elif member.isfile():
                    handle = source_tar.extractfile(member)
                    if handle is None:
                        raise SystemExit(f"Could not read {member.name}")
                    out.addfile(member, handle)
                else:
                    out.addfile(member)
            if not seen:
                raise SystemExit(f"jnius.so not found inside {source}")
    return destination


def _needed_libraries(path: Path) -> bytes:
    result = subprocess.run(["readelf", "-d", str(path)], check=True, capture_output=True).stdout
    return result


def repack(apk: Path, output: Path, replacements: dict[str, Path]) -> None:
    with zipfile.ZipFile(apk) as source, zipfile.ZipFile(output, "w") as target:
        written = set()
        for info in source.infolist():
            name = info.filename
            path = replacements.get(name)
            if path is not None:
                data = path.read_bytes()
                written.add(name)
            else:
                data = source.read(name)
            entry = zipfile.ZipInfo(name, info.date_time)
            entry.compress_type = (
                zipfile.ZIP_STORED if name.startswith("lib/") else info.compress_type
            )
            entry.external_attr = info.external_attr
            entry.create_system = info.create_system
            entry.flag_bits = info.flag_bits & ~0x08
            target.writestr(entry, data)
        missing = set(replacements) - written
        for name in sorted(missing):
            data = replacements[name].read_bytes()
            entry = zipfile.ZipInfo(name, (2024, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_STORED
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, data)
            written.add(name)
    print(f"wrote {output} ({output.stat().st_size} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", required=True, type=Path)
    parser.add_argument("--libcxx", required=True, type=Path)
    parser.add_argument("--shim", required=True, type=Path)
    parser.add_argument("--patchelf", default="patchelf")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="image-edit-apk-") as tmp:
        workdir = Path(tmp)
        bundle = workdir / "libpybundle.so.gz"
        with zipfile.ZipFile(args.apk) as apk:
            if BUNDLE_ENTRY not in apk.namelist():
                raise SystemExit(f"{BUNDLE_ENTRY} is missing from {args.apk}")
            bundle.write_bytes(apk.read(BUNDLE_ENTRY))

        rebuilt_bundle = patch_bundle(bundle, args.patchelf, SHIM_ENTRY.split("/")[-1], workdir)
        repack(
            args.apk,
            args.output,
            {
                LIBCXX_ENTRY: args.libcxx,
                BUNDLE_ENTRY: rebuilt_bundle,
                SHIM_ENTRY: args.shim,
            },
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
