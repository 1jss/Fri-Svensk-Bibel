#!/usr/bin/env python3
"""Search the Swedish FSB text for words, phrases and regular expressions.

The tool searches the FSB verses, not the original-language text. Use
``--scope`` to limit the search to the Old or New Testament, ``--book`` to one
book and ``--chapter`` to one chapter. Searches are case-insensitive and
literal by default; ``--regex`` and ``--case-sensitive`` change that, and
``--whole-word`` keeps matches from landing inside longer words.

Machine interface (default): JSON on stdout. Human interface:
``--format text``. With ``--count`` only the number of matching verses is
reported.

Examples:
    python3 scripts/search.py "Kores" --scope ot
    python3 scripts/search.py "tempelslav" --book Esra
    python3 scripts/search.py "Artasasta" --scope ot --count
    python3 scripts/search.py "Art(a|e)xerxes" --regex --scope ot
    python3 scripts/search.py "Jerusalem" --book Esra --chapter 1
    python3 scripts/search.py "kärl" --whole-word --scope ot --limit 5
    python3 scripts/search.py "tempel" --book Esra --format text

The tool only reports. It never changes the biblical text.
"""

from __future__ import annotations

import argparse
import re
import sys

from biblelib import (
    is_new_testament,
    is_old_testament,
    load_dataset,
    resolve_book,
    testament_scope,
)
from cli import JsonArgumentParser, add_output_options, emit_failure, print_json, success

TOOL = "search"


def scope_label(scope: str) -> str:
    return {
        "all": "hela bibeln",
        "nt": "Nya testamentet",
        "ot": "Gamla testamentet",
    }[scope]


def compile_pattern(args: argparse.Namespace) -> re.Pattern[str]:
    """Compile the query as a literal string or a regular expression."""
    pattern = args.query if args.regex else re.escape(args.query)
    if args.whole_word:
        pattern = rf"(?<!\w)(?:{pattern})(?!\w)"
    flags = 0 if args.case_sensitive else re.IGNORECASE
    return re.compile(pattern, flags)


def collect_hits(
    dataset,
    pattern: re.Pattern[str],
    scope: str,
    book,
    chapter: int | None,
) -> list[dict]:
    """Return one hit per matching FSB verse, in canonical order."""
    books = (
        [book]
        if book is not None
        else [dataset.books[number] for number in sorted(dataset.books)]
    )
    hits: list[dict] = []
    for current in books:
        if scope == "ot" and not is_old_testament(current.number):
            continue
        if scope == "nt" and not is_new_testament(current.number):
            continue
        chapters = [chapter] if chapter is not None else sorted(current.chapters)
        for chapter_number in chapters:
            for verse, text in current.chapters[chapter_number]:
                if not pattern.search(text):
                    continue
                hits.append(
                    {
                        "book": current.swedish_name,
                        "book_number": current.number,
                        "chapter": chapter_number,
                        "verse": verse,
                        "reference": (
                            f"{current.swedish_name} {chapter_number}:{verse}"
                        ),
                        "text": text,
                        "scope": testament_scope(current.number),
                    }
                )
    return hits


def render_text(hits: list[dict], count: int) -> str:
    lines = [
        f"{hit['book']} {hit['chapter']}:{hit['verse']}\t{hit['text']}"
        for hit in hits
    ]
    lines.append(f"{count} träffar")
    return "\n".join(lines)


def build_filters(args: argparse.Namespace, book) -> dict:
    return {
        "scope": args.scope,
        "book": book.swedish_name if book is not None else None,
        "book_number": book.number if book is not None else None,
        "chapter": args.chapter,
        "regex": args.regex,
        "case_sensitive": args.case_sensitive,
        "whole_word": args.whole_word,
        "limit": args.limit,
    }


