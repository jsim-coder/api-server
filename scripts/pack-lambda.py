"""Build the Lambda zip: api_server package, allow-listed OpenAPI files, and PyYAML."""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

SPEC_SUFFIXES = {".json", ".yaml", ".yml"}
BLOCKED_ARCHIVE_PARTS = ("infotrack-data", "captures", ".env")


def openapi_specs(openapi_dir: Path) -> list[Path]:
    if not openapi_dir.is_dir():
        return []
    return sorted(
        path
        for path in openapi_dir.iterdir()
        if path.is_file() and path.suffix.lower() in SPEC_SUFFIXES
    )


def verify_archive(archive_path: Path) -> None:
    with zipfile.ZipFile(archive_path) as archive:
        names = [name.replace("\\", "/") for name in archive.namelist()]
    blocked = [name for name in names if any(part in name.split("/") for part in BLOCKED_ARCHIVE_PARTS) or name.endswith(".env")]
    if blocked:
        raise RuntimeError(f"Lambda zip includes blocked paths: {blocked[:8]}")
    if not any(name.startswith("api_server/") and name.endswith(".py") for name in names):
        raise RuntimeError("Lambda zip is missing the api_server package.")
    if not any(name.startswith("openapi/") and Path(name).suffix.lower() in SPEC_SUFFIXES for name in names):
        raise RuntimeError("Lambda zip is missing allow-listed OpenAPI specs.")


def pack_lambda(root: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = root / "lambda-stage"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir()
    # Lambda is Python 3.12 on arm64. Install that wheel, not the Windows one.
    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "pyyaml>=6.0.0",
            "--target",
            str(stage),
            "--platform",
            "manylinux2014_aarch64",
            "--python-version",
            "3.12",
            "--implementation",
            "cp",
            "--only-binary=:all:",
            "--upgrade",
            "--quiet",
        ]
    )
    specs = openapi_specs(root / "openapi")
    if not specs:
        raise RuntimeError("No top-level OpenAPI specs found to pack.")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        src = root / "src" / "api_server"
        for path in src.rglob("*.py"):
            archive.write(path, Path("api_server") / path.relative_to(src))
        for path in specs:
            archive.write(path, Path("openapi") / path.name)
        files_dir = root / "fixtures" / "title-files"
        if files_dir.is_dir():
            for path in files_dir.glob("*.pdf"):
                archive.write(path, Path("fixtures") / "title-files" / path.name)
        for path in stage.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(stage).as_posix())
    verify_archive(dest)
    return dest


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("api-server-lambda.zip")
    pack_lambda(root, dest)
    print(dest)


if __name__ == "__main__":
    main()
