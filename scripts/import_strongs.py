#!/usr/bin/env python3
"""Importera Strong-nummer från STEPBible TAHOT till UXLC:s ordnivå.

TAHOT (Translators Amalgamated Hebrew OT) är baserad på Leningradcodexen och
innehåller ordnivå, morfologi och disambigerade Strong-nummer. Den är utgiven
under CC BY 4.0 av STEPBible.org/Tyndale House.

Skriptet matchar TAHOT:s ord mot ``data/hebrew/uxlc-words.tsv``. TAHOT:s
parentetiska hebreiska referenser (t.ex. ``Num.26.1(25.19)``) används som
versnyckel, eftersom de följer UXLC:s versindelning även där den engelska
numreringen skiljer sig. Resultatet skrivs till ``data/hebrew/strongs.tsv``
och en granskningsrapport till ``data/hebrew/STRONGS-REPORT.md``.

Hämta TAHOT-filerna innan körning, t.ex.::

    mkdir -p data/extra/tahot
    curl -L --remote-name-all \\
      "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Translators%20Amalgamated%20OT%2BNT/TAHOT%20Gen-Deu%20-%20Translators%20Amalgamated%20Hebrew%20OT%20-%20STEPBible.org%20CC%20BY.txt" \\
      ...

Kör sedan::

    python3 scripts/import_strongs.py --tahot-dir data/extra/tahot
    python3 scripts/import_strongs.py --tahot-dir data/extra/tahot --validate
"""

from __future__ import annotations

import argparse
import csv
import difflib
import glob
import hashlib
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UXLC_WORDS = ROOT / "data/hebrew/uxlc-words.tsv"
DEFAULT_TAHOT_DIR = ROOT / "data/extra/tahot"
DEFAULT_OUTPUT = ROOT / "data/hebrew/strongs.tsv"
DEFAULT_REPORT = ROOT / "data/hebrew/STRONGS-REPORT.md"

# TAHOT:s bokförkortningar -> OSIS (samma som uxlc-words.tsv använder).
BOOK_MAP = {
    "Gen": "Gen", "Exo": "Exod", "Lev": "Lev", "Num": "Num", "Deu": "Deut",
    "Jos": "Josh", "Jdg": "Judg", "Rut": "Ruth", "1Sa": "1Sam", "2Sa": "2Sam",
    "1Ki": "1Kgs", "2Ki": "2Kgs", "1Ch": "1Chr", "2Ch": "2Chr", "Ezr": "Ezra",
    "Neh": "Neh", "Est": "Esth", "Job": "Job", "Psa": "Ps", "Pro": "Prov",
    "Ecc": "Eccl", "Sng": "Song", "Isa": "Isa", "Jer": "Jer", "Lam": "Lam",
    "Ezk": "Ezek", "Dan": "Dan", "Hos": "Hos", "Jol": "Joel", "Amo": "Amos",
    "Oba": "Obad", "Jon": "Jonah", "Mic": "Mic", "Nam": "Nah", "Hab": "Hab",
    "Zep": "Zeph", "Hag": "Hag", "Zec": "Zech", "Mal": "Mal",
}

WORD_RE = re.compile(
    r"^([1-3]?[A-Za-z]{2,3})\.(\d+)\.(\d+)"
    r"(?:\(([^)]*)\))?"
    r"#(\d+)=([^\t]*)\t(.*)$"
)
HEB_REF_RE = re.compile(r"(\d+)\.(\d+)[a-z]?")
STRONG_RE = re.compile(r"H(\d{3,5})[A-Za-z]?")
STRONGS_RE = re.compile(r"^\d+(,\d+)*$")
DSTRONGS_RE = re.compile(r"^H\d{4,5}[A-Za-z]?(,H\d{4,5}[A-Za-z]?)*$")
HEB_LETTERS = set("אבגדהוזחטיכלמנסעפצקרשתךםןףץ")
OUTPUT_COLUMNS = (
    "osis_book",
    "fsb_bnumber",
    "chapter",
    "verse",
    "word_index",
    "kind",
    "strongs",
    "dstrong",
    "source",
)


@dataclass(frozen=True)
class Tag:
    """Ett TAHOT-taggpar: disambigerad tagg och enkelt rotnummer."""

    dstrong: str
    root: str


