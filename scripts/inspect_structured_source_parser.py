from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List

CURRENT_DIR = os.path.dirname(__file__)
REPO_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from backend.services.semantic_source_service import semantic_source_service
from backend.services.structured_source_parser_service import structured_source_parser_service


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Inspect structured source parser output.")
    parser.add_argument("--source-hash", action="append", dest="source_hashes", default=[])
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args(argv)

    if args.source_hashes:
        sources = [
            structured_source_parser_service.parse_source_by_hash(source_hash)
            for source_hash in args.source_hashes
        ]
    else:
        materialized = semantic_source_service.list_materialized_sources()
        sources = [
            structured_source_parser_service.parse_source(source)
            for source in materialized[: max(1, args.limit)]
        ]

    print(json.dumps(sources, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
