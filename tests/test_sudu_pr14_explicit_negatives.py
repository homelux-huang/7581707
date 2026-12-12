"""Explicit PR14 negative coverage. All generated WebPs/pins are unit-only.

No modification to the production historical trust dictionaries is persisted.
Every negative calls visual_certificate with correctly hashed evidence; a
positive control using the same valid fixture guards against vacuous rejection.
"""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from scripts import sudu_verified_publish as pub


class PR14ExplicitNegativeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="pr14-explicit-unit-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.qid = "115-00-C-06"
        self.sid = "115-00-C-SHARED-11-15"
        self.rel = "sudu/data/processed/115/SYNTHETIC_UNIT_ONLY.json"
        self.evidence = self.root / self.rel
        self.q, self.item = self.fixture(self.qid)
        self.s, self.shared = self.fixture(self.sid)
        self.doc = {"year": 115, "items": [self.q], "sharedMaterials": [self.s],
                    "reviewer": "SYNTHETIC_UNIT_ONLY", "reviewedAt": "2026-10-23"}
        self.check(json.dumps(self.doc), self.item, self.qid, True)
        self.check(json.dumps(self.doc), self.shared, self.sid, True)

    @staticmethod
    def sha(raw):
        return hashlib.sha256(raw).hexdigest()

    def webp(self, rel, size, color):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", tuple(size), color).save(path, format="WEBP", lossless=True)
        return self.sha(path.read_bytes())

    def fixture(self, identity, version="v2", color="white"):
        year, paper = identity[:3], identity[4:8]
        # paper codes are four characters (e.g. 00-C).
        shared = "-SHARED-" in identity
        source = f"sudu/data/original/{year}/{paper}/page.webp"
        output = f"sudu/data/processed/{year}/webp-{version}/{'shared' if shared else paper}/{identity}.webp"
        source_sha = self.webp(source, (40, 30), "white")
        output_sha = self.webp(output, (20, 15), color)
        row = {
            "sharedMaterialId" if shared else "questionId": identity,
            "result": "PASS", "reviewedWebpPath": output,
            "reviewedWebpSha256": output_sha, "sourcePagePath": source,
            "sourcePageSha256": source_sha, "cropPixels": [5, 5, 25, 20],
            "sourcePageSize": [40, 30], "reviewedWebpSize": [20, 15],
            "criteria": {"shared_passage_both_sections_complete" if shared else "complete_stem": True,
                         "no_adjacent_question": True},
        }
        item = {"source": source, "sourceSha256": source_sha, "output": output,
                "sha256": output_sha, "crop": [5, 5, 25, 20],
                "sourceSize": [40, 30], "outputSize": [20, 15],
                "visualReviewEvidence": {"reference": self.rel, "reviewedSha256": output_sha}}
        return row, item

    def check(self, payload, item, identity, expected, pin=None):
        self.evidence.parent.mkdir(parents=True, exist_ok=True)
        raw = payload.encode("utf-8")
        self.evidence.write_bytes(raw)
        item = copy.deepcopy(item)
        digest = self.sha(raw)
        item["visualReviewEvidence"]["referenceSha256"] = digest
        if pin is None:
            self.assertIs(pub.visual_certificate(self.root, item, identity), expected)
        else:
            with patch.dict(pin, {self.rel: digest}):
                self.assertIs(pub.visual_certificate(self.root, item, identity), expected)

    def duplicate(self, raw, key, good, other, escaped=None):
        original = json.dumps(key) + ": " + json.dumps(good)
        additional = (escaped or json.dumps(key)) + ": " + json.dumps(other)
        self.assertIn(original, raw)
        return [raw.replace(original, pair, 1) for pair in
                (original + ", " + additional, additional + ", " + original)]

    def test_duplicate_records_collection_even_with_correct_legacy_pin(self):
        row = {"questionId": self.qid, "result": "PASS",
               "webpPath": self.item["output"], "webpSha256": self.item["sha256"],
               "sourcePagePath": self.item["source"], "sourceSha256": self.item["sourceSha256"],
               "cropPixels": self.item["crop"]}
        raw = json.dumps({"year": 115, "records": [row]})
        pin = pub._HISTORICAL_LEGACY_RECORDS
        self.check(raw, self.item, self.qid, True, pin)
        for other in ([row], [{**row, "result": "FAIL"}]):
            for attack in self.duplicate(raw, "records", [row], other):
                with self.subTest(attack=attack):
                    self.check(attack, self.item, self.qid, False, pin)
        self.check(raw, self.item, self.qid, True, pin)

    def test_duplicate_shared_material_id_conflict_same_value_and_unicode_escape(self):
        raw = json.dumps(self.doc)
        for other in (self.sid, "115-00-C-SHARED-21-24"):
            for escaped in (None, '"sharedMaterial\\u0049d"'):
                for attack in self.duplicate(raw, "sharedMaterialId", self.sid, other, escaped):
                    with self.subTest(other=other, escaped=escaped, attack=attack):
                        self.check(attack, self.shared, self.sid, False)
        for extra in (self.s, {**self.s, "result": "FAIL"}):
            for rows in ([self.s, extra], [extra, self.s]):
                self.check(json.dumps({**self.doc, "sharedMaterials": rows}),
                           self.shared, self.sid, False)
        self.check(raw, self.shared, self.sid, True)

    def test_pinned_historical_json_duplicate_key_with_matching_reference_sha(self):
        row = {"questionId": self.qid, "result": "PASS_ASSISTANT_VISUAL_QA",
               "asset": self.item["output"], "assetSha256": self.item["sha256"],
               "crop": self.item["crop"], "source": self.item["source"],
               "sourceSha256": self.item["sourceSha256"]}
        raw = json.dumps({"questions": [row]})
        pin = pub._HISTORICAL_VISUAL_REPORTS
        self.check(raw, self.item, self.qid, True, pin)
        for other in ("PASS_ASSISTANT_VISUAL_QA", "FAIL"):
            for escaped in (None, '"res\\u0075lt"'):
                for attack in self.duplicate(raw, "result", row["result"], other, escaped):
                    with self.subTest(other=other, escaped=escaped, attack=attack):
                        self.check(attack, self.item, self.qid, False, pin)
        self.check(raw, self.item, self.qid, True, pin)

    def test_source_and_output_actual_webp_byte_sha_mismatch(self):
        raw = json.dumps(self.doc)
        for key, size, sha_key in (("source", (40, 30), "sourceSha256"),
                                   ("output", (20, 15), "sha256")):
            with self.subTest(asset=key):
                path = self.root / self.item[key]
                before = path.read_bytes()
                try:
                    actual = self.webp(self.item[key], size, "black")
                    self.assertNotEqual(actual, self.item[sha_key])
                    with Image.open(path) as image:
                        self.assertEqual(image.format, "WEBP")
                        self.assertEqual(image.size, size)
                        image.load()
                    self.check(raw, self.item, self.qid, False)
                finally:
                    path.write_bytes(before)
                self.check(raw, self.item, self.qid, True)

    def test_mutually_matching_crop_out_of_page_and_decoded_size_mismatch(self):
        raw = json.dumps(self.doc)
        for crop, declared in (([25, 20, 45, 35], [20, 15]),
                               ([5, 5, 26, 20], [21, 15])):
            with self.subTest(crop=crop):
                row, item = copy.deepcopy(self.q), copy.deepcopy(self.item)
                row.update(cropPixels=crop, reviewedWebpSize=declared)
                item.update(crop=crop, outputSize=declared)
                self.check(json.dumps({**self.doc, "items": [row]}), item, self.qid, False)
        # Declared source dimensions match each other, but not decoded WebP.
        row, item = copy.deepcopy(self.q), copy.deepcopy(self.item)
        row["sourcePageSize"] = item["sourceSize"] = [41, 30]
        self.check(json.dumps({**self.doc, "items": [row]}), item, self.qid, False)
        self.check(raw, self.item, self.qid, True)

    def test_full_function_cross_year_and_cross_question_replay(self):
        old = json.dumps(self.doc)
        for identity in ("114-00-C-06", "115-00-C-07"):
            with self.subTest(identity=identity):
                row, item = self.fixture(identity)
                self.assertEqual(item["sha256"], self.item["sha256"])
                fresh = {"year": int(identity[:3]), "items": [row], "sharedMaterials": [],
                         "reviewer": self.doc["reviewer"], "reviewedAt": self.doc["reviewedAt"]}
                self.check(json.dumps(fresh), item, identity, True)
                self.check(old, item, identity, False)
                # Re-label only the row identity/year, leaving old paths.
                forged = {**self.doc, "year": int(identity[:3]),
                          "items": [{**self.q, "questionId": identity}], "sharedMaterials": []}
                self.check(json.dumps(forged), item, identity, False)
        self.check(old, self.item, self.qid, True)

    def test_full_function_cross_version_replay_with_same_and_different_bytes(self):
        old = json.dumps(self.doc)
        for version, color in (("v3", "white"), ("v4", "black")):
            with self.subTest(version=version):
                row, item = self.fixture(self.qid, version=version, color=color)
                if color == "white":
                    self.assertEqual(item["sha256"], self.item["sha256"])
                else:
                    self.assertNotEqual(item["sha256"], self.item["sha256"])
                self.check(json.dumps({**self.doc, "items": [row]}), item, self.qid, True)
                self.check(old, item, self.qid, False)
        self.check(old, self.item, self.qid, True)


if __name__ == "__main__":
    unittest.main()
