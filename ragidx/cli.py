'''Command line interface for ragidx.'''

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .store import build_index, query_index


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='ragidx',
        description='Build and query a keyword index over local notes.',
    )
    sub = parser.add_subparsers(dest='command', required=True)

    build = sub.add_parser('build', help='index a notes directory')
    build.add_argument('notes_dir', type=Path)
    build.add_argument('--db', type=Path, default=Path('idx.db'))

    query = sub.add_parser('query', help='look up notes')
    query.add_argument('text')
    query.add_argument('--db', type=Path, default=Path('idx.db'))
    query.add_argument('--top', type=int, default=5)
    query.add_argument('--json', action='store_true', dest='as_json')
    return parser


def print_results(results: list[dict[str, object]], as_json: bool) -> None:
    if as_json:
        print(json.dumps(results, indent=2))
        return
    if not results:
        print('no matches')
        return
    for number, result in enumerate(results, start=1):
        print(f"{number}. {result['path']}  score={result['score']}")
        print(f"   {result['title']}")
        print(f"   {result['snippet']}")


def main(argv: list[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'build':
            count = build_index(args.notes_dir, args.db)
            print(f'indexed {count} notes into {args.db}')
            return 0
        if args.top < 1:
            parser.error('--top must be at least 1')
        results = query_index(args.db, args.text, args.top)
        print_results(results, args.as_json)
        return 0
    except (FileNotFoundError, NotADirectoryError, ValueError) as exc:
        print(f'ragidx: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
