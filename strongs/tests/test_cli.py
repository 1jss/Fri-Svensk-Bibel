#!/usr/bin/env python3
"""CLI-tester för batchlänkning, synk och automatiskt mappningsindex."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

import model  # noqa: E402
import sources  # noqa: E402
import strongs  # noqa: E402


class CliTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._directory.name) / "data"
        self.data_dir.mkdir()
        code, _out, err = self.run_cli(
            "init", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        self.nt_path = self.data_dir / "refs" / "nt.tsv"

    def tearDown(self) -> None:
        self._directory.cleanup()

    def run_cli(self, *arguments: object) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        argv = [str(argument) for argument in arguments]
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(
            stderr
        ):
            code = strongs.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def snapshot(self, path: Path | None = None) -> str:
        target = path or self.nt_path
        return target.read_text(encoding="utf-8")

    def target_rows(self) -> list[model.Reference]:
        return [
            ref
            for ref in model.load_refs(self.nt_path)
            if ref.has_target
        ]

    def rows_by_src(self) -> dict[str, model.Reference]:
        return {
            ref.src: ref for ref in model.load_refs(self.nt_path)
        }

    def configure_rows(
        self,
        config: dict[str, tuple[str, int | None, int | None, str]],
    ) -> None:
        """Set status/span for the given source ids in one write."""
        refs = model.load_refs(self.nt_path)
        for ref in refs:
            if ref.src not in config:
                continue
            status, offset, length, text = config[ref.src]
            ref.status = status
            ref.offset = offset
            ref.length = length
            ref.text = text
        model.write_refs(self.nt_path, refs)


class BatchLinkTests(CliTestCase):
    def test_batch_link_writes_all_rows_and_syncs_once(self) -> None:
        items = [
            {"src": "G:40:1:1:1", "text": "boken"},
            {"src": "G:40:1:1:2", "text": "släkttavlan"},
            {"src": "G:40:1:1:3", "text": "Jesus"},
            {"src": "G:40:1:1:4", "text": "Kristus"},
            {"src": "G:40:1:1:5", "text": "son", "offset": 57, "length": 3},
        ]
        calls: list[tuple] = []
        original = strongs.sync_patterns_across_bible

        def fake_sync(*args, **kwargs):
            calls.append((args, kwargs))
            return 0, []

        strongs.sync_patterns_across_bible = fake_sync
        try:
            code, out, err = self.run_cli(
                "link",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--items",
                json.dumps(items, ensure_ascii=False),
                "--sync",
            )
        finally:
            strongs.sync_patterns_across_bible = original

        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 1, "synken ska köras exakt en gång")
        rows = self.target_rows()
        self.assertEqual(len(rows), len(items))
        self.assertIn("Matt 1:1: 5 länkar (5 källord", out)
        by_src = {ref.src: ref for ref in rows}
        self.assertEqual(by_src["G:40:1:1:3"].text, "Jesus")
        self.assertEqual(
            (by_src["G:40:1:1:5"].offset, by_src["G:40:1:1:5"].length),
            (57, 3),
        )

    def test_dry_run_leaves_files_unchanged(self) -> None:
        before = self.snapshot()
        items = [
            {"src": "G:40:1:1:3", "text": "Jesus"},
            {"src": "G:40:1:1:4", "text": "Kristus"},
        ]
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(items, ensure_ascii=False),
            "--dry-run",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("Torrkörning", out)
        self.assertIn("Matt 1:1: 2 länkar", out)

    def test_invalid_src_makes_batch_atomic(self) -> None:
        items = [
            {"src": "G:40:1:1:3", "text": "Jesus"},
            {"src": "G:40:1:1:99", "text": "Kristus"},
        ]
        before = self.snapshot()
        calls: list[tuple] = []
        original = strongs.sync_patterns_across_bible

        def fake_sync(*args, **kwargs):
            calls.append((args, kwargs))
            return 0, []

        strongs.sync_patterns_across_bible = fake_sync
        try:
            code, _out, err = self.run_cli(
                "link",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--items",
                json.dumps(items, ensure_ascii=False),
            )
        finally:
            strongs.sync_patterns_across_bible = original

        self.assertNotEqual(code, 0)
        self.assertIn("G:40:1:1:99", err)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(calls, [])

    def test_default_writes_rows_without_global_sync(self) -> None:
        calls: list[tuple] = []
        original = strongs.sync_patterns_across_bible

        def fake_sync(*args, **kwargs):
            calls.append((args, kwargs))
            return 0, []

        strongs.sync_patterns_across_bible = fake_sync
        try:
            code, out, err = self.run_cli(
                "link",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--items",
                json.dumps(
                    [{"src": "G:40:1:1:3", "text": "Jesus"}]
                ),
            )
        finally:
            strongs.sync_patterns_across_bible = original

        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.target_rows()), 1)
        self.assertEqual(calls, [])
        self.assertNotIn("Synkade", out)
        self.assertIn("Ingen synk körd", out)
        self.assertIn('sync --ref "Matt 1:1"', out)

    def test_items_conflict_with_single_word_flags(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:3",
            "--items",
            "[]",
        )
        self.assertNotEqual(code, 0)
        self.assertIn("--items kan inte kombineras", err)


class MultiSpanBatchTests(CliTestCase):
    def _word_span(self, index: int) -> tuple[int, int, str]:
        verse_text = sources.load_fsb().verse_text(40, 1, 1)
        start, end = model.target_word_spans(verse_text)[index]
        return start, end - start, verse_text[start:end]

    def _items(self) -> list[dict[str, object]]:
        offset, length, text = self._word_span(2)  # "boken"
        add_offset, add_length, add_text = self._word_span(6)  # "Jesus"
        src = "G:40:1:1:1"
        return [
            {
                "src": src,
                "offset": offset,
                "length": length,
                "text": text,
            },
            {
                "src": src,
                "add": True,
                "offset": add_offset,
                "length": add_length,
                "text": add_text,
            },
        ]

    def test_plan_object_adds_extra_span_for_same_src(self) -> None:
        plan = {
            "ref": "Matt 1:1",
            "items": self._items(),
            "done": [],
            "swedish": {},
        }
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(plan, ensure_ascii=False),
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Matt 1:1: 2 länkar (1 källord", out)
        rows = [
            ref
            for ref in model.load_refs(self.nt_path)
            if ref.src == "G:40:1:1:1" and ref.has_target
        ]
        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row.text for row in rows}, {"boken", "Jesus"}
        )

    def test_dry_run_counts_extra_span_without_writing(self) -> None:
        before = self.snapshot()
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(self._items(), ensure_ascii=False),
            "--dry-run",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)
        self.assertIn(
            "Torrkörning: Matt 1:1: 2 länkar (1 källord, 0 delade spann)",
            out,
        )

    def test_second_post_without_add_errors_and_writes_nothing(self) -> None:
        items = self._items()
        del items[1]["add"]
        before = self.snapshot()
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(items, ensure_ascii=False),
        )
        self.assertNotEqual(code, 0)
        self.assertIn(
            'post 2: G:40:1:1:1 finns redan i versen; sätt "add": true',
            err,
        )
        self.assertEqual(self.snapshot(), before)

    def test_identical_duplicate_span_errors(self) -> None:
        items = self._items()
        items[1]["offset"] = items[0]["offset"]
        items[1]["length"] = items[0]["length"]
        items[1]["text"] = items[0]["text"]
        before = self.snapshot()
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(items, ensure_ascii=False),
        )
        self.assertNotEqual(code, 0)
        self.assertIn("en identisk referens finns redan", err)
        self.assertEqual(self.snapshot(), before)

    def test_first_post_with_add_appends_to_existing_rows(self) -> None:
        offset, length, text = self._word_span(2)  # "boken"
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:1",
            "--offset",
            offset,
            "--length",
            length,
            "--text",
            text,
        )
        self.assertEqual(code, 0, err)

        add_offset, add_length, add_text = self._word_span(6)  # "Jesus"
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--items",
            json.dumps(
                [
                    {
                        "src": "G:40:1:1:1",
                        "add": True,
                        "offset": add_offset,
                        "length": add_length,
                        "text": add_text,
                    }
                ],
                ensure_ascii=False,
            ),
        )
        self.assertEqual(code, 0, err)
        rows = [
            ref
            for ref in model.load_refs(self.nt_path)
            if ref.src == "G:40:1:1:1" and ref.has_target
        ]
        self.assertEqual({row.text for row in rows}, {"boken", "Jesus"})


class OccurrenceTests(CliTestCase):
    def test_occurrence_selects_requested_match(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:5",
            "--text",
            "son",
            "--occurrence",
            "2",
        )
        self.assertEqual(code, 0, err)
        rows = {ref.src: ref for ref in self.target_rows()}
        self.assertEqual(rows["G:40:1:1:5"].offset, 74)
        self.assertEqual(rows["G:40:1:1:5"].length, 3)

        before = self.snapshot()
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:5",
            "--text",
            "son",
            "--occurrence",
            "3",
        )
        self.assertNotEqual(code, 0)
        self.assertIn("ligger utanför", err)
        self.assertEqual(self.snapshot(), before)

    def test_occurrence_requires_text_and_rejects_offset(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:5",
            "--text",
            "son",
            "--offset",
            "57",
            "--length",
            "3",
            "--occurrence",
            "1",
        )
        self.assertNotEqual(code, 0)
        self.assertIn("kan inte kombineras", err)


class SyncCommandTests(CliTestCase):
    def test_sync_dry_run_writes_nothing(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:3",
            "--text",
            "Jesus",
        )
        self.assertEqual(code, 0, err)
        before = self.snapshot()
        code, out, err = self.run_cli(
            "sync",
            "--ref",
            "Matt 1",
            "--data-dir",
            self.data_dir,
            "--dry-run",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("Torrkörning", out)

    def test_sync_json_reports_counts(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:3",
            "--text",
            "Jesus",
        )
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli(
            "sync",
            "--ref",
            "Matt 1",
            "--data-dir",
            self.data_dir,
            "--dry-run",
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        data = payload["data"]
        self.assertIn("syncedSuggestions", data)
        self.assertIn("changedVerses", data)
        self.assertTrue(data["dryRun"])
        self.assertGreaterEqual(data["patterns"], 1)

    def test_sync_requires_scope(self) -> None:
        code, _out, err = self.run_cli(
            "sync", "--data-dir", self.data_dir, "--dry-run"
        )
        self.assertNotEqual(code, 0)
        self.assertIn("ange --ref, --testament eller --all", err)

    def test_reset_suggested_requires_scope(self) -> None:
        code, _out, err = self.run_cli(
            "sync",
            "--reset-suggested",
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("ange --ref, --testament eller --all", err)

    def test_sync_all_scopes_whole_bible(self) -> None:
        code, out, err = self.run_cli(
            "sync",
            "--all",
            "--dry-run",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["ref"], "hela bibeln")
        self.assertGreater(data["scopeVerses"], 10000)

    def test_sync_ref_accepts_range(self) -> None:
        code, out, err = self.run_cli(
            "sync",
            "--ref",
            "Matt 1:9-12",
            "--dry-run",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["ref"], "Matt 1:9-12")
        self.assertEqual(data["scopeVerses"], 4)

    def test_sync_testament_is_a_scope(self) -> None:
        code, out, err = self.run_cli(
            "sync",
            "--testament",
            "nt",
            "--dry-run",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["ref"], "NT")
        self.assertGreater(data["scopeVerses"], 1000)


class ViewIndexTests(CliTestCase):
    def _link_one(self) -> None:
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
            "--src",
            "G:40:1:1:3",
            "--text",
            "Jesus",
        )
        self.assertEqual(code, 0, err)

    def test_view_builds_missing_index(self) -> None:
        self._link_one()
        index_path = self.data_dir / "mapping-index.tsv"
        self.assertFalse(index_path.exists())
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Byggde mappningsindex automatiskt", out)
        self.assertTrue(index_path.exists())
        entries = model.load_mapping_index(index_path)
        self.assertGreaterEqual(len(entries), 1)
        self.assertIn("Jesus", {entry.target for entry in entries})

    def test_view_rebuilds_legacy_index(self) -> None:
        self._link_one()
        index_path = self.data_dir / "mapping-index.tsv"
        index_path.write_text(
            "testament\tstrongs_root\tlemma\ttarget\tcount\texamples\n"
            "G\t2424\tἸησοῦς\tJesus\t1\tG:40:1:1:3\n",
            encoding="utf-8",
        )
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Byggde mappningsindex automatiskt", out)
        header = index_path.read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(tuple(header.split("\t")), model.INDEX_COLUMNS)

    def test_view_reports_empty_index_without_rebuilding_forever(self) -> None:
        entries: list[model.IndexEntry] = []
        model.write_mapping_index(
            self.data_dir / "mapping-index.tsv", entries
        )
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:1",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Mappningsindex är tomt", out)


class ResetSuggestedTests(CliTestCase):
    def _setup_rows(self) -> None:
        self.configure_rows(
            {
                # Ett riktigt mönster: Jesus -> "Jesus".
                "G:40:1:1:3": ("draft", 35, 5, "Jesus"),
                # Ett falskt förslag som saknar mönster.
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                # Ett förslag som mönstret kan återskapa.
                "G:40:1:16:12": ("suggested", 50, 5, "Jesus"),
            }
        )

    def test_reset_suggested_dry_run_writes_nothing(self) -> None:
        self._setup_rows()
        before = self.snapshot()
        code, out, err = self.run_cli(
            "sync",
            "--ref",
            "Matt 1",
            "--reset-suggested",
            "--dry-run",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)
        data = json.loads(out)["data"]
        self.assertTrue(data["dryRun"])
        self.assertEqual(data["clearedSuggestions"], 2)
        self.assertGreaterEqual(data["syncedSuggestions"], 1)

    def test_reset_suggested_removes_false_and_restores_real(self) -> None:
        self._setup_rows()
        code, out, err = self.run_cli(
            "sync",
            "--ref",
            "Matt 1",
            "--reset-suggested",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Rensade 2 suggested-rader", out)

        rows = self.rows_by_src()
        false_row = rows["G:40:1:2:1"]
        self.assertEqual(false_row.status, "empty")
        self.assertFalse(false_row.has_target)

        draft_row = rows["G:40:1:1:3"]
        self.assertEqual(draft_row.status, "draft")
        self.assertEqual(
            (draft_row.offset, draft_row.length, draft_row.text),
            (35, 5, "Jesus"),
        )

        restored = rows["G:40:1:16:12"]
        self.assertEqual(restored.status, "suggested")
        self.assertEqual(restored.text, "Jesus")
        self.assertTrue(restored.has_target)


class AcceptBatchTests(CliTestCase):
    def _patch_sync(self) -> tuple[list[tuple], object]:
        calls: list[tuple] = []
        original = strongs.sync_patterns_across_bible

        def fake_sync(*args, **kwargs):
            calls.append((args, kwargs))
            return 0, []

        strongs.sync_patterns_across_bible = fake_sync
        return calls, original

    def test_two_verses_give_one_sync_with_flag(self) -> None:
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                "G:40:1:3:1": ("suggested", 0, 4, "Juda"),
            }
        )
        calls, original = self._patch_sync()
        try:
            code, out, err = self.run_cli(
                "accept",
                "--ref",
                "Matt 1:2",
                "--ref",
                "Matt 1:3",
                "--data-dir",
                self.data_dir,
                "--sync",
            )
        finally:
            strongs.sync_patterns_across_bible = original

        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 1, "synken ska köras exakt en gång")
        self.assertIn("Matt 1:2: accepterade 1 förslag", out)
        self.assertIn("Matt 1:3: accepterade 1 förslag", out)
        rows = self.rows_by_src()
        self.assertEqual(rows["G:40:1:2:1"].status, "draft")
        self.assertEqual(rows["G:40:1:3:1"].status, "draft")

    def test_accept_defaults_to_no_sync(self) -> None:
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
            }
        )
        calls, original = self._patch_sync()
        try:
            code, out, err = self.run_cli(
                "accept",
                "--ref",
                "Matt 1:2",
                "--data-dir",
                self.data_dir,
            )
        finally:
            strongs.sync_patterns_across_bible = original

        self.assertEqual(code, 0, err)
        self.assertEqual(calls, [])
        self.assertIn("Ingen synk körd", out)
        self.assertIn('sync --ref "Matt 1:2"', out)
        self.assertEqual(self.rows_by_src()["G:40:1:2:1"].status, "draft")

    def test_only_limits_and_unknown_src_errors(self) -> None:
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                "G:40:1:2:2": ("suggested", 8, 4, "fick"),
            }
        )
        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:2",
            "--only",
            "G:40:1:2:1",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["accepted"], 1)
        self.assertEqual(
            [item["src"] for item in data["items"]],
            ["G:40:1:2:1"],
        )
        rows = self.rows_by_src()
        self.assertEqual(rows["G:40:1:2:1"].status, "draft")
        self.assertEqual(rows["G:40:1:2:2"].status, "suggested")

        before = self.snapshot()
        code, _out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:2",
            "--only",
            "G:40:1:99:1",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("okänt src i --only", err)
        self.assertEqual(self.snapshot(), before)

    def test_dry_run_with_only_matches_real_run(self) -> None:
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                "G:40:1:2:2": ("suggested", 8, 4, "fick"),
            }
        )
        before = self.snapshot()
        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:2",
            "--only",
            "G:40:1:2:1",
            "--dry-run",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)
        dry_data = json.loads(out)["data"]

        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:2",
            "--only",
            "G:40:1:2:1",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        real_data = json.loads(out)["data"]
        self.assertEqual(dry_data["accepted"], real_data["accepted"])
        self.assertEqual(dry_data["items"], real_data["items"])

    def test_chapter_ref_accepts_whole_chapter(self) -> None:
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                "G:40:1:3:1": ("suggested", 0, 4, "Juda"),
            }
        )
        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["accepted"], 2)
        refs = {item["ref"] for item in data["items"]}
        self.assertEqual(refs, {"Matt 1:2", "Matt 1:3"})

    def test_accepted_rows_sort_numerically_by_src(self) -> None:
        verse_2 = (
            "Abraham fick Isak, Isak fick Jakob, Jakob fick Juda och hans "
            "bröder."
        )
        jakob = model.find_occurrences(verse_2, "Jakob")[-1]
        self.configure_rows(
            {
                "G:40:1:2:1": ("suggested", 0, 7, "Abraham"),
                "G:40:1:2:2": ("suggested", 8, 4, "fick"),
                "G:40:1:2:10": (
                    "suggested",
                    jakob[0],
                    jakob[1] - jakob[0],
                    "Jakob",
                ),
            }
        )
        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:2",
            "--data-dir",
            self.data_dir,
            "--format",
            "json",
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        positions = [
            int(item["src"].rsplit(":", 1)[1]) for item in data["items"]
        ]
        self.assertEqual(positions, [1, 2, 10])


class ViewPlanTests(CliTestCase):
    def _write_index(self) -> None:
        entries = [
            model.IndexEntry(
                "G", "4533", "Σαλμών", "", "Salmon", 1, ("x",)
            ),
            model.IndexEntry(
                "G", "1080", "γεννάω", "", "fick", 1, ("x",)
            ),
            model.IndexEntry(
                "G", "1003", "Βόες", "", "Boas", 1, ("x",)
            ),
            model.IndexEntry(
                "G", "4477", "Ῥαχάβ", "", "Rahab", 1, ("x",)
            ),
            model.IndexEntry(
                "G", "1161", "δέ", "CONJ", "fick", 1, ("x",)
            ),
        ]
        model.write_mapping_index(
            self.data_dir / "mapping-index.tsv", entries
        )

    def test_plan_template_contains_unlinked_and_can_be_filled(self) -> None:
        self._write_index()
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:5",
            "--format",
            "plan",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        self.assertEqual(plan["ref"], "Matt 1:5")
        self.assertEqual(plan["done"], [])
        all_ids = {
            word.id for word in sources.source_words_for_ref(40, 1, 5)
        }
        item_srcs = {item["src"] for item in plan["items"]}
        self.assertEqual(item_srcs, all_ids)
        self.assertTrue(all("verse" in item for item in plan["items"]))
        by_src = {item["src"]: item for item in plan["items"]}
        self.assertEqual(by_src["G:40:1:5:1"]["text"], "Salmon")
        self.assertIsNone(by_src["G:40:1:5:5"]["text"])
        self.assertTrue(by_src["G:40:1:5:5"]["suggestions"])
        self.assertTrue(by_src["G:40:1:5:2"]["functionWord"])
        self.assertIsNone(by_src["G:40:1:5:2"]["text"])
        self.assertIn("form", by_src["G:40:1:5:2"])

        plan_path = self.data_dir / "plan.json"
        plan_path.write_text(out, encoding="utf-8")
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:5",
            "--items",
            plan_path,
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertRegex(
            err, r"post \d+: 'text' saknas \(fyll i planen\)"
        )

        verse_text = sources.load_fsb().verse_text(40, 1, 5)
        start, end = model.target_word_spans(verse_text)[0]
        for item in plan["items"]:
            if item.get("text") is None:
                item["offset"] = start
                item["length"] = end - start
                item["text"] = verse_text[start:end]
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:5",
            "--items",
            json.dumps(plan, ensure_ascii=False),
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Torrkörning", out)

    def test_plan_contains_swedish_word_bank_for_each_verse(self) -> None:
        fsb = sources.load_fsb()
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9-12",
            "--format",
            "plan",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        self.assertEqual(set(plan["swedish"]), {"9", "10", "11", "12"})

        for verse in (9, 10, 11, 12):
            verse_text = fsb.verse_text(40, 1, verse)
            bank = plan["swedish"][str(verse)]
            self.assertTrue(bank)
            for word in bank:
                start = word["offset"]
                self.assertEqual(
                    verse_text[start : start + word["length"]], word["text"]
                )
            self.assertEqual(
                [
                    (word["offset"], word["offset"] + word["length"])
                    for word in bank
                ],
                model.target_word_spans(verse_text),
            )

    def test_plan_with_word_bank_passes_through_link_items(self) -> None:
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9-12",
            "--format",
            "plan",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        for item in plan["items"]:
            if item.get("text") is not None:
                continue
            word = plan["swedish"][str(item["verse"])][0]
            item["offset"] = word["offset"]
            item["length"] = word["length"]
            item["text"] = word["text"]

        plan_path = self.data_dir / "range-plan.json"
        plan_path.write_text(
            json.dumps(plan, ensure_ascii=False), encoding="utf-8"
        )
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:9-12",
            "--items",
            plan_path,
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Torrkörning", out)

    def test_function_word_is_never_auto_filled_in_plan(self) -> None:
        entries = [
            model.IndexEntry("G", "1161", "δέ", "CONJ", "och", 1, ("x",)),
            model.IndexEntry(
                "G", "2264", "Ἡρῴδης", "N-NSM", "Herodes", 1, ("x",)
            ),
        ]
        model.write_mapping_index(
            self.data_dir / "mapping-index.tsv", entries
        )
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 2:3",
            "--format",
            "plan",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        by_src = {item["src"]: item for item in plan["items"]}

        de = by_src["G:40:2:3:2"]
        self.assertIsNone(de["text"])
        self.assertTrue(de["functionWord"])
        self.assertIn(
            "och", {suggestion["text"] for suggestion in de["suggestions"]}
        )

        herod = by_src["G:40:2:3:5"]
        self.assertEqual(herod["text"], "Herodes")
        self.assertNotIn("functionWord", herod)

    def test_chapter_plan_has_verse_and_done_split(self) -> None:
        self._write_index()
        self.configure_rows(
            {"G:40:1:1:3": ("draft", 35, 5, "Jesus")}
        )
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1",
            "--format",
            "plan",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        plan = json.loads(out)
        self.assertTrue(plan["items"])
        self.assertTrue(all("verse" in item for item in plan["items"]))
        self.assertTrue(plan["done"])
        self.assertEqual(
            {entry["src"] for entry in plan["done"]},
            {"G:40:1:1:3"},
        )
        self.assertEqual(plan["done"][0]["status"], "draft")

    def test_chapter_view_contains_all_verses(self) -> None:
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["chapter"], "Matt 1")
        self.assertEqual(len(data["verses"]), 25)
        self.assertEqual(data["verses"][0]["ref"], "Matt 1:1")
        self.assertEqual(data["verses"][-1]["ref"], "Matt 1:25")

        code, out, err = self.run_cli(
            "view", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Matt 1:1", out)
        self.assertIn("Matt 1:25", out)

    def test_multiple_verses_compact_by_default_and_full(self) -> None:
        code, compact, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9-12",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        lines = [line for line in compact.splitlines() if line.strip()]
        self.assertEqual(len(lines), 4)
        for verse in range(9, 13):
            self.assertIn(f"Matt 1:{verse}", compact)
        self.assertNotIn("Svenska ord", compact)

        code, full, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9-12",
            "--full",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Svenska ord", full)
        self.assertGreater(len(full.splitlines()), len(compact.splitlines()))

    def test_compact_has_fewer_lines(self) -> None:
        code, verbose, err = self.run_cli(
            "view", "--ref", "Matt 1:5", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        code, compact, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:5",
            "--compact",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertLess(len(compact.splitlines()), len(verbose.splitlines()))
        self.assertIn("Matt 1:5  21 källord", compact)
        self.assertNotIn("Svenska ord", compact)


class RemoveBatchTests(CliTestCase):
    def _draft_rows(self) -> None:
        self.configure_rows(
            {
                "G:40:1:1:1": ("draft", 9, 5, "boken"),
                "G:40:1:1:3": ("draft", 35, 5, "Jesus"),
            }
        )

    def test_batch_removes_multiple_rows(self) -> None:
        self._draft_rows()
        items = [
            {"verse": 1, "src": "G:40:1:1:1"},
            {"verse": 1, "src": "G:40:1:1:3"},
        ]
        code, out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--items",
            json.dumps(items),
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("tog bort 2 target(s)", out)
        rows = self.rows_by_src()
        for src in ("G:40:1:1:1", "G:40:1:1:3"):
            self.assertEqual(rows[src].status, "empty")
            self.assertFalse(rows[src].has_target)

    def test_if_present_is_idempotent(self) -> None:
        self._draft_rows()
        items = [
            {"verse": 1, "src": "G:40:1:1:1"},
            {"verse": 1, "src": "G:40:1:1:3"},
        ]
        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--items",
            json.dumps(items),
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        before = self.snapshot()

        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--items",
            json.dumps(items),
            "--if-present",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)

        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--items",
            json.dumps(items),
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("hittade ingen target-referens", err)
        self.assertEqual(self.snapshot(), before)

    def test_batch_is_atomic_without_if_present(self) -> None:
        self._draft_rows()
        before = self.snapshot()
        items = [
            {"verse": 1, "src": "G:40:1:1:1"},
            {"verse": 1, "src": "G:40:1:1:2"},
        ]
        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--items",
            json.dumps(items),
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("G:40:1:1:2", err)
        self.assertEqual(self.snapshot(), before)


class ValidateWarningCapTests(CliTestCase):
    def test_chapter_validation_shows_warnings_from_every_verse(self) -> None:
        code, out, err = self.run_cli(
            "validate", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        warning_refs = re.findall(
            r"^VARNING: (Matt \d+:\d+):", out, flags=re.MULTILINE
        )
        self.assertTrue(warning_refs)
        counts = Counter(warning_refs)
        self.assertEqual(max(counts.values()), 5)
        self.assertIn("Matt 1:1", counts)
        self.assertIn("Matt 1:17", counts)
        self.assertGreater(sum(counts.values()), 5)

        total = int(
            re.search(r"varningar: (\d+)\.", out).group(1)
        )
        self.assertEqual(total, sum(counts.values()))

        code, out, err = self.run_cli(
            "validate",
            "--ref",
            "Matt 1",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["warningTotal"], total)
        json_warnings = [
            issue
            for issue in data["issues"]
            if issue["severity"] == "warning"
        ]
        self.assertEqual(len(json_warnings), total)

    def test_stats_reports_the_same_warning_total_as_validate(self) -> None:
        code, out, err = self.run_cli(
            "stats", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        stats_total = int(re.search(r"varningar: (\d+)", out).group(1))

        code, out, err = self.run_cli(
            "validate", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertEqual(code, 0, err)
        validate_total = int(
            re.search(r"varningar: (\d+)\.", out).group(1)
        )

        self.assertEqual(stats_total, validate_total)
        self.assertGreater(stats_total, 5)


class RemoveScopeTests(CliTestCase):
    def _draft_rows_in_two_verses(self) -> dict[str, tuple[int, int, str]]:
        fsb = sources.load_fsb()
        config: dict[str, tuple[int, int, str]] = {}
        for verse in (1, 2):
            src = sources.source_words_for_ref(40, 1, verse)[0].id
            verse_text = fsb.verse_text(40, 1, verse)
            start, end = model.target_word_spans(verse_text)[0]
            config[src] = (start, end - start, verse_text[start:end])
        self.configure_rows(
            {
                src: ("draft", offset, length, text)
                for src, (offset, length, text) in config.items()
            }
        )
        return config

    def test_remove_src_accepts_chapter_reference(self) -> None:
        config = self._draft_rows_in_two_verses()
        target_src, other_src = list(config)
        code, out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--src",
            target_src,
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("tog bort 1 target(s)", out)
        rows = self.rows_by_src()
        self.assertFalse(rows[target_src].has_target)
        self.assertTrue(rows[other_src].has_target)

    def test_remove_all_accepts_range_reference(self) -> None:
        config = self._draft_rows_in_two_verses()
        code, out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1:1-2",
            "--all",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Matt 1:1: tog bort 1 target(s)", out)
        self.assertIn("Matt 1:2: tog bort 1 target(s)", out)
        rows = self.rows_by_src()
        for src in config:
            self.assertFalse(rows[src].has_target)

    def test_if_present_with_chapter_and_unknown_src_is_a_noop(self) -> None:
        before = self.snapshot()
        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--src",
            "G:40:1:99:1",
            "--if-present",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(self.snapshot(), before)

        code, _out, err = self.run_cli(
            "remove",
            "--ref",
            "Matt 1",
            "--src",
            "G:40:1:99:1",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("hittade ingen target-referens", err)


class LinkSyncTests(CliTestCase):
    def _patch_sync(self) -> tuple[list[tuple], object]:
        calls: list[tuple] = []
        original = strongs.sync_patterns_across_bible

        def fake_sync(*args, **kwargs):
            calls.append((args, kwargs))
            return 0, []

        strongs.sync_patterns_across_bible = fake_sync
        return calls, original

    def test_link_defaults_to_no_sync(self) -> None:
        calls, original = self._patch_sync()
        try:
            code, out, err = self.run_cli(
                "link",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--src",
                "G:40:1:1:3",
                "--text",
                "Jesus",
            )
        finally:
            strongs.sync_patterns_across_bible = original
        self.assertEqual(code, 0, err)
        self.assertEqual(calls, [])
        self.assertIn("Ingen synk körd", out)
        self.assertIn('sync --ref "Matt 1:1"', out)

    def test_link_sync_flag_syncs_once(self) -> None:
        calls, original = self._patch_sync()
        try:
            code, out, err = self.run_cli(
                "link",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--src",
                "G:40:1:1:3",
                "--text",
                "Jesus",
                "--sync",
            )
        finally:
            strongs.sync_patterns_across_bible = original
        self.assertEqual(code, 0, err)
        self.assertEqual(len(calls), 1)
        self.assertIn("Synkade", out)

    def test_add_defaults_to_no_sync(self) -> None:
        calls, original = self._patch_sync()
        try:
            code, out, err = self.run_cli(
                "add",
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
                "--src",
                "G:40:1:1:3",
                "--text",
                "Jesus",
            )
        finally:
            strongs.sync_patterns_across_bible = original
        self.assertEqual(code, 0, err)
        self.assertEqual(calls, [])
        self.assertIn("Ingen synk körd", out)


class RangeTests(CliTestCase):
    def test_view_accepts_range_and_multiple_refs(self) -> None:
        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9-12",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["ref"], "Matt 1:9-12")
        self.assertEqual(
            [verse["ref"] for verse in data["verses"]],
            ["Matt 1:9", "Matt 1:10", "Matt 1:11", "Matt 1:12"],
        )

        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9",
            "--ref",
            "Matt 1:11",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(
            [verse["ref"] for verse in data["verses"]],
            ["Matt 1:9", "Matt 1:11"],
        )

        code, out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:9\u201312",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertEqual(len(json.loads(out)["data"]["verses"]), 4)

    def test_invalid_range_has_clear_error(self) -> None:
        code, _out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:12-9",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("större än", err)

        code, _out, err = self.run_cli(
            "view",
            "--ref",
            "Matt 1:24-30",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("har ingen vers 26", err)

    def test_validate_accepts_range(self) -> None:
        code, out, err = self.run_cli(
            "validate",
            "--ref",
            "Matt 1:9-12",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["stats"]["verses"], 4)

    def test_accept_accepts_range(self) -> None:
        fsb = sources.load_fsb()
        config: dict[str, tuple[str, int | None, int | None, str]] = {}
        srcs: dict[int, str] = {}
        for verse in (9, 10, 12):
            src = sources.source_words_for_ref(40, 1, verse)[0].id
            verse_text = fsb.verse_text(40, 1, verse)
            start, end = model.target_word_spans(verse_text)[0]
            srcs[verse] = src
            config[src] = (
                "suggested",
                start,
                end - start,
                verse_text[start:end],
            )
        self.configure_rows(config)
        code, out, err = self.run_cli(
            "accept",
            "--ref",
            "Matt 1:9-10",
            "--format",
            "json",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        data = json.loads(out)["data"]
        self.assertEqual(data["accepted"], 2)
        self.assertEqual(
            {item["ref"] for item in data["items"]},
            {"Matt 1:9", "Matt 1:10"},
        )
        rows = self.rows_by_src()
        self.assertEqual(rows[srcs[9]].status, "draft")
        self.assertEqual(rows[srcs[10]].status, "draft")
        self.assertEqual(rows[srcs[12]].status, "suggested")

    def test_batch_link_accepts_range(self) -> None:
        text_9 = sources.load_fsb().verse_text(40, 1, 9)
        start_9, end_9 = model.target_word_spans(text_9)[0]
        text_12 = sources.load_fsb().verse_text(40, 1, 12)
        start_12, end_12 = model.target_word_spans(text_12)[0]
        items = [
            {
                "verse": 9,
                "src": sources.source_words_for_ref(40, 1, 9)[0].id,
                "offset": start_9,
                "length": end_9 - start_9,
                "text": text_9[start_9:end_9],
            },
            {
                "verse": 12,
                "src": sources.source_words_for_ref(40, 1, 12)[0].id,
                "offset": start_12,
                "length": end_12 - start_12,
                "text": text_12[start_12:end_12],
            },
        ]
        code, out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:9-12",
            "--items",
            json.dumps(items, ensure_ascii=False),
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Matt 1:9:", out)
        self.assertIn("Matt 1:12:", out)

        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:9-12",
            "--items",
            json.dumps([{"src": items[0]["src"]}]),
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("'verse' krävs", err)

        outside = dict(items[0], verse=8)
        code, _out, err = self.run_cli(
            "link",
            "--ref",
            "Matt 1:9-12",
            "--items",
            json.dumps([outside], ensure_ascii=False),
            "--dry-run",
            "--data-dir",
            self.data_dir,
        )
        self.assertNotEqual(code, 0)
        self.assertIn("ligger utanför", err)


class RemovedCommandTests(CliTestCase):
    def assert_rejected(self, *arguments: object) -> str:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(
            SystemExit
        ) as context:
            strongs.main([str(argument) for argument in arguments])
        self.assertEqual(context.exception.code, 2)
        return stderr.getvalue()

    def test_removed_commands_do_not_exist(self) -> None:
        for command in ("set", "show", "words"):
            err = self.assert_rejected(
                command,
                "--ref",
                "Matt 1:1",
                "--data-dir",
                self.data_dir,
            )
            self.assertIn("invalid choice", err)

    def test_index_has_no_ref_or_testament(self) -> None:
        err = self.assert_rejected(
            "index", "--ref", "Matt 1", "--data-dir", self.data_dir
        )
        self.assertIn("unrecognized arguments", err)
        err = self.assert_rejected(
            "index", "--testament", "nt", "--data-dir", self.data_dir
        )
        self.assertIn("unrecognized arguments", err)

    def test_view_has_no_limit(self) -> None:
        err = self.assert_rejected(
            "view",
            "--ref",
            "Matt 1:1",
            "--limit",
            "5",
            "--data-dir",
            self.data_dir,
        )
        self.assertIn("unrecognized arguments", err)


if __name__ == "__main__":
    unittest.main()
