#!/usr/bin/env python3
"""
Package one or more installed CPython standard library trees into a single zip
for the Android APK.

The archive is rooted at ``lib/pythonX.Y/`` so it can be extracted directly into
the app's private Python home directory (``PyConfig.home`` expects
``<home>/lib/pythonX.Y``).

When multiple ABIs are supplied, files that exist in more than one tree must be
byte-for-byte identical. ABI-specific files (such as ``lib-dynload`` extension
modules and ``_sysconfigdata__android_<triplet>.py``) are expected to have
different names and are merged as-is.

Usage:
    package_android_python.py --output OUT.zip --python-version 3.13 STDLIB [STDLIB ...]
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import sys
import zipfile

EXCLUDED_TOP_LEVEL_DIRS = {
    "test",
    "idlelib",
    "tkinter",
    "ensurepip",
    "venv",
    "site-packages",
}
EXCLUDED_FILE_SUFFIXES = {".pyc", ".pyo"}
REQUIRED_FILES = ("os.py", "encodings/__init__.py")


def fail(message: str) -> None:
    raise SystemExit(f"package_android_python.py: {message}")


def sha256_file(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_excluded_top_level(name: str) -> bool:
    if name in EXCLUDED_TOP_LEVEL_DIRS:
        return True
    return name.startswith("config-")


def collect_stdlib_files(root: pathlib.Path) -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if entry.name == "__pycache__" or is_excluded_top_level(entry.name):
            continue
        if entry.is_dir():
            for child in sorted(entry.rglob("*")):
                rel = child.relative_to(root)
                if any(part == "__pycache__" for part in rel.parts):
                    continue
                if not child.is_file():
                    continue
                if child.suffix in EXCLUDED_FILE_SUFFIXES:
                    continue
                files.append(rel)
        elif entry.is_file():
            if entry.suffix in EXCLUDED_FILE_SUFFIXES:
                continue
            files.append(pathlib.Path(entry.name))
    return files


def package_stdlib(output: pathlib.Path, python_version: str, stdlib_dirs: list[pathlib.Path]) -> None:
    merged: dict[str, tuple[pathlib.Path, int, str]] = {}
    prefix = f"lib/python{python_version}/"

    for stdlib_dir in stdlib_dirs:
        if not stdlib_dir.is_dir():
            fail(f"stdlib directory not found: {stdlib_dir}")

        for required in REQUIRED_FILES:
            if not (stdlib_dir / required).is_file():
                fail(f"required stdlib file is missing: {stdlib_dir / required}")
        if not (stdlib_dir / "lib-dynload").is_dir():
            fail(f"lib-dynload directory is missing: {stdlib_dir / 'lib-dynload'}")

        sysconfig_files = sorted(stdlib_dir.glob("_sysconfigdata__android_*.py"))
        if not sysconfig_files:
            fail(f"no _sysconfigdata__android_*.py found in {stdlib_dir}")

        root_files = collect_stdlib_files(stdlib_dir)
        if not any((stdlib_dir / rel).is_file() for rel in root_files):
            fail(f"stdlib directory has no files: {stdlib_dir}")

        for rel in root_files:
            source = stdlib_dir / rel
            arcname = prefix + rel.as_posix()
            size = source.stat().st_size
            digest = sha256_file(source)
            existing = merged.get(arcname)
            if existing is not None:
                old_path, old_size, old_digest = existing
                if old_size != size or old_digest != digest:
                    fail(
                        f"conflicting stdlib file {arcname}:\n"
                        f"  {old_path}\n"
                        f"  {source}\n"
                        "Merged ABI stdlib trees must agree on shared files."
                    )
                continue
            merged[arcname] = (source, size, digest)

        print(
            f"Scanned {stdlib_dir}: {len(root_files)} files, "
            f"sysconfig data: {', '.join(path.name for path in sysconfig_files)}"
        )

    for required in REQUIRED_FILES:
        if prefix + required not in merged:
            fail(f"required stdlib entry missing from merged archive: {prefix + required}")
    if not any(name.startswith(prefix + "lib-dynload/") for name in merged):
        fail("merged stdlib archive has no lib-dynload extension modules")

    output.parent.mkdir(parents=True, exist_ok=True)
    temp_output = output.with_name(output.name + ".tmp")
    if temp_output.exists():
        temp_output.unlink()

    uncompressed = 0
    with zipfile.ZipFile(temp_output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for arcname in sorted(merged):
            source, size, _ = merged[arcname]
            archive.write(source, arcname)
            uncompressed += size

    with zipfile.ZipFile(temp_output, "r") as archive:
        bad_entry = archive.testzip()
        if bad_entry is not None:
            temp_output.unlink()
            fail(f"archive integrity check failed at {bad_entry}")

    temp_output.replace(output)
    compressed = output.stat().st_size
    print(
        f"Wrote {output}: {len(merged)} files, "
        f"{uncompressed / (1024 * 1024):.1f} MiB uncompressed, "
        f"{compressed / (1024 * 1024):.1f} MiB compressed"
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=pathlib.Path, help="Output zip archive")
    parser.add_argument(
        "--python-version",
        required=True,
        help="CPython major.minor version (for example 3.13)",
    )
    parser.add_argument("stdlib_dirs", nargs="+", type=pathlib.Path, help="Installed prefix/lib/pythonX.Y directories")
    args = parser.parse_args(argv)

    if not re.fullmatch(r"\d+\.\d+", args.python_version):
        fail(f"invalid --python-version: {args.python_version}")
    if args.output.suffix != ".zip":
        fail(f"output must end with .zip: {args.output}")

    package_stdlib(args.output, args.python_version, args.stdlib_dirs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
