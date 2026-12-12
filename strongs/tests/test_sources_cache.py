#!/usr/bin/env python3
"""Tests for the on-disk cache in ``sources.py``.

The tests build tiny source files in a temporary directory and point the module
constants at them, so they never read or write the real ``strongs/build/cache``.
"""

from __future__ import annotations

import os
import pickle
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import sources  # noqa: E402

FSB_XML = """<?xml version="1.0" encoding="utf-8"?>
<XMLBIBLE>
 <BIBLEBOOK bnumber="40" bname="Matthäus" bsname="Matteus">
  <CHAPTER cnumber="1">
   <VERS vnumber="1">Boken om Jesus</VERS>
  </CHAPTER>
 </BIBLEBOOK>
</XMLBIBLE>
"""

GREEK_MORPH_TSV = (
    "BCV\ttext\tfunc_morph\tform_morph\tstrongs\tlemma\tnormalized\n"
    "Matt 1:1\tΒίβλος\tN-NSF\tN-NSF\t976\tβίβλος\tΒίβλος\n"
    "Matt 1:1\tἸησοῦς\tN-NSM\tN-NSM\t2424\tἸησοῦς\tἸησοῦς\n"
)

GREEK_MAPPING_TSV = (
    "book\tfsb_chapter\tfsb_verse\tgreek_chapter\tgreek_verse\trelation\tnote\n"
    "40\t1\t1\t1\t1\tone_to_one\t\n"
)

HEBREW_MAPPING_TSV = (
    "book\tfsb_chapter\tfsb_verse\tuxlc_chapter\tuxlc_verse\trelation\tnote\n"
)

HEBREW_WORDS_TSV = "osis_book\tchapter\tverse\tword_index\tkind\ttext\n"

HEBREW_STRONGS_TSV = (
    "fsb_bnumber\tchapter\tverse\tword_index\tosis_book\tkind\tstrongs\tdstrong\n"
)


class SourceCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name)
        self.cache_dir = self.root / "cache"

        data = self.root / "data"
        (data / "bibles").mkdir(parents=True)
        (data / "greek").mkdir()
        (data / "hebrew").mkdir()

        self.fsb_path = data / "bibles" / "FSB.xml"
        self.fsb_path.write_text(FSB_XML, encoding="utf-8")
        self.greek_morph_path = data / "greek" / "nestle1904-morph.tsv"
        self.greek_morph_path.write_text(GREEK_MORPH_TSV, encoding="utf-8")
        self.greek_mapping_path = data / "greek" / "nestle_to_fsb.tsv"
        self.greek_mapping_path.write_text(GREEK_MAPPING_TSV, encoding="utf-8")
        self.greek_book_map_path = data / "greek" / "osis_to_fsb.json"
        self.greek_book_map_path.write_text('{"Matt": 40}', encoding="utf-8")
        self.hebrew_mapping_path = data / "hebrew" / "uxlc_to_fsb.tsv"
        self.hebrew_mapping_path.write_text(HEBREW_MAPPING_TSV, encoding="utf-8")
        self.hebrew_words_path = data / "hebrew" / "uxlc-words.tsv"
        self.hebrew_words_path.write_text(HEBREW_WORDS_TSV, encoding="utf-8")
        self.hebrew_strongs_path = data / "hebrew" / "strongs.tsv"
        self.hebrew_strongs_path.write_text(HEBREW_STRONGS_TSV, encoding="utf-8")
        self.hebrew_book_map_path = data / "hebrew" / "osis_to_fsb.json"
        self.hebrew_book_map_path.write_text("{}", encoding="utf-8")

        self.addCleanup(self._clear_caches)
        self._clear_caches()

        self._env = mock.patch.dict(
            os.environ,
            {
                "STRONGS_CACHE_DIR": str(self.cache_dir),
                "STRONGS_NO_CACHE": "",
            },
        )
        self._env.start()
        self.addCleanup(self._env.stop)

        for attribute, value in {
            "FSB_PATH": self.fsb_path,
            "GREEK_MORPH_PATH": self.greek_morph_path,
            "GREEK_MAPPING_PATH": self.greek_mapping_path,
            "GREEK_BOOK_MAP_PATH": self.greek_book_map_path,
            "HEBREW_MAPPING_PATH": self.hebrew_mapping_path,
            "HEBREW_WORDS_PATH": self.hebrew_words_path,
            "HEBREW_STRONGS_PATH": self.hebrew_strongs_path,
            "HEBREW_BOOK_MAP_PATH": self.hebrew_book_map_path,
        }.items():
            patcher = mock.patch.object(sources, attribute, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def _clear_caches() -> None:
        for name in (
            "load_fsb",
            "load_greek_mapping",
            "load_greek_morph",
            "load_hebrew_mapping",
            "load_hebrew_strongs",
            "load_hebrew_words",
            "load_osis_maps",
        ):
            getattr(sources, name).cache_clear()

    def _cache_files(self, name: str) -> list[Path]:
        return sorted(self.cache_dir.glob(f"{name}-*.pkl"))

    def test_default_cache_directory_is_strongs_build_cache(self) -> None:
        with mock.patch.dict(
            os.environ, {"STRONGS_CACHE_DIR": "", "STRONGS_NO_CACHE": ""}
        ):
            directory = sources._cache_directory()

        self.assertEqual(
            directory, sources.ROOT / "strongs" / "build" / "cache"
        )

    def test_cache_hit_returns_identical_fsb_data(self) -> None:
        first = sources.load_fsb()
        [cache_file] = self._cache_files("fsb")

        sources.load_fsb.cache_clear()
        with mock.patch.object(
            sources, "_parse_fsb", side_effect=AssertionError("cache miss")
        ):
            second = sources.load_fsb()

        self.assertEqual(second, first)
        self.assertEqual(second.verse_text(40, 1, 1), "Boken om Jesus")
        self.assertRegex(cache_file.name, r"^fsb-[0-9a-f]{16}\.pkl$")

        with cache_file.open("rb") as handle:
            payload = pickle.load(handle)
        self.assertEqual(payload["version"], sources.CACHE_FORMAT_VERSION)
        self.assertEqual(payload["digest"], cache_file.stem.split("-", 1)[1])
        self.assertEqual(payload["files"][0][0], str(self.fsb_path.resolve()))
        self.assertEqual(payload["files"][0][1], self.fsb_path.stat().st_mtime_ns)
        self.assertEqual(payload["files"][0][2], self.fsb_path.stat().st_size)

    def test_cache_hit_returns_identical_greek_morph(self) -> None:
        first = sources.load_greek_morph()

        sources.load_greek_morph.cache_clear()
        with mock.patch.object(
            sources, "_parse_greek_morph", side_effect=AssertionError("cache miss")
        ):
            second = sources.load_greek_morph()

        self.assertEqual(second, first)
        self.assertEqual(
            [word.form for word in second[(40, 1, 1)]],
            ["Βίβλος", "Ἰησοῦς"],
        )
        self.assertEqual(len(self._cache_files("greek-morph")), 1)

    def test_changed_mtime_creates_new_key_and_ignores_old_cache(self) -> None:
        sources.load_fsb()
        [old_cache] = self._cache_files("fsb")

        sources.load_fsb.cache_clear()
        stat = self.fsb_path.stat()
        os.utime(
            self.fsb_path,
            ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000),
        )

        sentinel = {"generation": "after-mtime-change"}
        with mock.patch.object(
            sources, "_parse_fsb", return_value=sentinel
        ) as parse:
            result = sources.load_fsb()

        self.assertEqual(result, sentinel)
        self.assertEqual(parse.call_count, 1)
        new_caches = self._cache_files("fsb")
        self.assertEqual(len(new_caches), 2)
        self.assertIn(old_cache, new_caches)
        self.assertEqual(len(set(new_caches) - {old_cache}), 1)

    def test_changed_size_creates_new_key_and_uses_new_data(self) -> None:
        sources.load_fsb()
        [old_cache] = self._cache_files("fsb")

        sources.load_fsb.cache_clear()
        stat = self.fsb_path.stat()
        self.fsb_path.write_text(
            FSB_XML.replace("Boken om Jesus", "Boken om Jesus Kristus"),
            encoding="utf-8",
        )
        # Keep mtime identical so only the size part of the key changes.
        os.utime(self.fsb_path, ns=(stat.st_atime_ns, stat.st_mtime_ns))

        result = sources.load_fsb()

        self.assertEqual(result.verse_text(40, 1, 1), "Boken om Jesus Kristus")
        new_caches = self._cache_files("fsb")
        self.assertEqual(len(new_caches), 2)
        self.assertIn(old_cache, new_caches)
        self.assertEqual(len(set(new_caches) - {old_cache}), 1)

    def test_corrupt_cache_falls_back_and_is_rewritten(self) -> None:
        expected = sources.load_fsb()
        [cache_file] = self._cache_files("fsb")
        cache_file.write_bytes(b"this is not a pickle")

        sources.load_fsb.cache_clear()
        result = sources.load_fsb()

        self.assertEqual(result, expected)
        with cache_file.open("rb") as handle:
            payload = pickle.load(handle)
        self.assertEqual(payload["version"], sources.CACHE_FORMAT_VERSION)
        self.assertEqual(payload["data"], expected)

    def test_disabled_cache_parses_without_writing(self) -> None:
        with mock.patch.dict(os.environ, {"STRONGS_NO_CACHE": "1"}):
            sources.load_fsb.cache_clear()
            result = sources.load_fsb()

        self.assertEqual(result.verse_text(40, 1, 1), "Boken om Jesus")
        self.assertFalse(self.cache_dir.exists())

    def test_missing_input_file_is_not_cached(self) -> None:
        missing_greek = self.root / "missing-greek.json"
        missing_hebrew = self.root / "missing-hebrew.json"
        with mock.patch.object(sources, "GREEK_BOOK_MAP_PATH", missing_greek):
            with mock.patch.object(
                sources, "HEBREW_BOOK_MAP_PATH", missing_hebrew
            ):
                sources.load_osis_maps.cache_clear()
                self.assertEqual(sources.load_osis_maps(), {})

        self.assertEqual(self._cache_files("osis-maps"), [])

    def test_unusable_cache_directory_never_fails(self) -> None:
        blocker = self.root / "not-a-directory"
        blocker.write_text("x", encoding="utf-8")
        with mock.patch.dict(
            os.environ, {"STRONGS_CACHE_DIR": str(blocker / "cache")}
        ):
            sources.load_fsb.cache_clear()
            result = sources.load_fsb()

        self.assertEqual(result.verse_text(40, 1, 1), "Boken om Jesus")
        self.assertFalse((blocker / "cache").exists())


if __name__ == "__main__":
    unittest.main()