@dataclass
class TahotWord:
    number: int
    text: str
    type: str
    tags: tuple[Tag, ...]


@dataclass
class UxlcWord:
    index: int
    kind: str
    text: str
    variants: dict[str, str]


@dataclass
class Assignment:
    uxlc_index: int
    tags: tuple[Tag, ...]
    source: str
    note: str = ""


@dataclass
class VerseResult:
    key: tuple[str, int, int]
    assignments: dict[int, Assignment] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    tahot_count: int = 0
    uxlc_count: int = 0


def norm_hebrew(text: str) -> str:
    """Returnera konsonanter med normaliserade slutformer.

    TAHOT använder ``/`` mellan prefix/rot/suffix och ``\\`` före punktuation
    eller markörer. ``\\־`` (maqqef) kan stå inne i ett ord, t.ex.
    Kedorlaomer i Gen 14:17, och då ska bokstäverna efter maqqef behållas.
    """
    text = text.replace("/", "")
    text = re.sub(r"\\\s*[ספ](?![א-ת])", "", text)
    text = text.replace("\\־", "")
    text = text.replace("\\", "")
    text = "".join(ch for ch in text if ch in HEB_LETTERS)
    return text.translate(
        str.maketrans({"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ"})
    )


def extract_tags(text: str) -> tuple[Tag, ...]:
    """Plocka ut TAHOT-taggar i ordning, utan dubbletter."""
    tags: list[Tag] = []
    seen: set[str] = set()
    for match in STRONG_RE.finditer(text):
        number = int(match.group(1))
        # H9xxx är STEPBibles affix-/partikeltaggar, inte lexikala rötter.
        if number >= 9000:
            continue
        dstrong = match.group(0)
        if dstrong in seen:
            continue
        seen.add(dstrong)
        tags.append(Tag(dstrong=dstrong, root=str(number)))
    return tuple(tags)


def extract_variant_text(*columns: str) -> str:
    """Hämta hebreisk text ur TAHOT:s variantkolumner.

    Används för de få qere/ketiv-rader där huvudtexten är tom. Föredra ketiv
    (K=), eftersom UXLC:s skrivna form är ketiv, och fall tillbaka på L=.
    """
    for column in columns:
        if not column:
            continue
        for marker in ("K=", "L="):
            match = re.search(
                rf"{marker}\s*[^()]*\(([^()]*)\)", column
            )
            if match:
                return match.group(1)
    for column in columns:
        if not column:
            continue
        for marker in ("K=", "L="):
            match = re.search(rf"{marker}\s*([^¦;]+)", column)
            if match:
                return match.group(1).strip()
    return ""


def parse_tahot(tahot_dir: Path) -> tuple[
    dict[tuple[str, int, int], list[TahotWord]], Counter, list[str]
]:
    """Läs TAHOT-filerna och gruppera orden per UXLC-vers."""
    verses: dict[tuple[str, int, int], dict[int, TahotWord]] = defaultdict(dict)
    stats: Counter = Counter()
    warnings: list[str] = []
    paths = sorted(glob.glob(str(tahot_dir / "*.txt")))
    if not paths:
        raise FileNotFoundError(f"inga TAHOT-filer i {tahot_dir}")

    for path in paths:
        with open(path, encoding="utf-8-sig") as handle:
            for line in handle:
                match = WORD_RE.match(line)
                if not match:
                    continue
                book_ab, chapter_s, verse_s, heb_ref, number_s, type_text, rest = (
                    match.groups()
                )
                osis = BOOK_MAP.get(book_ab)
                if osis is None:
                    warnings.append(f"okänd TAHOT-bok {book_ab!r}")
                    continue
                base_type = re.split(r"[+(]", type_text)[0]
                number = int(number_s)
                if base_type == "X":
                    stats["x_rader"] += 1
                    continue
                if base_type == "R" and number >= 1000:
                    # Återställda tillägg som inte hör till UXLC:s huvudtext.
                    stats["r_tillagg"] += 1
                    continue

                if heb_ref:
                    heb_match = HEB_REF_RE.fullmatch(heb_ref.strip())
                    if heb_match is None:
                        warnings.append(
                            f"oväntad hebreisk referens {heb_ref!r} i {book_ab}"
                        )
                        chapter, verse = int(chapter_s), int(verse_s)
                    else:
                        chapter, verse = int(heb_match.group(1)), int(heb_match.group(2))
                else:
                    chapter, verse = int(chapter_s), int(verse_s)

                key = (osis, chapter, verse)
                cols = rest.split("\t")
                text = cols[0] if cols else ""
                dstrong_text = cols[3] if len(cols) > 3 else ""
                alt_text = cols[8] if len(cols) > 8 else ""
                tag_text = dstrong_text or alt_text
                if not text.strip():
                    text = extract_variant_text(
                        cols[6] if len(cols) > 6 else "",
                        cols[7] if len(cols) > 7 else "",
                    )
                    stats["tom_huvudtext"] += 1
                tags = extract_tags(tag_text)
                if number in verses[key]:
                    warnings.append(
                        f"dubblerat ordnummer {key} #{number}; behåller första"
                    )
                    continue
                verses[key][number] = TahotWord(
                    number=number,
                    text=text,
                    type=type_text,
                    tags=tags,
                )

    result = {
        key: [words[number] for number in sorted(words)]
        for key, words in verses.items()
    }
    stats["tahot_verser"] = len(result)
    stats["tahot_ord"] = sum(len(words) for words in result.values())
    return result, stats, warnings


