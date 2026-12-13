"""Exercise real Git sparse checkouts using local unit-only files, not QA evidence."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.sudu_sync_source_preflight import INPUTS, source_signature


class SyncSourcePreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="sudu-source-preflight-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "source"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "unit@example.invalid")
        self.git("config", "user.name", "unit-only")
        for year in (114, 115):
            for page in (1, 2):
                self.put(f"sudu/data/original/{year}/00-C/page{page}.webp", b"unit-only-page")
            for name in ("questions.json", "webp-manifest.json", "inventory.json", "question-bank.sqlite3"):
                self.put(f"sudu/data/processed/{year}/{name}", b"unit-only-fixture")
            self.put(f"sudu/data/processed/{year}/webp-v2/00-C/item.webp", b"unit-only-crop")
        self.put("sudu/DEMO_VISUAL_QA.md", b"unit-only-report")
        self.put("unrelated.txt", b"unrelated")
        self.head = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args]).decode().strip()

    def put(self, rel, data):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "unit-only fixture")
        return self.git("rev-parse", "HEAD")

    def signature(self, sha=None):
        return source_signature(self.root, sha or self.head)

    def test_old_sparse_checkout_rejected_before_stage_and_fixed_checkout_passes(self):
        complete = self.signature()
        self.git("sparse-checkout", "init", "--cone")
        self.git("sparse-checkout", "set", "--skip-checks", "sudu/data/processed/114", "sudu/data/processed/115", "sudu/DEMO_VISUAL_QA.md")
        self.assertFalse((self.root / "sudu/data/original/114").exists())
        with self.assertRaisesRegex(ValueError, "missing checkout input: sudu/data/original/"):
            self.signature()
        self.git("sparse-checkout", "set", "--skip-checks", *(path for _, path in INPUTS))
        self.assertEqual(self.signature(), complete)

    def test_cli_preflight_failure_stops_shell_before_staging(self):
        (self.root / "sudu/data/original/115/00-C/page1.webp").unlink()
        script = Path(__file__).resolve().parents[1] / "scripts/sudu_sync_source_preflight.py"
        marker = self.root / "stage-was-called"
        result = subprocess.run([
            "bash", "-euo", "pipefail", "-c",
            'SIGNATURE="$("$1" "$2" --source "$3" --sha "$4")"; touch "$5"',
            "preflight-test", sys.executable, str(script), str(self.root), self.head, str(marker),
        ], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SOURCE_CHECKOUT_INCOMPLETE_OR_CHANGED", result.stderr)
        self.assertFalse(marker.exists())
        self.assertEqual(result.stdout, "")

    def test_one_original_file_missing_in_each_year_rejected(self):
        complete = self.signature()
        for year in (114, 115):
            with self.subTest(year=year):
                p = self.root / f"sudu/data/original/{year}/00-C/page2.webp"
                original = p.read_bytes()
                p.unlink()
                with self.assertRaisesRegex(ValueError, f"missing checkout input: sudu/data/original/{year}/"):
                    self.signature()
                p.write_bytes(original)
                self.assertEqual(self.signature(), complete)

    def test_original_bytes_changed_without_commit_rejected(self):
        complete = self.signature()
        p = self.root / "sudu/data/original/115/00-C/page1.webp"
        original = p.read_bytes()
        p.write_bytes(b"unit-only-tamper")
        with self.assertRaisesRegex(ValueError, "checkout bytes do not match pinned Git blob"):
            self.signature()
        p.write_bytes(original)
        self.assertEqual(self.signature(), complete)

    def test_symlink_input_rejected_even_with_matching_bytes(self):
        p = self.root / "sudu/data/original/115/00-C/page1.webp"
        p.unlink()
        p.symlink_to("page2.webp")
        with self.assertRaisesRegex(ValueError, "symlink input"):
            self.signature()

    def test_committed_original_only_change_changes_signature_each_year(self):
        for year in (114, 115):
            with self.subTest(year=year):
                before = self.signature()
                processed = [self.git("rev-parse", f"HEAD:sudu/data/processed/{y}") for y in (114, 115)]
                self.put(f"sudu/data/original/{year}/00-C/page1.webp", b"new-committed-page")
                self.head = self.commit()
                self.assertEqual(processed, [self.git("rev-parse", f"HEAD:sudu/data/processed/{y}") for y in (114, 115)])
                self.assertNotEqual(self.signature(), before)

    def test_demo_report_only_change_changes_signature(self):
        before = self.signature()
        self.put("sudu/DEMO_VISUAL_QA.md", b"changed report")
        self.head = self.commit()
        self.assertNotEqual(self.signature(), before)

    def test_unrelated_commit_does_not_change_signature(self):
        before = self.signature()
        self.put("unrelated.txt", b"new unrelated bytes")
        self.head = self.commit()
        self.assertEqual(self.signature(), before)

    def test_wrong_commit_rejected(self):
        old = self.head
        self.put("unrelated.txt", b"new commit")
        self.head = self.commit()
        with self.assertRaisesRegex(ValueError, "source HEAD mismatch"):
            self.signature(old)

    def test_missing_processed_file_and_demo_report_rejected(self):
        for rel in ("sudu/data/processed/114/questions.json", "sudu/DEMO_VISUAL_QA.md"):
            with self.subTest(path=rel):
                p = self.root / rel
                raw = p.read_bytes()
                p.unlink()
                with self.assertRaisesRegex(ValueError, "missing checkout input"):
                    self.signature()
                p.write_bytes(raw)

    def test_missing_committed_original_tree_rejected(self):
        self.git("rm", "-qr", "sudu/data/original/114")
        self.head = self.commit()
        with self.assertRaisesRegex(ValueError, "missing committed tree: sudu/data/original/114"):
            self.signature()


    def test_extra_untracked_and_ignored_regular_inputs_rejected(self):
        # A matching Git HEAD and git status alone do not authenticate the
        # working tree; gitignored evidence is especially easy to overlook.
        (self.root / ".git/info/exclude").write_text("*.ignored\n")
        complete = self.signature()
        for rel in ("sudu/data/processed/114/extra.json",
                    "sudu/data/processed/115/extra.ignored",
                    "sudu/data/original/115/00-C/extra.ignored",
                    "sudu/extra.ignored", "root-extra.ignored"):
            with self.subTest(path=rel):
                path = self.put(rel, b"unit-only extra evidence")
                if rel.endswith(".ignored"):
                    self.git("check-ignore", rel)
                    self.assertNotIn(rel, self.git("status", "--porcelain"))
                with self.assertRaisesRegex(ValueError, "unexpected checkout input"):
                    self.signature()
                path.unlink()
                self.assertEqual(self.signature(), complete)

    def test_extra_symlinks_rejected_even_if_ignored_or_dangling(self):
        (self.root / ".git/info/exclude").write_text("*.ignored\n")
        complete = self.signature()
        target = self.root / "sudu/data/processed/114/questions.json"
        for rel, dest in (
            ("sudu/data/processed/114/extra-link.json", target),
            ("sudu/data/processed/115/extra.ignored", target),
            ("sudu/data/original/115/00-C/dangling.ignored", "missing.webp"),
            ("sudu/data/processed/115/dir.ignored", target.parent),
            ("root-link.ignored", target),
        ):
            with self.subTest(path=rel):
                link = self.root / rel
                link.symlink_to(dest)
                with self.assertRaisesRegex(ValueError, "symlink input"):
                    self.signature()
                link.unlink()
                self.assertEqual(self.signature(), complete)

    def test_symlink_source_root_and_ancestor_rejected_before_resolve(self):
        complete = self.signature()
        alias = self.root.parent / "source-alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink source root or ancestor"):
            source_signature(alias, self.head)
        alias.unlink()
        alias.symlink_to(self.root.parent, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink source root or ancestor"):
            source_signature(alias / self.root.name, self.head)
        alias.unlink()
        self.assertEqual(self.signature(), complete)

    def prepare_declared_inputs(self):
        for year in (114, 115):
            base = f"sudu/data/processed/{year}/"
            qid = f"{year}-00-C-01"
            report = base + "image-evidence.json"
            self.put(report, b"{}")
            bank = {"questions": [{"questionId": qid, "textQaEvidence": {"evidencePath": report}}]}
            manifest = {"items": [{"questionId": qid,
                "source": f"sudu/data/original/{year}/00-C/page1.webp",
                "output": base + "webp-v2/00-C/item.webp",
                "visualReviewEvidence": {"reference": report}}]}
            self.put(base + "questions.json", json.dumps(bank).encode())
            self.put(base + "webp-manifest.json", json.dumps(manifest).encode())
        self.head = self.commit()

    def isolate(self):
        # Exact anchored non-cone patterns include no sibling files, unlike
        # cone mode's parent-directory rules. All five pins stay identical.
        patterns = ["/" + path + ("/" if kind == "tree" else "")
                    for kind, path in INPUTS]
        self.git("sparse-checkout", "set", "--no-cone", *patterns)

    def test_isolated_projection_excludes_committed_outside_dependency(self):
        self.prepare_declared_inputs()
        self.put("sudu/unbound-evidence.json", b"unit-only sibling evidence")
        self.put("sudu/data/processed/unbound.json", b"unit-only sibling evidence")
        self.head = self.commit()
        complete = self.signature()
        with self.assertRaisesRegex(ValueError, "unexpected checkout (input|directory)"):
            source_signature(self.root, self.head, isolated=True)
        self.isolate()
        self.assertFalse((self.root / "sudu/unbound-evidence.json").exists())
        self.assertFalse((self.root / "sudu/data/processed/unbound.json").exists())
        self.assertFalse((self.root / "unrelated.txt").exists())
        self.assertEqual(source_signature(self.root, self.head, isolated=True), complete)
        # Even a committed sibling materialized after sparse checkout is
        # outside the signature and must be rejected by the strict mode.
        self.put("sudu/unbound-evidence.json", b"unit-only sibling evidence")
        with self.assertRaisesRegex(ValueError, "unexpected checkout input"):
            source_signature(self.root, self.head, isolated=True)

    def test_isolated_cli_rejects_unbound_sibling_before_stage(self):
        self.prepare_declared_inputs()
        self.isolate()
        script = Path(__file__).resolve().parents[1] / "scripts/sudu_sync_source_preflight.py"
        cmd = [sys.executable, str(script), "--source", str(self.root),
               "--sha", self.head]
        complete = subprocess.run(cmd, check=True, capture_output=True, text=True)
        self.assertEqual(complete.stdout.strip(), self.signature())
        self.assertIn("SOURCE_CHECKOUT_VERIFIED:", complete.stderr)
        self.put("sudu/extra.json", b"unit-only unbound evidence")
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("unexpected checkout input", result.stderr)

    def test_untracked_empty_directory_and_nonregular_input_rejected(self):
        import os
        folder = self.root / "sudu/data/processed/115/extra"
        folder.mkdir()
        with self.assertRaisesRegex(ValueError, "unexpected checkout directory"):
            self.signature()
        folder.rmdir()
        fifo = self.root / "sudu/data/processed/115/extra.pipe"
        os.mkfifo(fifo)
        with self.assertRaisesRegex(ValueError, "unexpected checkout input"):
            self.signature()
        fifo.unlink()
        self.signature()


    def test_declared_paths_cannot_escape_five_pinned_roots(self):
        self.prepare_declared_inputs()
        rel = "sudu/data/processed/114/questions.json"
        original = json.loads((self.root / rel).read_bytes())
        for attack in (".git/transport.json", "unrelated.txt", "sudu/unbound-evidence.json",
                       "sudu/data/processed/114/../115/image-evidence.json",
                       "/etc/example.json", "sudu/data/processed/114/missing.json"):
            with self.subTest(reference=attack):
                self.git("sparse-checkout", "disable")
                data = json.loads(json.dumps(original))
                data["questions"][0]["textQaEvidence"]["evidencePath"] = attack
                self.put(rel, json.dumps(data).encode())
                self.head = self.commit()
                self.isolate()
                with self.assertRaisesRegex(ValueError, "unbound declared source dependency"):
                    source_signature(self.root, self.head, isolated=True)
        self.git("sparse-checkout", "disable")
        self.put(rel, json.dumps(original).encode())
        self.head = self.commit()
        self.isolate()
        self.assertEqual(source_signature(self.root, self.head, isolated=True), self.signature())

    def test_nested_ai_notes_reference_must_be_pinned(self):
        self.prepare_declared_inputs()
        base = "sudu/data/processed/115/"
        self.put(base + "review-evidence.json", json.dumps({"reviewNotesPath": ".git/note.md"}).encode())
        self.put(base + "verified-student-batch.json", json.dumps({"items": [{
            "questionId": "115-00-C-01", "independentAiContentEvidence": base + "review-evidence.json"}]}).encode())
        self.head = self.commit()
        self.isolate()
        with self.assertRaisesRegex(ValueError, "unbound declared source dependency: .*reviewNotesPath"):
            source_signature(self.root, self.head, isolated=True)
        self.git("sparse-checkout", "disable")
        self.put(base + "notes.md", b"unit-only note")
        self.put(base + "review-evidence.json", json.dumps({"reviewNotesPath": base + "notes.md"}).encode())
        self.head = self.commit()
        self.isolate()
        self.assertEqual(source_signature(self.root, self.head, isolated=True), self.signature())


class PreviewPreservationDesignTests(unittest.TestCase):
    """New synthetic unit tests, NOT the missing original seven cases."""
    def setUp(self):
        import copy, hashlib
        from scripts.sudu_sync_source_preflight import verify_publication_preservation
        self.verify = verify_publication_preservation
        self.tmp = tempfile.TemporaryDirectory(prefix="preserve-unit-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "unit@example.invalid")
        self.git("config", "user.name", "unit-only")
        self.old = {}
        for year in (114, 115):
            shared = self.asset(year, "shared", b"unit shared")
            preview = self.row(year, "C-01", b"unit preview", shared)
            approved = [self.row(year, "MB-02", b"unit approved", None)] if year == 115 else []
            if approved:
                approved[0]["teacherSummary"] = "original unit lesson"
                del approved[0]["sharedImages"]
            self.old[(year, True)] = {"year": year, "imagePreviewCount": 1, "questions": [preview], "sourceSha": "a" * 40}
            self.old[(year, False)] = {"year": year, "approvedCount": len(approved), "questions": approved, "sourceSha": "a" * 40}
        self.new = copy.deepcopy(self.old)
        self.write_docs()
        self.git("add", "-A")
        self.git("commit", "-qm", "unit fixture")
        self.head = self.git("rev-parse", "HEAD")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args]).decode().strip()

    def asset(self, year, name, data):
        import hashlib
        rel = f"data/approved/webp/{year}/{name}.webp"
        p = self.root / "sudu" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return {"image": rel, "sha256": hashlib.sha256(data).hexdigest()}

    def row(self, year, name, data, shared):
        asset = self.asset(year, name, data)
        return {"canonicalId": f"{year}-00-{name}", "year": year, "image": asset["image"],
                "imageSha256": asset["sha256"], "sharedImages": [shared] if shared else [],
                "questionNumber": int(name[-2:])}

    def doc_path(self, year, preview):
        return self.root / f"sudu/data/approved/{'preview/' if preview else ''}{year}.json"

    def write_docs(self):
        for (year, preview), doc in self.new.items():
            p = self.doc_path(year, preview)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(doc))
        progress = {"provenance": {"commit": "a" * 40, "sourceTreeSignature": "b" * 64},
                    "years": {str(y): {"approvedCount": self.new[(y, False)]["approvedCount"],
                                        "imagePreviewCount": self.new[(y, True)]["imagePreviewCount"],
                                        "sourceSha": "a" * 40} for y in (114, 115)}}
        (self.root / "sudu/data/approved/progress.json").write_text(json.dumps(progress))

    def run_gate(self):
        self.write_docs()
        return self.verify(self.root, self.head)

    def test_unchanged(self):
        self.assertEqual(self.run_gate()["115_approved"], 1)

    def test_preview_incremental(self):
        d = self.new[(114, True)]
        d["questions"].append(self.row(114, "C-02", b"new unit image", None))
        d["imagePreviewCount"] = 2
        self.assertEqual(self.run_gate()["114_preview"], 2)

    def test_new_approved_rejected(self):
        d = self.new[(114, False)]
        d["questions"].append(self.row(114, "MB-03", b"new unit approved", None))
        d["approvedCount"] = 1
        with self.assertRaisesRegex(ValueError, "approved QID set changed"):
            self.run_gate()

    def test_missing_approved_rejected(self):
        d = self.new[(115, False)]
        d["questions"].clear(); d["approvedCount"] = 0
        with self.assertRaisesRegex(ValueError, "missing existing approved"):
            self.run_gate()

    def test_legacy_lesson_edit_rejected(self):
        self.new[(115, False)]["questions"][0]["teacherSummary"] = "edited"
        with self.assertRaisesRegex(ValueError, "existing publication row changed"):
            self.run_gate()

    def test_legacy_image_bytes_changed(self):
        row = self.new[(115, False)]["questions"][0]
        (self.root / "sudu" / row["image"]).write_bytes(b"tamper")
        with self.assertRaisesRegex(ValueError, "bytes/SHA mismatch"):
            self.run_gate()

    def test_preview_same_count_replacement(self):
        self.new[(114, True)]["questions"][0] = self.row(114, "C-02", b"different", None)
        with self.assertRaisesRegex(ValueError, "missing existing preview"):
            self.run_gate()

    def test_shared_added_removed_or_changed(self):
        import copy
        for kind in ("added", "removed", "changed"):
            with self.subTest(kind=kind):
                self.new = copy.deepcopy(self.old)
                refs = self.new[(114, True)]["questions"][0]["sharedImages"]
                if kind == "added": refs.append(self.asset(114, "other", b"other"))
                elif kind == "removed": refs.clear()
                else: refs[0]["sha256"] = "a" * 64
                with self.assertRaisesRegex(ValueError, "existing publication row changed"):
                    self.run_gate()

    def test_shared_bytes_changed(self):
        row = self.new[(114, True)]["questions"][0]["sharedImages"][0]
        (self.root / "sudu" / row["image"]).write_bytes(b"tamper")
        with self.assertRaisesRegex(ValueError, "bytes/SHA mismatch"):
            self.run_gate()

    def test_duplicate_qid(self):
        d = self.new[(114, True)]; d["questions"].append(d["questions"][0]); d["imagePreviewCount"] = 2
        with self.assertRaisesRegex(ValueError, "duplicate publication QID"):
            self.run_gate()

    def test_duplicate_json_key(self):
        p = self.doc_path(114, True)
        p.write_text(p.read_text().replace('"year": 114', '"year": 114, "year": 114', 1))
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            self.verify(self.root, self.head)

    def test_candidate_symlink(self):
        p = self.root / "sudu" / self.new[(114, True)]["questions"][0]["image"]
        sibling = p.with_suffix(".copy"); sibling.write_bytes(p.read_bytes()); p.unlink(); p.symlink_to(sibling)
        with self.assertRaisesRegex(ValueError, "symlink candidate"):
            self.run_gate()

    def test_candidate_nonregular(self):
        import os
        p = self.root / "sudu" / self.new[(114, True)]["questions"][0]["image"]
        p.unlink(); os.mkfifo(p)
        with self.assertRaisesRegex(ValueError, "non-regular candidate"):
            self.run_gate()

    def test_wrong_baseline(self):
        with self.assertRaisesRegex(ValueError, "baseline HEAD mismatch"):
            self.verify(self.root, "0" * 40)


    # D01-D03 permanent regression cases; the previous 33 method bodies are
    # unchanged. These supplement (not replace) the external reviewer harness.
    def test_phase1_typed_nested_booleans_both_directions(self):
        import copy
        for original, replacement in ((False, 0), (True, 1), (0, False), (1, True)):
            with self.subTest(original=repr(original), replacement=repr(replacement)):
                self.new = copy.deepcopy(self.old)
                row = self.new[(115, False)]["questions"][0]
                row["optionExplanations"] = {"A": {"isCorrect": original}}
                self.write_docs()
                self.git("add", "-A")
                self.git("commit", "-qm", "typed baseline")
                self.head = self.git("rev-parse", "HEAD")
                self.assertEqual(self.run_gate()["115_approved"], 1)
                row["optionExplanations"]["A"]["isCorrect"] = replacement
                with self.assertRaisesRegex(ValueError, "existing publication row changed"):
                    self.run_gate()

    def test_phase1_exact_decimal_comparison(self):
        from scripts.sudu_sync_source_preflight import _strict_publication_json, _canonical_publication_row
        def key(raw):
            return _canonical_publication_row(_strict_publication_json(raw))
        self.assertNotEqual(key(b'{"n":1.00000000000000000001}'), key(b'{"n":1.0}'))
        self.assertNotEqual(key(b'{"n":1e-999}'), key(b'{"n":0.0}'))
        self.assertNotEqual(key(b'{"n":1.0}'), key(b'{"n":1}'))
        self.assertEqual(key(b'{"a":1,"b":false}'), key(b'{"b":false,"a":1}'))

    def test_phase1_preview_number_boolean_or_float_rejected(self):
        for invalid in (True, 1.0):
            with self.subTest(value=repr(invalid)):
                self.new[(114, True)]["questions"][0]["questionNumber"] = invalid
                with self.assertRaisesRegex(ValueError, "invalid preview questionNumber"):
                    self.run_gate()

    def test_phase1_unbound_regular_file_and_extra_symlinks(self):
        base = self.root / "sudu/data/approved/webp/114"
        extra = base / "extra.webp"
        extra.write_bytes(b"unbound regular data")
        with self.assertRaisesRegex(ValueError, "unbound candidate publication file"):
            self.run_gate()
        extra.unlink()
        extra.symlink_to("C-01.webp")
        with self.assertRaisesRegex(ValueError, "symlink candidate publication path"):
            self.run_gate()
        extra.unlink()
        extra.symlink_to("missing.webp")
        with self.assertRaisesRegex(ValueError, "symlink candidate publication path"):
            self.run_gate()
        extra.unlink()
        extra.symlink_to(base, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink candidate publication path"):
            self.run_gate()
        extra.unlink()
        self.assertEqual(self.run_gate()["114_preview"], 1)

    def test_phase1_unreferenced_fifo_rejected_before_read(self):
        import os
        extra = self.root / "sudu/data/approved/webp/114/extra.webp"
        os.mkfifo(extra)
        with self.assertRaisesRegex(ValueError, "non-regular candidate publication path"):
            self.run_gate()
        extra.unlink()
        self.assertEqual(self.run_gate()["114_preview"], 1)

    def test_phase1_permitted_empty_year_directory(self):
        from scripts.sudu_sync_source_preflight import _verify_publication_inventory
        # The layout may have no files in a yearly WebP folder; no arbitrary
        # empty sibling directories are permitted.
        root = self.root / "empty-layout"
        (root / "sudu/data/approved/webp/114").mkdir(parents=True)
        (root / "sudu/data/approved/webp/115").mkdir()
        (root / "sudu/data/approved/preview").mkdir()
        _verify_publication_inventory(root, set())
        (root / "sudu/data/approved/extra").mkdir()
        with self.assertRaisesRegex(ValueError, "unbound candidate publication directory"):
            _verify_publication_inventory(root, set())

    def test_phase1_duplicate_keys_rejected_in_all_five_documents(self):
        paths = [self.doc_path(y, pre) for y in (114, 115) for pre in (False, True)]
        paths.append(self.root / "sudu/data/approved/progress.json")
        for p in paths:
            with self.subTest(path=p.name):
                raw = p.read_text()
                p.write_text(raw.replace("{", '{"duplicate": 0, "duplicate": 1,', 1))
                with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                    self.verify(self.root, self.head)
                p.write_text(raw)
        self.assertEqual(self.run_gate()["115_approved"], 1)

    def test_phase1_nonfinite_in_all_five_documents(self):
        paths = [self.doc_path(y, pre) for y in (114, 115) for pre in (False, True)]
        paths.append(self.root / "sudu/data/approved/progress.json")
        for p in paths:
            raw = p.read_text()
            for value in ("NaN", "Infinity", "-Infinity", "1e999"):
                with self.subTest(path=p.name, number=value):
                    p.write_text(raw.replace("{", '{"newValue": ' + value + ',', 1))
                    with self.assertRaisesRegex(ValueError, "non-finite JSON number"):
                        self.verify(self.root, self.head)
            p.write_text(raw)
        self.assertEqual(self.run_gate()["114_preview"], 1)

    def test_phase1_missing_progress_and_count_mismatch(self):
        p = self.root / "sudu/data/approved/progress.json"
        p.unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify(self.root, self.head)
        self.write_docs()
        for invalid in (2, True):
            self.write_docs()
            d = json.loads(p.read_text())
            d["years"]["114"]["imagePreviewCount"] = invalid
            p.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError, "publication progress count mismatch"):
                self.verify(self.root, self.head)

    def test_phase1_explicit_source_pins_and_provenance_mismatch(self):
        p = self.root / "sudu/data/approved/progress.json"
        source, signature = "c" * 40, "d" * 64
        for doc in self.new.values():
            doc["sourceSha"] = source
        self.write_docs()
        d = json.loads(p.read_text())
        d["provenance"] = {"commit": source, "sourceTreeSignature": signature}
        for y in d["years"].values():
            y["sourceSha"] = source
        p.write_text(json.dumps(d))
        def gate(sha=source, sig=signature):
            return self.verify(self.root, self.head, source_sha=sha, source_signature=sig)
        self.assertEqual(gate()["115_approved"], 1)
        with self.assertRaisesRegex(ValueError, "candidate publication source mismatch"):
            gate(sha="e" * 40)
        with self.assertRaisesRegex(ValueError, "progress provenance differs"):
            gate(sig="f" * 64)
        with self.assertRaisesRegex(ValueError, "both valid source pins"):
            gate(sig=None)
        # Neither candidate-controlled provenance nor a missing per-year pin
        # is accepted in the production path.
        with self.assertRaisesRegex(ValueError, "candidate publication source mismatch"):
            self.verify(self.root, self.head)
        d["years"]["115"].pop("sourceSha")
        p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError, "progress year source mismatch"):
            gate()

    def test_phase1_legacy_overlap_permitted_and_same_row_required(self):
        import copy
        row = copy.deepcopy(self.new[(115, False)]["questions"][0])
        row["sharedImages"] = []
        self.new[(115, True)]["questions"].append(row)
        self.new[(115, True)]["imagePreviewCount"] = 2
        self.write_docs()
        self.git("add", "-A")
        self.git("commit", "-qm", "intentional legacy overlap")
        self.head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.run_gate()["115_preview"], 2)
        self.new[(115, False)]["questions"][0]["teacherSummary"] = "change"
        with self.assertRaisesRegex(ValueError, "existing publication row changed"):
            self.run_gate()

    def test_phase1_new_preview_nonfinite_nested_field(self):
        doc = self.new[(114, True)]
        row = self.row(114, "C-02", b"new unit asset", None)
        doc["questions"].append(row)
        doc["imagePreviewCount"] = 2
        for val in (float("nan"), float("inf"), float("-inf")):
            row["metadata"] = {"values": [val]}
            with self.assertRaisesRegex(ValueError, "non-finite JSON number"):
                self.run_gate()

    def test_phase1_integer_year_rejected_for_document_and_row(self):
        self.new[(114, True)]["year"] = 114.0
        with self.assertRaisesRegex(ValueError, "invalid publication count/year"):
            self.run_gate()
        self.new[(114, True)]["year"] = 114
        self.new[(114, True)]["questions"][0]["year"] = 114.0
        with self.assertRaisesRegex(ValueError, "invalid or duplicate publication QID"):
            self.run_gate()


if __name__ == "__main__":
    unittest.main()
