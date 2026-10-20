from __future__ import annotations

import argparse
from pathlib import Path

from api_server.catalogue import load_catalogue_into_store
from api_server.captures import captures_dir
from api_server.csv_templates import load_csv_into_store, write_generated_files
from api_server.fixtures import build_store
from api_server.settings import load_settings, repo_root
from api_server.title_files import load_title_files_into_store


def generate_template_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Write CSV fixtures and a plain-English call guide from OpenAPI files.")
    parser.add_argument("--templates-dir", help="Directory for one CSV per OpenAPI file")
    parser.add_argument("--guides-dir", help="Directory for one Markdown guide per OpenAPI file")
    args = parser.parse_args(argv)
    settings = load_settings()
    root = repo_root()
    templates_dir = Path(args.templates_dir) if args.templates_dir else root / "fixtures" / "templates"
    guides_dir = Path(args.guides_dir) if args.guides_dir else root / "fixtures" / "guides"
    written = write_generated_files(settings.openapi_dir, templates_dir, guides_dir)
    for path in written:
        print(path)


def load_fixtures_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load CSV dummy responses into the fixture store.")
    parser.add_argument("csv", help="CSV file produced by generate-template")
    args = parser.parse_args(argv)
    settings = load_settings()
    store = build_store(
        kind=settings.store,
        path=settings.store_path,
        table_name=settings.table_name,
        region=settings.aws_region,
    )
    text = Path(args.csv).read_text(encoding="utf-8")
    count = load_csv_into_store(text, store)
    print(f"Loaded {count} fixture row(s).")


def load_catalogue_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load staging capture fixtures into the fixture store.")
    parser.add_argument(
        "json",
        nargs="?",
        default="",
        help="Optional catalogue JSON. Default is gitignored openapi/infotrack-data captures.",
    )
    args = parser.parse_args(argv)
    settings = load_settings()
    store = build_store(
        kind=settings.store,
        path=settings.store_path,
        table_name=settings.table_name,
        region=settings.aws_region,
    )
    if args.json:
        path = Path(args.json)
        count = load_catalogue_into_store(store, path)
        print(f"Loaded {count} catalogue fixture(s) from {path}.")
        return
    folder = captures_dir()
    count = load_catalogue_into_store(store)
    print(f"Loaded {count} capture fixture(s) from {folder} into {settings.store}.")


def load_title_files_main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load captured title-search PDFs into the fixture store.")
    parser.add_argument(
        "folder",
        nargs="?",
        default="",
        help="Optional PDF folder. Default is fixtures/title-files.",
    )
    args = parser.parse_args(argv)
    settings = load_settings()
    store = build_store(
        kind=settings.store,
        path=settings.store_path,
        table_name=settings.table_name,
        region=settings.aws_region,
    )
    folder = Path(args.folder) if args.folder else settings.title_files_dir
    count = load_title_files_into_store(store, folder)
    print(f"Loaded {count} title file(s) from {folder} into {settings.store}.")