def load_uxlc(path: Path) -> tuple[
    dict[tuple[str, int, int], list[UxlcWord]], dict[int, int]
]:
    """Läs UXLC:s ordnivå och välj qere, annars skriven form, annars ketiv."""
    grouped: dict[tuple[str, int, int], dict[int, dict[str, str]]] = defaultdict(dict)
    book_numbers: dict[int, int] = {}
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            key = (row["osis_book"], int(row["chapter"]), int(row["verse"]))
            index = int(row["word_index"])
            grouped[key].setdefault(index, {})[row["kind"]] = row["text"]
            book_numbers[int(row["fsb_bnumber"])] = 1
    verses: dict[tuple[str, int, int], list[UxlcWord]] = {}
    for key, words in grouped.items():
        result: list[UxlcWord] = []
        for index in sorted(words):
            variants = words[index]
            kind = "q" if "q" in variants else "w" if "w" in variants else "k"
            result.append(
                UxlcWord(
                    index=index,
                    kind=kind,
                    text=variants[kind],
                    variants=variants,
                )
            )
        verses[key] = result
    return verses, book_numbers


def similarity(left: str, right: str) -> float:
    left, right = norm_hebrew(left), norm_hebrew(right)
    if left == right:
        return 1.0
    if not left or not right:
        return 0.0
    return difflib.SequenceMatcher(None, left, right, autojunk=False).ratio()


def split_tags(tags: tuple[Tag, ...]) -> tuple[tuple[Tag, ...], tuple[Tag, ...]]:
    """Dela en TAHOT-tagg på två UXLC-ord.

    Har ordet två eller fler rötter delas de i ordning. Har det bara en rot
    läggs samma tagg på båda orden, eftersom namnet/ordet sträcker sig över
    båda skrivna delarna (t.ex. עֲשָׂהאֵל).
    """
    if len(tags) >= 2:
        return (tags[:1], tags[1:])
    if len(tags) == 1:
        return (tags, tags)
    return ((), ())


def merge_tags(*groups: tuple[Tag, ...]) -> tuple[Tag, ...]:
    merged: list[Tag] = []
    seen: set[str] = set()
    for group in groups:
        for tag in group:
            if tag.dstrong in seen:
                continue
            seen.add(tag.dstrong)
            merged.append(tag)
    return tuple(merged)


