"""Build the Lambda zip: api_server package, OpenAPI files, and PyYAML."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path


def pack_lambda(root: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = root / "lambda-stage"
    if stage.exists():
        for child in stage.rglob("*"):
            if child.is_file():
                child.unlink()
    stage.mkdir(exist_ok=True)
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
            "--quiet",
        ]
    )
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        src = root / "src" / "api_server"
        for path in src.rglob("*.py"):
            archive.write(path, Path("api_server") / path.relative_to(src))
        openapi = root / "openapi"
        for path in openapi.rglob("*"):
            if path.is_file() and path.name != ".gitkeep":
                archive.write(path, Path("openapi") / path.relative_to(openapi))
        for path in stage.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(stage).as_posix())
    return dest


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("api-server-lambda.zip")
    pack_lambda(root, dest)
    print(dest)


if __name__ == "__main__":
    main()
