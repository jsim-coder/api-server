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


def test_archive_verification_accepts_allowlisted_specs(tmp_path: Path) -> None:
    dest = tmp_path / "fn.zip"
    with zipfile.ZipFile(dest, "w") as archive:
        archive.writestr("api_server/engine.py", "x")
        archive.writestr("openapi/infotrack_lto.json", "{}")
    _PACK_MOD.verify_archive(dest)