def align_verse(
    key: tuple[str, int, int],
    tahot_words: list[TahotWord],
    uxlc_words: list[UxlcWord],
) -> VerseResult:
    """Matcha en TAHOT-vers mot en UXLC-vers."""
    result = VerseResult(
        key=key, tahot_count=len(tahot_words), uxlc_count=len(uxlc_words)
    )
    n, m = len(tahot_words), len(uxlc_words)

    if n == m:
        for tword, uword in zip(tahot_words, uxlc_words):
            result.assignments[uword.index] = Assignment(
                uxlc_index=uword.index,
                tags=tword.tags,
                source=f"TAHOT:{tword.type}",
            )
        return result

    if n + 1 == m:
        # Ett TAHOT-ord täcker två UXLC-ord. Hitta bästa delningspunkten.
        best_i, best_score = 0, -1.0
        for i in range(n):
            score = 0.0
            for k in range(i):
                score += similarity(tahot_words[k].text, uxlc_words[k].text)
            score += similarity(
                tahot_words[i].text,
                uxlc_words[i].text + uxlc_words[i + 1].text,
            )
            for k in range(i + 1, n):
                score += similarity(tahot_words[k].text, uxlc_words[k + 1].text)
            if score > best_score:
                best_i, best_score = i, score
        for k in range(best_i):
            tword, uword = tahot_words[k], uxlc_words[k]
            result.assignments[uword.index] = Assignment(
                uword.index, tword.tags, f"TAHOT:{tword.type}"
            )
        first, second = split_tags(tahot_words[best_i].tags)
        note = "delat ord" if len(tahot_words[best_i].tags) >= 2 else "delat ord, en rot"
        for uword, tags in zip(uxlc_words[best_i : best_i + 2], (first, second)):
            result.assignments[uword.index] = Assignment(
                uword.index, tags, f"TAHOT:{tahot_words[best_i].type}", note
            )
        for k in range(best_i + 1, n):
            tword, uword = tahot_words[k], uxlc_words[k + 1]
            result.assignments[uword.index] = Assignment(
                uword.index, tword.tags, f"TAHOT:{tword.type}"
            )
        result.notes.append(
            f"TAHOT {n} ord, UXLC {m} ord; delning vid TAHOT #{tahot_words[best_i].number}"
        )
        return result

    if n == m + 1:
        # Två TAHOT-ord motsvarar ett UXLC-ord. Hitta bästa sammanslagningen.
        best_i, best_score = 0, -1.0
        for i in range(m):
            score = 0.0
            for k in range(i):
                score += similarity(tahot_words[k].text, uxlc_words[k].text)
            score += similarity(
                tahot_words[i].text + tahot_words[i + 1].text,
                uxlc_words[i].text,
            )
            for k in range(i + 2, n):
                score += similarity(tahot_words[k].text, uxlc_words[k - 1].text)
            if score > best_score:
                best_i, best_score = i, score
        for k in range(best_i):
            tword, uword = tahot_words[k], uxlc_words[k]
            result.assignments[uword.index] = Assignment(
                uword.index, tword.tags, f"TAHOT:{tword.type}"
            )
        merged = merge_tags(tahot_words[best_i].tags, tahot_words[best_i + 1].tags)
        uword = uxlc_words[best_i]
        result.assignments[uword.index] = Assignment(
            uword.index,
            merged,
            f"TAHOT:{tahot_words[best_i].type}+{tahot_words[best_i + 1].type}",
            "sammanfogat ord",
        )
        for k in range(best_i + 2, n):
            tword, uword = tahot_words[k], uxlc_words[k - 1]
            result.assignments[uword.index] = Assignment(
                uword.index, tword.tags, f"TAHOT:{tword.type}"
            )
        result.notes.append(
            f"TAHOT {n} ord, UXLC {m} ord; sammanslagning vid TAHOT "
            f"#{tahot_words[best_i].number}+#{tahot_words[best_i + 1].number}"
        )
        return result

    # Fallback: matcha så långt det går och flagga resten.
    result.notes.append(f"ordantal skiljer mer än 1 (TAHOT {n}, UXLC {m})")
    for tword, uword in zip(tahot_words, uxlc_words):
        result.assignments[uword.index] = Assignment(
            uword.index, tword.tags, f"TAHOT:{tword.type}", "osäker matchning"
        )
    return result


def assignment_row(
    key: tuple[str, int, int],
    uword: UxlcWord,
    assignment: Assignment | None,
) -> tuple[object, ...]:
    osis, chapter, verse = key
    if assignment is None:
        return (osis, None, chapter, verse, uword.index, uword.kind, "", "", "unmapped")
    roots = [tag.root for tag in assignment.tags]
    dstrongs = [tag.dstrong for tag in assignment.tags]
    strongs = ",".join(roots) if roots else ""
    dstrong = ",".join(dstrongs) if dstrongs else ""
    return (
        osis,
        None,
        chapter,
        verse,
        uword.index,
        uword.kind,
        strongs,
        dstrong,
        assignment.source,
    )


