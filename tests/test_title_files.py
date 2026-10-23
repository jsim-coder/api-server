from pathlib import Path

from api_server.engine import MockEngine
from api_server.fixtures import MemoryStore
from api_server.settings import Settings
from api_server.title_files import load_title_files_into_store


def _settings(folder: Path) -> Settings:
    return Settings(
        openapi_dir=folder,
        store="memory",
        store_path=folder / "store.json",
        table_name="",
        api_key="",
        aws_region="ap-southeast-2",
        title_files_dir=folder,
    )


def test_get_files_serves_store_bytes_and_order_alias(tmp_path: Path) -> None:
    store = MemoryStore()
    store.put_provider_file("2448722", b"%PDF-1.4 stored", filename="2448722.pdf", aliases=("2448718",))
    settings = _settings(tmp_path / "empty")
    engine = MockEngine(settings, store, operations=[])
    direct = engine.dispatch("GET", "/v3/api/files/2448722")
    assert direct.status == 200
    assert direct.body.startswith(b"%PDF")
    assert direct.raw is True
    alias = engine.dispatch("GET", "/v3/api/files/2448718")
    assert alias.status == 200
    assert alias.body == direct.body


def test_constructed_order_id_serves_source_pdf(tmp_path: Path) -> None:
    folder = tmp_path / "title-files"
    folder.mkdir()
    (folder / "2448782.pdf").write_bytes(b"%PDF-1.4 catalogue")
    engine = MockEngine(_settings(folder), MemoryStore(), operations=[])
    response = engine.dispatch("GET", "/v3/api/files/22448782")
    assert response.status == 200
    assert response.body == b"%PDF-1.4 catalogue"


def test_load_title_files_prefers_file_id_pdf(tmp_path: Path) -> None:
    folder = tmp_path / "title-files"
    folder.mkdir()
    (folder / "2448722.pdf").write_bytes(b"%PDF-1.4 fileid")
    (folder / "file_download_plan_with_titles.csv").write_text(
        "file_url,folio_reference,state,order_id,source_json,folio_source,mapping_status,file\n"
        "https://example.test/v3/api/files/2448722,3/SP3434,NSW,2448718,capture.json,folio,mapped,other.pdf\n",
        encoding="utf-8",
    )
    store = MemoryStore()
    count = load_title_files_into_store(store, folder)
    assert count == 1
    name, body = store.get_provider_file("2448718") or ("", b"")
    assert name == "2448722.pdf"
    assert body.startswith(b"%PDF")
