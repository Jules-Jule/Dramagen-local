# -*- coding: utf-8 -*-
"""
ingest_cli.py — CLI nạp hàng loạt kịch bản sạch vào kho thư viện tích lũy `library/`.
"""
import argparse
import json
from pathlib import Path

from core.ingest_pipeline import IngestPipeline
from core.library_manager import LibraryManager
from core.llm_client import LLMClient, load_config

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Dramagen Library Ingest CLI")
    parser.add_argument("--inputs", nargs="+", required=True, help="File .txt/.srt hoặc thư mục nguồn để học")
    parser.add_argument("--dry-split", action="store_true", help="Chỉ test nhận diện & tách tổng tập (không gọi LLM)")
    parser.add_argument("--force", action="store_true", help="Học lại ngay cả khi hash câu chuyện đã tồn tại")
    args = parser.parse_args()

    lib = LibraryManager(ROOT / "library")
    llm = None
    if not args.dry_split:
        cfg = load_config(ROOT)
        llm = LLMClient(cfg, ROOT / "prompts")

    pipe = IngestPipeline(ROOT, llm, lib)
    summary = pipe.ingest_files(args.inputs, dry_split=args.dry_split, force=args.force)
    print("\n=== INGEST SUMMARY ===")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
