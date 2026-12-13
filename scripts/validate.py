#!/usr/bin/env python3
"""Validate the canonical FSB XML, optionally against the 1917 reference.

This script intentionally has no third-party dependencies. It checks the
structural invariants that the project relies on:

- the file is well-formed XML with an <XMLBIBLE> root
- 66 books with bnumber 1..66
- no duplicate verse keys
- verse numbering gaps and empty verses are reported
- double quotation marks are balanced across each book; single quotes are
  balanced per chapter (warning)
- a verse that starts with lowercase text does not follow a verse ending with
  a period (warning); the specific lowercase ``och`` check has an automatic fix
- old name genitives such as ``Jesu`` and ``Kristi`` are reported (warning);
  guide §4 requires ``Jesus Kristus`` or a rewrite with ``av``/``från``
- archaic or stilted words from guide §3 are reported (warning), for example
  ``skedde``, ``såsom``, ``tillika`` and ``ögontjänst``

By default only ``data/bibles/FSB.xml`` is validated. With ``--include-1917``
the fixed 1917 reference is parsed as before, its verse keys are compared with
FSB, and a ``ref`` section is added to the JSON report. Quote warnings are not
emitted for 1917 because its apostrophes make them misleading.

With ``--baseline`` the current FSB report is compared with the FSB file at git
HEAD (``git show HEAD:data/bibles/FSB.xml``). Only new and fixed errors and
warnings are reported, and the exit status depends on the new issues rather
than on pre-existing ones.

With ``--chapter "Lukas 2"`` the full Bible is still validated, but the report
is filtered to that chapter. Double-quote warnings are reported at the chapter
where an unclosed quotation starts, and may span chapter boundaries. Single
quotes are checked per chapter.

With ``--summary`` only the summary is printed: a compact text line (plus the
baseline counts when ``--baseline`` is used), or a JSON object containing only
``ok``, ``tool`` and ``data.summary``. The exit status is unchanged.

Errors make the script exit with status 1. Warnings do not, unless ``--strict``
is used.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from biblelib import (
    continuation_issues,
    double_quote_status,
    load_dataset,
    lowercase_continuation_issues,
    quote_issues,
    resolve_book,
    split_reference,
)
from cli import failure, print_json

ROOT = Path(__file__).resolve().parents[1]
FSB_PATH = ROOT / "data" / "bibles" / "FSB.xml"
REF_PATH = ROOT / "data" / "bibles" / "1917.xml"
BASELINE_SOURCE = f"HEAD:{FSB_PATH.relative_to(ROOT).as_posix()}"

# Guide §4: no old Latin-style name genitives.
OLD_NAME_GENITIVES = {
    "Jesu": "Jesus",
    "Kristi": "Kristus",
    "Pauli": "Paulus",
    "Petri": "Petrus",
    "Johannis": "Johannes",
}
OLD_NAME_GENITIVE_RE = re.compile(
    r"\b(" + "|".join(OLD_NAME_GENITIVES) + r")\b"
)

# Guide §3: archaic, stilted or unclear words that should be reviewed.
# Words with legitimate theological or quotational use (köttslig, tuktar) and
# words that would give false positives (sades, eder) are deliberately absent.
ARCHAIC_WORDS = {
    "skedde": "använd hände",
    "utgjuts": "överväg utgöts eller offras",
    "bestänkelse": "förklara i not eller skriv om",
    "förökas": "överväg ges i rikt mått",
    "ostraffliga": "använd oklandervärda eller oförvitliga",
    "ögontjänst": "skriv om, t.ex. för att synas",
    "själiska": "överväg naturliga eller jordiska",
    "lemmar": "överväg kroppsdelar där bilden inte kräver lemmar",
    "sannerligen": "använd verkligen eller Jag säger er sanningen",
    "såsom": "använd som",
    "hylla": "använd tillbe eller prisa",
    "tillika": "använd också eller tillsammans med",
    "likväl": "använd ändå eller dock",
    "ty": "använd för eller eftersom",
    "förvisso": "använd visserligen",
    "varmed": "skriv om, t.ex. vad ska man ... med",
    "icke": "använd inte",
}
ARCHAIC_RE = re.compile(
    r"\b(" + "|".join(sorted(ARCHAIC_WORDS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# FSB follows SFB15. These differences from the 1917 reference are intentional.
KNOWN_FSB_ONLY_KEYS: set[tuple[int, int, int]] = {
    (12, 21, 26),
    (19, 49, 21),
    (25, 1, 22),
    (42, 17, 37),
}
KNOWN_REF_ONLY_KEYS: set[tuple[int, int, int]] = {
    (9, 3, 22),
    (15, 7, 29),
    (20, 8, 37),
    (40, 17, 21),
    (40, 18, 11),
    (40, 23, 14),
    (41, 7, 16),
    (41, 9, 44),
    (41, 9, 46),
    (41, 11, 26),
    (41, 15, 28),
    (42, 17, 36),
    (43, 5, 4),
    (43, 7, 53),
    (44, 8, 37),
    (44, 15, 34),
    (44, 24, 7),
    (45, 16, 24),
}
# SFB15 utelämnar dessa versnummer. FSB följer samma numrering och har därför
# avsiktliga luckor i versföljden.
KNOWN_VERSE_GAPS: set[tuple[int, int, int]] = {
    (40, 17, 21),
    (40, 18, 11),
    (40, 23, 14),
    (41, 7, 16),
    (41, 9, 44),
    (41, 9, 46),
    (41, 11, 26),
    (41, 15, 28),
    (42, 17, 36),
    (42, 23, 17),
    (43, 5, 4),
    (44, 8, 37),
    (44, 15, 34),
    (44, 24, 7),
    (44, 28, 29),
    (45, 16, 24),
}


class Result:
    def __init__(self, label: str, path: Path) -> None:
        self.label = label
        self.path = path
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.verses: list[tuple[int, int, int, str]] = []
        self.books: list[ET.Element] = []
        self.root: ET.Element | None = None
        # Chapter quote diagnostics keyed by (book number, chapter number).
        self.quote_details: dict[tuple[int, int], list[dict]] = {}
        # Continuation diagnostics keyed by the previous verse's chapter.
        self.continuation_details: dict[tuple[int, int], list[dict]] = {}

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)


def _validate_root(result: Result, root: ET.Element) -> Result:
    result.root = root
    if root.tag != "XMLBIBLE":
        result.error(f"root element is <{root.tag}>, expected <XMLBIBLE>")

    info = root.find("INFORMATION")
    if info is None:
        result.error("missing <INFORMATION>")
    else:
        for field in ("title", "date"):
            if info.find(field) is None or not (info.findtext(field) or "").strip():
                result.warn(f"<INFORMATION> is missing a non-empty <{field}>")

    books = root.findall("BIBLEBOOK")
    result.books = books
    if len(books) != 66:
        result.error(f"found {len(books)} books, expected 66")

    numbers: list[int] = []
    for book in books:
        raw = book.get("bnumber")
        try:
            number = int(raw or "")
        except ValueError:
            result.error(f"invalid bnumber {raw!r}")
            continue
        numbers.append(number)

        if not (book.get("bname") or "").strip():
            result.error(f"book {number} has no bname")
        if not (book.get("bsname") or "").strip():
            result.error(f"book {number} has no bsname")

        chapters = book.findall("CHAPTER")
        if not chapters:
            result.error(f"book {number} has no chapters")
        chapter_numbers: list[int] = []
        book_chapters: list[tuple[int, dict[int, str]]] = []
        for chapter in chapters:
            raw_chapter = chapter.get("cnumber")
            try:
                chapter_number = int(raw_chapter or "")
            except ValueError:
                result.error(f"book {number} has invalid cnumber {raw_chapter!r}")
                continue
            chapter_numbers.append(chapter_number)

            verse_numbers: list[int] = []
            verse_texts: dict[int, str] = {}
            for verse in chapter.findall("VERS"):
                raw_verse = verse.get("vnumber")
                try:
                    verse_number = int(raw_verse or "")
                except ValueError:
                    result.error(
                        f"book {number} chapter {chapter_number} has invalid vnumber {raw_verse!r}"
                    )
                    continue
                verse_numbers.append(verse_number)
                text = "".join(verse.itertext())
                verse_texts[verse_number] = text
                result.verses.append((number, chapter_number, verse_number, text))

            result.quote_details[(number, chapter_number)] = quote_issues(verse_texts)
            book_chapters.append((chapter_number, verse_texts))

            if verse_numbers and verse_numbers != list(range(1, max(verse_numbers) + 1)):
                missing = sorted(
                    set(range(1, max(verse_numbers) + 1))
                    - set(verse_numbers)
                    - {
                        verse
                        for book, chapter, verse in KNOWN_VERSE_GAPS
                        if book == number and chapter == chapter_number
                    }
                )
                if missing:
                    result.warn(
                        f"book {number} chapter {chapter_number} has verse gaps: {missing}"
                    )
            if verse_numbers != sorted(verse_numbers):
                result.error(
                    f"book {number} chapter {chapter_number} has unsorted verse numbers"
                )

        double_status = double_quote_status(book_chapters)
        for chapter_number, _ in book_chapters:
            for issue in result.quote_details[(number, chapter_number)]:
                if issue["quote_type"] != "double":
                    continue
                if double_status["balanced"]:
                    issue["balanced"] = True
                    issue["unclosed_from"] = None
                elif chapter_number == double_status["unclosed_chapter"]:
                    issue["balanced"] = False
                    issue["unclosed_from"] = double_status["unclosed_verse"]
                else:
                    issue["balanced"] = True
                    issue["unclosed_from"] = None

        for issue in continuation_issues(book_chapters):
            if not issue["fixable"]:
                # Question marks and exclamation marks can belong to a quoted
                # sentence inside a larger continuation. They need a human
                # decision and are only reported by fix_continuations.py.
                continue
            result.continuation_details.setdefault(
                (number, issue["chapter"]), []
            ).append({**issue, "kind": "och"})

        for issue in lowercase_continuation_issues(book_chapters):
            result.continuation_details.setdefault(
                (number, issue["chapter"]), []
            ).append({**issue, "kind": "lowercase"})

        if chapter_numbers and chapter_numbers != list(range(1, max(chapter_numbers) + 1)):
            missing = sorted(set(range(1, max(chapter_numbers) + 1)) - set(chapter_numbers))
            result.error(f"book {number} has chapter gaps: {missing}")

    expected = list(range(1, 67))
    if numbers != expected:
        result.error(f"bnumber sequence is not 1..66: {numbers}")

    keys = [(b, c, v) for b, c, v, _ in result.verses]
    duplicates = [key for key, count in Counter(keys).items() if count > 1]
    if duplicates:
        result.error(f"{len(duplicates)} duplicate verse keys, first: {duplicates[:10]}")

    if result.label.startswith("FSB"):
        name_genitive_warnings(result)
        archaic_word_warnings(result)

    return result


def parse_text(label: str, text: str, path: Path) -> Result:
    """Parse XML from an in-memory string, used for the git baseline."""
    result = Result(label, path)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        result.error(f"XML parse error: {exc}")
        return result
    return _validate_root(result, root)


def parse_file(label: str, path: Path) -> Result:
    result = Result(label, path)
    try:
        root = ET.parse(path).getroot()
    except OSError as exc:
        result.error(f"could not read {path}: {exc}")
        return result
    except ET.ParseError as exc:
        result.error(f"XML parse error: {exc}")
        return result
    return _validate_root(result, root)


def _book_names(result: Result) -> dict[int, str]:
    names: dict[int, str] = {}
    for book in result.books:
        number = _book_number(book)
        if number is None:
            continue
        names[number] = (book.get("bname") or "").strip() or str(number)
    return names


def name_genitive_warnings(result: Result) -> None:
    """Warn about old Latin-style name genitives (guide §4)."""
    names = _book_names(result)
    for number, chapter, verse, text in result.verses:
        for match in OLD_NAME_GENITIVE_RE.finditer(text):
            word = match.group(1)
            label = names.get(number, str(number))
            result.warn(
                f'{label} {chapter}:{verse}: old name genitive "{word}"; '
                f'use "{OLD_NAME_GENITIVES[word]}" or rephrase with av/från '
                f"(guide §4)"
            )


def archaic_word_warnings(result: Result) -> None:
    """Warn about archaic or stilted words (guide §3)."""
    names = _book_names(result)
    for number, chapter, verse, text in result.verses:
        for match in ARCHAIC_RE.finditer(text):
            word = match.group(1)
            label = names.get(number, str(number))
            result.warn(
                f'{label} {chapter}:{verse}: archaic word "{word}"; '
                f"{ARCHAIC_WORDS[word.lower()]} (guide §3)"
            )


def _quote_warning(
    book_label: str, chapter: int, issue: dict
) -> str:
    unclosed_from = issue["unclosed_from"]
    location = (
        f"verse {unclosed_from}"
        if unclosed_from is not None
        else "an unknown verse"
    )
    return (
        f"{book_label} {chapter}: unbalanced {issue['quote_type']} quotes "
        f"({issue['count']}); quote opened in {location} is not closed"
    )


def quote_balance(result: Result) -> None:
    """Add one warning per unbalanced quote type and chapter.

    Diagnostics are stored in ``result.quote_details`` so that both the full
    report and a chapter-filtered report can describe the same chapter without
    falling back to book-level totals.
    """
    if result.root is None:
        return
    names = _book_names(result)
    for (number, chapter), issues in sorted(result.quote_details.items()):
        book_label = names.get(number, str(number))
        for issue in issues:
            if not issue["balanced"]:
                result.warn(_quote_warning(book_label, chapter, issue))


PUNCTUATION_LABELS = {
    ".": "period",
    "!": "exclamation mark",
    "?": "question mark",
}


def _continuation_warning(book_number: int, issue: dict) -> str:
    previous = (
        f"book {book_number} chapter {issue['chapter']} verse {issue['verse']}"
    )
    if issue["next_chapter"] == issue["chapter"]:
        following = f"verse {issue['next_verse']}"
    else:
        following = (
            f"book {book_number} chapter {issue['next_chapter']} "
            f"verse {issue['next_verse']}"
        )
    label = PUNCTUATION_LABELS.get(
        issue["punctuation"], repr(issue["punctuation"])
    )
    if issue.get("kind") == "lowercase":
        return (
            f"{previous}: sentence continues in {following} with lowercase "
            f"\"{issue['initial']}\" but ends with a {label}"
        )
    article = "an" if issue["punctuation"] == "!" else "a"
    return (
        f"{previous}: sentence continues in {following} with \"och\" "
        f"but ends with {article} {label}"
    )


def continuation_warnings(result: Result) -> None:
    """Warn when a verse ends with a period before a lowercase continuation.

    Any lowercase initial is checked. A verse that continues a sentence starts
    with a lowercase letter, so the previous verse must not end with a period.
    The specific lowercase ``och`` check can be fixed automatically by
    ``fix_continuations.py``. Question marks and exclamation marks are left to
    that tool because they can be part of a quoted sentence inside a larger
    continuation.
    """
    if result.root is None:
        return
    for (number, _chapter), issues in sorted(result.continuation_details.items()):
        for issue in issues:
            result.warn(_continuation_warning(number, issue))


def compare(fsb: Result, ref: Result) -> None:
    fsb_keys = {(b, c, v) for b, c, v, _ in fsb.verses}
    ref_keys = {(b, c, v) for b, c, v, _ in ref.verses}
    only_fsb = sorted(fsb_keys - ref_keys)
    only_ref = sorted(ref_keys - fsb_keys)
    unexpected_fsb = [key for key in only_fsb if key not in KNOWN_FSB_ONLY_KEYS]
    unexpected_ref = [key for key in only_ref if key not in KNOWN_REF_ONLY_KEYS]

    if unexpected_fsb:
        fsb.error(f"{len(unexpected_fsb)} verse keys only in FSB, first: {unexpected_fsb[:10]}")
    elif only_fsb:
        fsb.warn(f"known FSB-only verse keys: {only_fsb}")

    if unexpected_ref:
        fsb.error(f"{len(unexpected_ref)} verse keys only in 1917, first: {unexpected_ref[:10]}")
    elif only_ref:
        fsb.warn(f"known 1917-only verse keys: {only_ref}")


def _book_number(book: ET.Element) -> int | None:
    try:
        return int(book.get("bnumber", ""))
    except ValueError:
        return None


def _is_quote_warning(message: str) -> bool:
    return ": unbalanced " in message and " quotes (" in message


def _is_name_genitive_warning(message: str) -> bool:
    return ': old name genitive "' in message


def _is_archaic_word_warning(message: str) -> bool:
    return ': archaic word "' in message


def _matches_reference(
    message: str,
    book_number: int,
    chapter: int,
    book_names: tuple[str, ...],
) -> bool:
    for match in re.finditer(r"\bbook (\d+) chapter (\d+)\b", message):
        if (int(match.group(1)), int(match.group(2))) == (book_number, chapter):
            return True
    # Compare-phase messages list verse keys such as (42, 17, 37).
    for match in re.finditer(r"\((\d+),\s*(\d+),\s*(\d+)\)", message):
        if (int(match.group(1)), int(match.group(2))) == (book_number, chapter):
            return True
    for name in book_names:
        if name and message.startswith(f"{name} {chapter}:"):
            return True
    return False


def _is_other_book_quote(message: str, names: tuple[str, ...]) -> bool:
    if not _is_quote_warning(message):
        return False
    return any(name and message.startswith(f"{name} ") for name in names)


def _is_chapter_specific(message: str) -> bool:
    return bool(
        re.search(r"\bbook \d+ chapter \d+\b", message)
        or re.search(r"\(\d+,\s*\d+,\s*\d+\)", message)
    )


def filter_result(result: Result, book_number: int, chapter: int) -> Result:
    """Return a view of ``result`` limited to one chapter.

    Messages that are chapter- or book-specific for other parts of the Bible
    are removed. Global structural messages are kept so that a chapter view
    cannot hide a broken file. Quote warnings are already per chapter, so the
    selected chapter's warnings are simply kept and other chapters are dropped.
    """
    selected_books = [
        book for book in result.books if _book_number(book) == book_number
    ]
    names = tuple(
        name
        for book in selected_books
        for name in (book.get("bname", ""), book.get("bsname", ""))
        if name
    )
    other_names = tuple(
        name
        for book in result.books
        if _book_number(book) != book_number
        for name in (book.get("bname", ""), book.get("bsname", ""))
        if name
    )

    def keep(message: str) -> bool:
        if _matches_reference(message, book_number, chapter, names):
            return True
        if _is_name_genitive_warning(message):
            return False
        if _is_archaic_word_warning(message):
            return False
        if _is_other_book_quote(message, names):
            return False
        if _is_other_book_quote(message, other_names):
            return False
        if _is_chapter_specific(message):
            return False
        return True

    filtered = Result(result.label, result.path)
    filtered.root = result.root
    filtered.books = selected_books
    filtered.verses = [
        row
        for row in result.verses
        if row[0] == book_number and row[1] == chapter
    ]
    filtered.quote_details = {
        key: details
        for key, details in result.quote_details.items()
        if key == (book_number, chapter)
    }
    filtered.continuation_details = {}
    for (number, issue_chapter), details in result.continuation_details.items():
        if number != book_number:
            continue
        kept = [
            issue
            for issue in details
            if issue_chapter == chapter or issue["next_chapter"] == chapter
        ]
        if kept:
            filtered.continuation_details[(number, issue_chapter)] = kept
    filtered.errors = [message for message in result.errors if keep(message)]
    filtered.warnings = [message for message in result.warnings if keep(message)]
    return filtered


def print_result(
    result: Result,
    reference: str | None = None,
    show_warnings: bool = True,
) -> None:
    suffix = f" ({reference})" if reference else ""
    print(f"\n{result.label}: {result.path.relative_to(ROOT)}{suffix}")
    print(f"  books: {len(result.books)}")
    print(f"  verses: {len(result.verses)}")
    empty = [f"{b}:{c}:{v}" for b, c, v, text in result.verses if not text.strip()]
    print(f"  empty verse texts: {len(empty)}")
    if empty:
        preview = ", ".join(empty[:16])
        print(f"    {preview}{' ...' if len(empty) > 16 else ''}")

    if result.warnings:
        print(f"  warnings: {len(result.warnings)}")
        if show_warnings:
            for warning in result.warnings[:10]:
                print(f"    - {warning}")
            if len(result.warnings) > 10:
                print(f"    ... and {len(result.warnings) - 10} more")
        else:
            print("    (visas inte i baseline-läget; se baseline-avsnittet)")

    if result.errors:
        print(f"  errors: {len(result.errors)}")
        for error in result.errors:
            print(f"    ! {error}")
    else:
        print("  errors: 0")


def quote_payload(result: Result) -> list[dict]:
    """Return per-chapter quote diagnostics for the JSON details view."""
    names = _book_names(result)
    rows: list[dict] = []
    for (book_number, chapter), issues in sorted(result.quote_details.items()):
        book_name = names.get(book_number, str(book_number))
        for issue in issues:
            rows.append(
                {
                    "book": book_number,
                    "book_name": book_name,
                    "chapter": chapter,
                    "quote_type": issue["quote_type"],
                    "count": issue["count"],
                    "balanced": issue["balanced"],
                    "unclosed_from": issue["unclosed_from"],
                    "verses": issue["verses"],
                }
            )
    return rows


def continuation_payload(result: Result) -> list[dict]:
    """Return per-chapter continuation diagnostics for the JSON details view."""
    names = _book_names(result)
    rows: list[dict] = []
    for (book_number, chapter), issues in sorted(
        result.continuation_details.items()
    ):
        for issue in issues:
            rows.append(
                {
                    "book": book_number,
                    "book_name": names.get(book_number, str(book_number)),
                    **issue,
                }
            )
    return rows


def result_payload(
    result: Result,
    details: bool = False,
    reference: str | None = None,
) -> dict:
    payload = {
        "path": str(result.path.relative_to(ROOT)),
        "books": len(result.books),
        "verses": len(result.verses),
        "empty_verses": sum(1 for _, _, _, text in result.verses if not text.strip()),
        "errors": len(result.errors),
        "warnings": len(result.warnings),
    }
    if reference:
        payload["reference"] = reference
    if details:
        payload["empty_verse_texts"] = [
            f"{book}:{chapter}:{verse}"
            for book, chapter, verse, text in result.verses
            if not text.strip()
        ]
        payload["error_messages"] = result.errors
        payload["warning_messages"] = result.warnings
        payload["quotes"] = quote_payload(result)
        payload["continuations"] = continuation_payload(result)
    return payload


def _git_show(path: Path, label: str) -> tuple[str | None, str | None]:
    source = f"HEAD:{path.relative_to(ROOT).as_posix()}"
    try:
        completed = subprocess.run(
            ["git", "show", source],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except FileNotFoundError:
        return None, "git finns inte; --baseline kräver git"
    if completed.returncode != 0:
        detail = completed.stderr.strip() or (
            f"git avslutades med kod {completed.returncode}"
        )
        return None, f"kunde inte läsa {label} från git HEAD: {detail}"
    return completed.stdout, None


def load_head_result() -> tuple[Result | None, str | None]:
    """Load and validate FSB from git HEAD, or return a clear error."""
    text, error = _git_show(FSB_PATH, "FSB")
    if error is not None:
        return None, error
    return parse_text("FSB (HEAD)", text or "", FSB_PATH), None


def load_head_ref() -> tuple[Result | None, str | None]:
    """Load the 1917 reference from git HEAD for an opted-in baseline."""
    text, error = _git_show(REF_PATH, "1917")
    if error is not None:
        return None, error
    return parse_text("1917 (HEAD)", text or "", REF_PATH), None


def diff_messages(
    current: list[str], baseline: list[str]
) -> tuple[list[str], list[str]]:
    """Return ``(new, fixed)`` messages, preserving order and duplicates."""
    current_counts = Counter(current)
    baseline_counts = Counter(baseline)
    new_counts = current_counts - baseline_counts
    fixed_counts = baseline_counts - current_counts

    def ordered(messages: list[str], counts: Counter) -> list[str]:
        remaining = Counter(counts)
        result: list[str] = []
        for message in messages:
            if remaining[message] > 0:
                result.append(message)
                remaining[message] -= 1
        return result

    return ordered(current, new_counts), ordered(baseline, fixed_counts)


def baseline_report(
    current: Result, baseline: Result, reference: str | None = None
) -> dict:
    """Build the JSON baseline object for new and fixed issues."""
    new_errors, fixed_errors = diff_messages(current.errors, baseline.errors)
    new_warnings, fixed_warnings = diff_messages(
        current.warnings, baseline.warnings
    )
    report = {
        "source": BASELINE_SOURCE,
        "errors": {
            "new": new_errors,
            "fixed": fixed_errors,
            "new_count": len(new_errors),
            "fixed_count": len(fixed_errors),
        },
        "warnings": {
            "new": new_warnings,
            "fixed": fixed_warnings,
            "new_count": len(new_warnings),
            "fixed_count": len(fixed_warnings),
        },
        "current": {
            "errors": len(current.errors),
            "warnings": len(current.warnings),
        },
    }
    if reference:
        report["reference"] = reference
    return report


def print_baseline(report: dict, reference: str | None = None) -> None:
    suffix = f" ({reference})" if reference else ""
    print(f"\nBaseline: {report['source']}{suffix}")
    print(
        f"  current: {report['current']['errors']} error(s), "
        f"{report['current']['warnings']} warning(s)"
    )
    for key in ("errors", "warnings"):
        marker = "!" if key == "errors" else "-"
        for change in ("new", "fixed"):
            messages = report[key][change]
            print(f"  {change} {key}: {len(messages)}")
            for message in messages[:10]:
                print(f"    {marker} {message}")
            if len(messages) > 10:
                print(f"    ... and {len(messages) - 10} more")


def print_summary(
    summary: dict,
    reference: str | None = None,
    baseline: dict | None = None,
    leading_blank: bool = False,
) -> None:
    """Print the compact summary, optionally with baseline counts."""
    suffix = f" ({reference})" if reference else ""
    if leading_blank:
        print()
    print(
        f"Summary{suffix}: {summary['errors']} error(s), "
        f"{summary['warnings']} warning(s)"
    )
    if baseline is not None:
        print(
            f"Baseline{suffix}: "
            f"{summary['new_errors']} new error(s), "
            f"{summary['new_warnings']} new warning(s), "
            f"{summary['fixed_errors']} fixed error(s), "
            f"{summary['fixed_warnings']} fixed warning(s)"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit with status 1 if there are warnings as well as errors",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="write machine-readable JSON instead of text",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="indent JSON output (effective with --json)",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="include full warning/error lists and quote details in JSON output",
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help=(
            "visa bara en kompakt sammanfattning: en textrad, eller enbart "
            "data.summary med --json (--details ignoreras)"
        ),
    )
    parser.add_argument(
        "--include-1917",
        dest="include_1917",
        action="store_true",
        help="also validate the 1917 reference and compare its verse keys with FSB",
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="compare FSB with git HEAD and report only new and fixed issues",
    )
    parser.add_argument(
        "--chapter",
        dest="reference",
        metavar="KAPITEL",
        help='filtrera rapporten till ett kapitel, t.ex. "Lukas 2"',
    )
    args = parser.parse_args()

    reference = None
    filter_book = None
    filter_chapter = None
    if args.reference:
        try:
            book_raw, filter_chapter = split_reference(args.reference)
            dataset = load_dataset()
            book = resolve_book(dataset, book_raw)
            if filter_chapter not in book.chapters:
                available = (
                    f"{min(book.chapters)}-{max(book.chapters)}"
                    if book.chapters
                    else "inga"
                )
                raise ValueError(
                    f"{book.swedish_name} har inget kapitel {filter_chapter} "
                    f"(tillgängliga: {available})"
                )
        except (OSError, ValueError, ET.ParseError) as exc:
            if args.json:
                print_json(failure("validate", "invalid_reference", str(exc)))
            else:
                print(f"validate: {exc}", file=sys.stderr)
            return 1
        filter_book = book.number
        reference = f"{book.swedish_name} {filter_chapter}"

    fsb = parse_file("FSB", FSB_PATH)
    quote_balance(fsb)
    continuation_warnings(fsb)

    ref = None
    if args.include_1917:
        ref = parse_file("1917", REF_PATH)
        if not fsb.errors and not ref.errors:
            compare(fsb, ref)

    baseline = None
    if args.baseline:
        baseline, baseline_error = load_head_result()
        if baseline_error is not None:
            if args.json:
                print_json(
                    failure("validate", "baseline_unavailable", baseline_error)
                )
            else:
                print(f"validate: {baseline_error}", file=sys.stderr)
            return 1
        quote_balance(baseline)
        continuation_warnings(baseline)
        if args.include_1917:
            baseline_ref, baseline_error = load_head_ref()
            if baseline_error is not None:
                if args.json:
                    print_json(
                        failure(
                            "validate", "baseline_unavailable", baseline_error
                        )
                    )
                else:
                    print(f"validate: {baseline_error}", file=sys.stderr)
                return 1
            if not baseline.errors and not baseline_ref.errors:
                compare(baseline, baseline_ref)

    if reference is not None:
        fsb = filter_result(fsb, filter_book, filter_chapter)
        if ref is not None:
            ref = filter_result(ref, filter_book, filter_chapter)
        if baseline is not None:
            baseline = filter_result(baseline, filter_book, filter_chapter)

    baseline_data = None
    if baseline is not None:
        baseline_data = baseline_report(fsb, baseline, reference)

    errors = len(fsb.errors) + (len(ref.errors) if ref is not None else 0)
    warnings = len(fsb.warnings) + (len(ref.warnings) if ref is not None else 0)
    if baseline_data is not None:
        failed = bool(
            baseline_data["errors"]["new_count"]
            or (args.strict and baseline_data["warnings"]["new_count"])
        )
    else:
        failed = bool(errors or (args.strict and warnings))

    summary = {
        "errors": errors,
        "warnings": warnings,
        "strict": bool(args.strict),
    }
    if reference is not None:
        summary["reference"] = reference
    if baseline_data is not None:
        summary["new_errors"] = baseline_data["errors"]["new_count"]
        summary["fixed_errors"] = baseline_data["errors"]["fixed_count"]
        summary["new_warnings"] = baseline_data["warnings"]["new_count"]
        summary["fixed_warnings"] = baseline_data["warnings"]["fixed_count"]

    if args.json:
        if args.summary:
            payload = {
                "ok": not failed,
                "tool": "validate",
                "data": {"summary": summary},
            }
        else:
            data = {
                "fsb": result_payload(
                    fsb, details=args.details, reference=reference
                ),
            }
            if ref is not None:
                data["ref"] = result_payload(
                    ref, details=args.details, reference=reference
                )
            if baseline_data is not None:
                data["baseline"] = baseline_data
            data["summary"] = summary
            payload = {
                "ok": not failed,
                "tool": "validate",
                "data": data,
            }
        if args.pretty:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                json.dumps(
                    payload,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            )
        return 1 if failed else 0

    if args.summary:
        print_summary(summary, reference=reference, baseline=baseline_data)
        return 1 if failed else 0

    show_current_warnings = baseline_data is None
    print_result(fsb, reference=reference, show_warnings=show_current_warnings)
    if ref is not None:
        print_result(ref, reference=reference, show_warnings=show_current_warnings)
    if baseline_data is not None:
        print_baseline(baseline_data, reference=reference)

    print_summary(
        summary, reference=reference, baseline=baseline_data, leading_blank=True
    )
    if failed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
