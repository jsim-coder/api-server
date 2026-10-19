import importlib.util
import zipfile
from pathlib import Path

_PACK = Path(__file__).resolve().parents[1] / "scripts" / "pack-lambda.py"
_SPEC = importlib.util.spec_from_file_location("pack_lambda", _PACK)
assert _SPEC and _SPEC.loader
_PACK_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_PACK_MOD)


def test_openapi_specs_are_top_level_only(tmp_path: Path) -> None:
    openapi = tmp_path / "openapi"
    openapi.mkdir()
    (openapi / "infotrack_lto.json").write_text("{}", encoding="utf-8")
    nested = openapi / "infotrack-data"
    nested.mkdir()
    (nested / "capture.json").write_text("{}", encoding="utf-8")
    names = [path.name for path in _PACK_MOD.openapi_specs(openapi)]
    assert names == ["infotrack_lto.json"]


def test_archive_verification_rejects_captures(tmp_path: Path) -> None:
    dest = tmp_path / "fn.zip"
    with zipfile.ZipFile(dest, "w") as archive:
        archive.writestr("api_server/engine.py", "x")
        archive.writestr("openapi/infotrack_lto.json", "{}")
        archive.writestr("openapi/infotrack-data/secret.json", "{}")
    try:
        _PACK_MOD.verify_archive(dest)
    except RuntimeError as error:
        assert "blocked" in str(error)
        return
    raise AssertionError("captures must not pack")


def test_pack_lambda_includes_title_pdfs(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "repo"
    (root / "src" / "api_server").mkdir(parents=True)
    (root / "src" / "api_server" / "engine.py").write_text("x", encoding="utf-8")
    (root / "openapi").mkdir()
    (root / "openapi" / "infotrack_lto.json").write_text("{}", encoding="utf-8")
    files = root / "fixtures" / "title-files"
    files.mkdir(parents=True)
    (files / "2448722.pdf").write_bytes(b"%PDF-1.4 fixture")
    dest = tmp_path / "fn.zip"
    monkeypatch.setattr(_PACK_MOD.subprocess, "check_call", lambda *_a, **_k: None)
    _PACK_MOD.pack_lambda(root, dest)
    with zipfile.ZipFile(dest) as archive:
        names = set(archive.namelist())
    assert "fixtures/title-files/2448722.pdf" in names


def test_archive_verification_accepts_allowlisted_specs(tmp_path: Path) -> None:
    dest = tmp_path / "fn.zip"
    with zipfile.ZipFile(dest, "w") as archive:
        archive.writestr("api_server/engine.py", "x")
        archive.writestr("openapi/infotrack_lto.json", "{}")
    _PACK_MOD.verify_archive(dest)
