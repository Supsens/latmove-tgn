"""Offline release checks using disposable files. No source data or dependencies needed."""

import base64
import gzip
import io
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from zipfile import ZipFile

from scripts import package_atlas_review as pack
from scripts import verify_atlas_review as kit


class AtlasReview(unittest.TestCase):
    # The required novelty and replication receipts bring their studies into the kit.
    study_files: ClassVar[set[str]] = {
        study + filename
        for study in kit.FOLLOW_UPS
        if any(name.startswith(study) for name in kit.REQUIRED)
        for filename in ("README.md", "verify.py")
    }

    def fixture(self, *, omit=()):
        work = tempfile.TemporaryDirectory(prefix="atlas review ")
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        rows = []
        for name in sorted((kit.REQUIRED | self.study_files | {"VERIFY.md"}) - set(omit)):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
            rows.append(f"{kit.digest(b'fixture')}  {name}\n")
        (root / kit.MANIFEST).write_bytes("".join(rows).encode())
        return root

    def test_inventory_is_closed_and_release_needs_paper(self):
        root = self.fixture()
        kit.inventory(root, draft=True)
        with self.assertRaisesRegex(ValueError, "Missing manifest entries"):
            kit.inventory(root)
        extra = root / "unknown.txt"
        extra.write_bytes(b"another file")
        with self.assertRaisesRegex(ValueError, "Unexpected file"):
            kit.inventory(root, draft=True)
        extra.unlink()
        (root / kit.HTML).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            kit.inventory(root, draft=True)
        (root / kit.HTML).unlink()
        with self.assertRaisesRegex(ValueError, "Missing files"):
            kit.inventory(root, draft=True)

    def test_invalid_manifest_does_not_redirect_reads(self):
        root = self.fixture()
        manifest = root / kit.MANIFEST
        original = manifest.read_bytes()
        for bad in ("../file", "/file", "folder\\file", "C:/file", "con.txt", "a:b", "a//b"):
            manifest.write_bytes(original + f"{'a' * 64}  {bad}\n".encode())
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "Nonportable"):
                kit.inventory(root, draft=True)
        manifest.write_bytes(original * 2)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            kit.inventory(root, draft=True)

    def test_input_selection(self):
        root = self.fixture()
        for name in (
            "research/atlas_events/input.jsonl",
            "demo/atlas/local.mjs",
            "demo/atlas/check-unreviewed.mjs",
            kit.APP + "private.env",
            kit.APP + "examples/.hidden.csv",
            kit.APP + "examples/log.exe",
            kit.APP + pack.ZIPNAME,
        ):
            path = root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(b"ignore")
        example = kit.APP + "examples/sample.jsonl"
        (root / example).write_bytes(b"{}")
        self.assertEqual(pack.inputs(root, draft=True), kit.REQUIRED | self.study_files | {example})

    def test_nested_archive_cannot_escape(self):
        with ZipFile(io.BytesIO(), "w") as bundle:
            bundle.writestr("../main.tex", "outside")
            with self.assertRaisesRegex(ValueError, "Nonportable"):
                list(kit.paper_files(bundle))

    def test_follow_up_studies_have_checks_and_documentation(self):
        for study in kit.FOLLOW_UPS:
            companions = (study + "verify.py", study + "README.md")
            root = self.fixture(omit=companions)
            table = study + "results/summary.csv"
            for name in (table, *companions):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
                with (root / kit.MANIFEST).open("a", encoding="utf-8") as manifest:
                    manifest.write(f"{kit.digest(path.read_bytes())}  {name}\n")
                if name != companions[-1]:
                    with self.assertRaisesRegex(ValueError, "Missing manifest entries"):
                        kit.inventory(root, draft=True)
            self.assertIn(table, kit.inventory(root, draft=True))
        self.assertTrue(kit.optional("research/atlas_continuous/results/weights.npz"))
        self.assertFalse(kit.optional("research/atlas_continuous/results/events.jsonl"))

    def test_provisional_notes_and_broken_links(self):
        raw = b"Read `C:/Users/example/source/doc.pdf`, [input](../old/data.csv)."
        name = "research/atlas_review/validity.md"
        with self.assertRaisesRegex(ValueError, "Potential local path"):
            pack.inspect_text(name, raw)
        clean = pack.portable_markdown(name, raw, set())
        self.assertIn(b"Provisional", clean)
        self.assertNotIn(b"Users/", clean)
        self.assertIn(b"full project", clean)
        pack.inspect_text(name, clean)
        with self.assertRaisesRegex(ValueError, "Broken link"):
            pack.portable_markdown(kit.APP + "QA.md", b"[missing](wrong.md)", set())

    def test_html_comparison_preserves_everything_but_compression(self):
        def html(raw, level):
            data = base64.b64encode(gzip.compress(raw, compresslevel=level, mtime=0))
            return b'<script type="application/octet-stream" id="payload">' + data + b"</script>"

        page = kit.unpack_html(html(b"{}", 1))
        self.assertEqual(page, kit.unpack_html(html(b"{}", 9)))
        self.assertNotEqual(page, kit.unpack_html(html(b"[]", 9)))
        self.assertNotEqual(page, kit.unpack_html(html(b"{}", 9) + b"extra"))


if __name__ == "__main__":
    unittest.main()