def write_tsv(path: Path, rows: list[tuple[object, ...]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(OUTPUT_COLUMNS)
        writer.writerows(rows)


def validate_rows(
    rows: list[tuple[object, ...]],
    uxlc: dict[tuple[str, int, int], list[UxlcWord]],
) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    seen: set[tuple[object, ...]] = set()
    expected = sum(len(words) for words in uxlc.values())
    if len(rows) != expected:
        errors.append(f"radantal {len(rows)} != UXLC-ord {expected}")

    for row in rows:
        osis, _bnumber, chapter, verse, index, kind, strongs, dstrong, source = row
        key = (osis, int(chapter), int(verse), int(index))
        if key in seen:
            errors.append(f"dubblerad rad {key}")
        seen.add(key)
        if strongs and not STRONGS_RE.match(str(strongs)):
            errors.append(f"{key}: ogiltigt strongs {strongs!r}")
        if strongs:
            for number in str(strongs).split(","):
                if not (1 <= int(number) <= 8674):
                    errors.append(f"{key}: Strong-nummer utanför 1–8674: {number}")
        if dstrong and not DSTRONGS_RE.match(str(dstrong)):
            errors.append(f"{key}: ogiltigt dstrong {dstrong!r}")
        if strongs and not dstrong:
            warnings.append(f"{key}: strongs utan dstrong")
        if dstrong and not strongs:
            warnings.append(f"{key}: dstrong utan strongs")
        if dstrong and strongs:
            d_numbers = [int(m.group(1)) for m in STRONG_RE.finditer(str(dstrong))]
            s_numbers = [int(n) for n in str(strongs).split(",")]
            if d_numbers != s_numbers:
                errors.append(f"{key}: strongs {strongs} matchar inte dstrong {dstrong}")
    return errors, warnings


def validate_tahot_coverage(
    tahot: dict[tuple[str, int, int], list[TahotWord]],
    rows: list[tuple[object, ...]],
) -> list[str]:
    """Kontrollera att varje vers har samma uppsättning rötter som TAHOT."""
    errors: list[str] = []
    output_roots: dict[tuple[str, int, int], set[str]] = defaultdict(set)
    for row in rows:
        if row[6]:
            key = (str(row[0]), int(row[2]), int(row[3]))
            output_roots[key].update(str(row[6]).split(","))
    for key, words in tahot.items():
        expected = {tag.root for word in words for tag in word.tags}
        actual = output_roots.get(key, set())
        if expected != actual:
            errors.append(
                f"{key[0]} {key[1]}:{key[2]}: TAHOT-rötter {sorted(expected)} "
                f"matchar inte utdata {sorted(actual)}"
            )
    return errors


def _without(text: str, letters: str) -> str:
    return "".join(ch for ch in text if ch not in letters)


def text_differences(
    tahot: dict[tuple[str, int, int], list[TahotWord]],
    uxlc: dict[tuple[str, int, int], list[UxlcWord]],
) -> tuple[
    list[tuple[str, int, int]],
    list[tuple[str, int, int]],
    list[tuple[str, int, int]],
]:
    """Jämför versernas konsonanttext och dela upp avvikelserna."""
    vav_yod: list[tuple[str, int, int]] = []
    other_spelling: list[tuple[str, int, int]] = []
    review: list[tuple[str, int, int]] = []
    for key in sorted(uxlc):
        twords = tahot.get(key)
        if not twords:
            continue
        left = "".join(norm_hebrew(word.text) for word in twords)
        right = "".join(norm_hebrew(word.text) for word in uxlc[key])
        if left == right:
            continue
        if _without(left, "וי") == _without(right, "וי"):
            vav_yod.append(key)
        elif _without(left, "ויהא") == _without(right, "ויהא"):
            other_spelling.append(key)
        else:
            review.append(key)
    return vav_yod, other_spelling, review


def build_report(
    stats: Counter,
    results: dict[tuple[str, int, int], VerseResult],
    rows: list[tuple[object, ...]],
    errors: list[str],
    warnings: list[str],
    parse_warnings: list[str],
    uxlc_count: int,
    spelling_diffs: list[tuple[str, int, int]],
    other_spelling_diffs: list[tuple[str, int, int]],
    review_diffs: list[tuple[str, int, int]],
    multi_root_tahot: int,
    source_hashes: dict[str, str],
) -> str:
    lines: list[str] = [
        "# Strong-nummer i GT – importrapport",
        "",
        "Genererad av `scripts/import_strongs.py` från STEPBible TAHOT (CC BY 4.0).",
        "",
        "## Sammanfattning",
        "",
        f"- TAHOT-verser: {stats['tahot_verser']}",
        f"- TAHOT-ord: {stats['tahot_ord']}",
        f"- UXLC-ord: {uxlc_count}",
        f"- Rader i `strongs.tsv`: {len(rows)}",
        f"- Rader med lexikalt Strong-nummer: {sum(1 for row in rows if row[6])}",
        f"- Rader utan lexikalt nummer (grammatiska partiklar): "
        f"{sum(1 for row in rows if not row[6] and row[8] != 'unmapped')}",
        f"- Omappade UXLC-ord: {sum(1 for row in rows if row[8] == 'unmapped')}",
        f"- TAHOT-ord med flera rötter: {multi_root_tahot}",
        f"- Rader med flera rötter: {sum(1 for row in rows if ',' in str(row[6]))} "
        "(övriga flerrotsord delas över två UXLC-ord)",
        f"- Delade/sammanslagna verser: "
        f"{sum(1 for result in results.values() if result.notes)}",
        f"- Textavvikelser, endast ו/י-stavning: {len(spelling_diffs)}",
        f"- Textavvikelser, annan stavning (א/ה m.m.): {len(other_spelling_diffs)}",
        f"- Textavvikelser att granska: {len(review_diffs)}",
        "",
        "## Kontroll",
        "",
    ]
    if errors:
        lines.append(f"**Fel:** {len(errors)}")
        lines.extend(f"- {error}" for error in errors[:50])
    else:
        lines.append("Inga fel hittades.")
        lines.append(
            "- Varje TAHOT-vers har samma uppsättning rötter i utdata."
        )
    if warnings:
        lines.append("")
        lines.append(f"**Varningar:** {len(warnings)}")
        lines.extend(f"- {warning}" for warning in warnings[:50])
    if parse_warnings:
        lines.append("")
        lines.append(f"**TAHOT-varningar:** {len(parse_warnings)}")
        lines.extend(f"- {warning}" for warning in parse_warnings[:50])

    lines.extend(["", "## Verser med delning eller sammanslagning", ""])
    for key in sorted(results):
        result = results[key]
        if not result.notes:
            continue
        lines.append(f"- {key[0]} {key[1]}:{key[2]}: {'; '.join(result.notes)}")

    lines.extend(["", "## Textavvikelser som endast är ו/י-stavning", ""])
    if not spelling_diffs:
        lines.append("Inga.")
    else:
        lines.append(
            "Dessa verser skiljer sig åt i plene/defektiv stavning med ו/י. "
            "Strong-matchningen påverkas normalt inte."
        )
        for key in spelling_diffs:
            lines.append(f"- {key[0]} {key[1]}:{key[2]}")

    lines.extend(["", "## Textavvikelser som är annan stavning", ""])
    if not other_spelling_diffs:
        lines.append("Inga.")
    else:
        lines.append(
            "Dessa verser skiljer sig åt i annan stavning, oftast א/ה eller "
            "arameiska former. Strong-matchningen påverkas normalt inte."
        )
        for key in other_spelling_diffs:
            lines.append(f"- {key[0]} {key[1]}:{key[2]}")

    lines.extend(["", "## Textavvikelser att granska", ""])
    if not review_diffs:
        lines.append("Inga.")
    else:
        lines.append(
            "Dessa verser har en större textavvikelse mellan TAHOT och UXLC, "
            "oftast kända qere/ketiv-fall. Kontrollera Strong-matchningen "
            "manuellt vid behov."
        )
        for key in review_diffs:
            lines.append(f"- {key[0]} {key[1]}:{key[2]}")

    lines.extend(["", "## Omappade UXLC-ord", ""])
    unmapped = [row for row in rows if row[8] == "unmapped"]
    if not unmapped:
        lines.append("Inga.")
    else:
        current = None
        for row in unmapped:
            key = (row[0], row[2], row[3])
            if key != current:
                lines.append(f"- {key[0]} {key[1]}:{key[2]}")
                current = key
            lines.append(f"  - ord {row[4]} ({row[5]})")

    lines.extend(["", "## TAHOT-källfiler", ""])
    if not source_hashes:
        lines.append("Inga källfiler hittades.")
    else:
        for name, digest in source_hashes.items():
            lines.append(f"- `{name}`: `{digest}`")

    lines.extend(["", "## Källor", ""])
    lines.append(
        "TAHOT: Translators Amalgamated Hebrew OT, STEPBible.org/Tyndale House, "
        "CC BY 4.0. Källa: https://STEPBible.github.io/STEPBible-Data/"
    )
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Importera Strong-nummer från STEPBible TAHOT till UXLC."
    )
    parser.add_argument(
        "--tahot-dir",
        type=Path,
        default=DEFAULT_TAHOT_DIR,
        help=f"katalog med TAHOT-filer (standard: {DEFAULT_TAHOT_DIR})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"utdatafil (standard: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=DEFAULT_REPORT,
        help=f"rapportfil (standard: {DEFAULT_REPORT})",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="validera den genererade filen och avsluta med status 1 vid fel",
    )
    parser.add_argument(
        "--no-write",
        action="store_true",
        help="analysera utan att skriva filerna",
    )
    args = parser.parse_args()

    tahot, stats, parse_warnings = parse_tahot(args.tahot_dir)
    source_hashes = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(args.tahot_dir.glob("*.txt"))
    }
    uxlc, _book_numbers = load_uxlc(UXLC_WORDS)

    results: dict[tuple[str, int, int], VerseResult] = {}
    rows: list[tuple[object, ...]] = []

    for key in sorted(uxlc):
        uwords = uxlc[key]
        twords = tahot.get(key)
        if twords is None:
            result = VerseResult(key=key, uxlc_count=len(uwords))
            result.notes.append("saknas i TAHOT")
        else:
            result = align_verse(key, twords, uwords)
        results[key] = result
        for uword in uwords:
            row = assignment_row(key, uword, result.assignments.get(uword.index))
            rows.append(row)

    # Fyll i fsb_bnumber från UXLC.
    bnumber_by_book: dict[str, int] = {}
    with open(UXLC_WORDS, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            bnumber_by_book.setdefault(row["osis_book"], int(row["fsb_bnumber"]))
    rows = [
        (row[0], bnumber_by_book.get(str(row[0])), *row[2:])
        for row in rows
    ]
    rows.sort(key=lambda row: (row[1], int(row[2]), int(row[3]), int(row[4])))

    spelling_diffs, other_spelling_diffs, review_diffs = text_differences(tahot, uxlc)
    multi_root_tahot = sum(
        1
        for words in tahot.values()
        for word in words
        if len(word.tags) > 1
    )
    errors, warnings = validate_rows(rows, uxlc)
    errors.extend(validate_tahot_coverage(tahot, rows))
    report = build_report(
        stats,
        results,
        rows,
        errors,
        warnings,
        parse_warnings,
        sum(len(words) for words in uxlc.values()),
        spelling_diffs,
        other_spelling_diffs,
        review_diffs,
        multi_root_tahot,
        source_hashes,
    )

    if not args.no_write:
        if errors:
            print("Fel hittades; strongs.tsv skrivs inte.")
        else:
            write_tsv(args.output, rows)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(report, encoding="utf-8")

    print(f"TAHOT: {stats['tahot_verser']} verser, {stats['tahot_ord']} ord")
    print(f"UXLC: {len(uxlc)} verser, {sum(len(words) for words in uxlc.values())} ord")
    print(
        f"Strong-rader: {len(rows)} "
        f"({sum(1 for row in rows if row[6])} med lexikalt nummer, "
        f"{sum(1 for row in rows if row[8] == 'unmapped')} omappade)"
    )
    print(f"Fel: {len(errors)}  Varningar: {len(warnings)}")
    if errors:
        for error in errors[:20]:
            print(f"  - {error}")
    if not args.no_write:
        print(f"Skrev {args.output}")
        print(f"Skrev {args.report}")
    if args.validate and errors:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