def main() -> int:
    parser = JsonArgumentParser(
        tool=TOOL,
        description="Sök i FSB-texten (svensk text, inte grundtexten).",
        epilog=(
            "Sökningen är skiftlägesokänslig och literal som standard. "
            "Använd --regex för reguljärt uttryck, --case-sensitive för "
            "exakt skiftläge och --whole-word för hela ord. --scope begränsar "
            "till GT eller NT, --book till en bok och --chapter till ett "
            "kapitel. Exempel: python3 scripts/search.py \"Kores\" --scope ot; "
            "python3 scripts/search.py \"tempelslav\" --book Esra; "
            "python3 scripts/search.py \"Art(a|e)xerxes\" --regex --scope ot"
        ),
    )
    parser.add_argument("query", help="ord, fras eller reguljärt uttryck")
    parser.add_argument(
        "--scope",
        choices=("all", "nt", "ot"),
        default="all",
        help="sök i hela bibeln (all), Nya testamentet (nt) eller Gamla testamentet (ot)",
    )
    parser.add_argument(
        "--book",
        metavar="BOK",
        help="begränsa sökningen till en bok, t.ex. 'Esra' eller 'Matt'",
    )
    parser.add_argument(
        "--chapter",
        type=int,
        metavar="N",
        help="begränsa sökningen till ett kapitel (kräver --book)",
    )
    parser.add_argument(
        "--regex",
        action="store_true",
        help="tolka sökfrågan som ett reguljärt uttryck",
    )
    parser.add_argument(
        "--case-sensitive",
        action="store_true",
        help="skilj mellan stora och små bokstäver (standard: skiftlägesokänsligt)",
    )
    parser.add_argument(
        "--whole-word",
        action="store_true",
        help="matcha bara hela ord, inte delar av längre ord",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        metavar="N",
        help="max antal träffar att visa (0 = alla, standard: 0)",
    )
    parser.add_argument(
        "--count",
        action="store_true",
        help="skriv bara antal matchande verser",
    )
    add_output_options(parser)
    args = parser.parse_args()

    if args.limit < 0:
        return emit_failure(
            TOOL, "usage_error", "--limit måste vara 0 eller ett positivt heltal"
        )
    if args.chapter is not None and args.book is None:
        return emit_failure(
            TOOL, "usage_error", "--chapter kräver --book"
        )
    if not args.query:
        return emit_failure(TOOL, "usage_error", "sökfrågan får inte vara tom")

    try:
        pattern = compile_pattern(args)
    except re.error as exc:
        return emit_failure(
            TOOL,
            "invalid_regex",
            f"ogiltigt reguljärt uttryck: {exc}",
        )

    try:
        dataset = load_dataset()
    except (OSError, ValueError) as exc:
        return emit_failure(TOOL, "data_error", str(exc))

    book = None
    if args.book is not None:
        try:
            book = resolve_book(dataset, args.book)
        except ValueError as exc:
            return emit_failure(TOOL, "unknown_book", str(exc))

    if book is not None and args.chapter is not None:
        if args.chapter not in book.chapters:
            return emit_failure(
                TOOL,
                "chapter_not_found",
                f"{book.swedish_name} har inget kapitel {args.chapter}",
                {"available_chapters": sorted(book.chapters)},
            )

    if book is not None and args.scope != "all":
        actual = "ot" if is_old_testament(book.number) else "nt"
        if actual != args.scope:
            return emit_failure(
                TOOL,
                "scope_conflict",
                (
                    f"{book.swedish_name} tillhör {scope_label(actual)}, "
                    f"inte {scope_label(args.scope)}"
                ),
                {"scope": args.scope, "book_number": book.number},
            )

    hits = collect_hits(dataset, pattern, args.scope, book, args.chapter)
    count = len(hits)
    if args.limit:
        hits = hits[: args.limit]

    if args.count:
        if args.format == "text":
            print(count)
        else:
            print_json(
                success(
                    TOOL,
                    {
                        "query": args.query,
                        "filters": build_filters(args, book),
                        "count": count,
                        "hits": [],
                    },
                ),
                pretty=args.pretty,
            )
        return 0

    data = {
        "query": args.query,
        "filters": build_filters(args, book),
        "count": count,
        "hits": hits,
    }
    if args.format == "text":
        print(render_text(hits, count))
    else:
        print_json(success(TOOL, data), pretty=args.pretty)
    return 0


if __name__ == "__main__":
    sys.exit(main())
