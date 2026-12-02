"""Check the archival E13 rebind. This does not run independent release gates."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = "d6df9b2141dc53f0b66216d6c5311934b61d4d8f"
SOURCE_MERGE = "25215a1137f3b8aa20351d4a8473260cee04d4e8"
AUTHOR = "e0d4532c751127204e73af9cd9d3a95c52449131"
AUTHOR_PATH = "sudu/teaching-candidates/114-role-b-20261025-batch02/114-00-E-13.json"
BANK = "sudu/data/processed/114"
QID = "114-00-E-13"
ISSUER = f"{BANK}/review-evidence/{QID}-teaching-publisher-20261202.json"
TEST = "tests/test_role_b_114_e13_teaching_rebind_20261202.py"
WORKFLOW = ".github/workflows/role-b-114-e13-teaching-rebind-20261202.yml"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def composed(issuer):
    return sha(canonical({
        "questionId": issuer["questionId"], "sourceRevision": issuer["questionRevision"],
        "webpSha256": issuer["webpSha256"], "teaching": issuer["content"],
        "enrichment": issuer["enrichment"],
    }))


@unittest.skipUnless(os.environ.get("E13_REBIND_CHECK") == "1", "dedicated fixed-source workflow")
class E13Rebind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT / ISSUER).read_bytes())
        cls.author_raw = git("show", f"{AUTHOR}:{AUTHOR_PATH}")
        cls.author = json.loads(cls.author_raw)
        cls.question = next(q for q in json.loads((ROOT / BANK / "questions.json").read_bytes())["questions"]
                            if q["questionId"] == QID)
        spec = importlib.util.spec_from_file_location("pinned_publisher", os.environ["PUBLISHER_CHECKER_PATH"])
        cls.publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.publisher)

    def test_only_expected_paths(self):
        actual = set(git("diff", "--name-only", BASE, "HEAD").decode().splitlines())
        self.assertEqual(actual, {ISSUER, TEST, WORKFLOW})

    def test_author_content_is_immutable(self):
        d, a = self.doc, self.author
        self.assertEqual(d["sourceAuthorCommit"], AUTHOR)
        self.assertEqual(d["sourceAuthorGitBlobSha1"], git("rev-parse", f"{AUTHOR}:{AUTHOR_PATH}").decode().strip())
        self.assertEqual(d["sourceAuthorRawSha256"], sha(self.author_raw))
        self.assertEqual(d["sourceAuthorTaskId"], a["taskId"])
        self.assertEqual(d["sourceAuthorReturnIssueCommentId"], 6393689556)
        self.assertEqual((d["content"], d["enrichment"]), (a["teaching"], a["enrichment"]))
        self.assertEqual(d["canonicalTeachingSha256"], sha(canonical(d["content"])))
        self.assertEqual(d["canonicalTeachingSha256"], a["teachingCanonicalSha256"])
        self.assertEqual(d["composedTeachingSha256"], composed(d))
        self.assertEqual(d["composedTeachingSha256"], a["composedTeachingSha256"])

    def test_rebind_to_actual_source_merge(self):
        d, q, a = self.doc, self.question, self.author
        self.assertEqual(d["sourceAdmissionCommit"], SOURCE_MERGE)
        self.assertEqual((q["question"], q["options"]), (a["question"], a["options"]))
        self.assertEqual(q["officialFinalAnswer"], a["knownAnswerCandidate"])
        self.assertEqual(self.publisher.text_revision(q, d["webpSha256"]), d["questionRevision"])
        self.assertEqual(d["questionRevision"], a["source"]["questionRevision"])
        self.assertEqual(d["webpSha256"], sha((ROOT / a["source"]["webpPath"]).read_bytes()))
        for label, proof_field in (("G2", "textQaEvidence"), ("G3", "officialFinalQaEvidence")):
            proof = q[proof_field]
            path = d[f"source{label}Path"]
            raw = (ROOT / path).read_bytes()
            self.assertEqual(path, proof["evidencePath"])
            self.assertEqual(raw, git("show", f"{SOURCE_MERGE}:{path}"))
            self.assertEqual(d[f"source{label}GitBlobSha1"], git("rev-parse", f"{SOURCE_MERGE}:{path}").decode().strip())
            self.assertEqual(d[f"source{label}Sha256"], sha(raw))
            self.assertEqual(d[f"source{label}Sha256"], proof["evidenceSha256"])

    def test_native_document_and_negative_content(self):
        d = self.doc
        p = self.publisher
        self.assertEqual(p.review_document(ROOT, 114, ISSUER, QID)[0], d)
        self.assertIsNone(p.review_document(ROOT, 114, ISSUER, "114-00-E-14"))
        self.assertTrue(p.teaching_content_complete(d["content"], "英文", "A",
                                                    envelope_calculation_reviewed=d["calculationReviewed"]))
        altered = copy.deepcopy(d)
        altered["content"]["optionExplanations"]["A"]["reason"] = "unbound change"
        self.assertNotEqual(composed(altered), d["composedTeachingSha256"])
        altered = dict(d, questionRevision="0" * 64)
        self.assertNotEqual(composed(altered), d["composedTeachingSha256"])

    def test_no_independent_or_release_attestation(self):
        d = self.doc
        self.assertIs(d["independentAiContentReviewed"], False)
        self.assertIs(d["studentReleaseApproved"], False)
        self.assertEqual(d["sourceAuthorPlatformIdentity"], "UNVERIFIED")
        self.assertIsNone(d["sourceAuthorSessionId"])
        self.assertIsNone(d["reviewerSessionId"])


if __name__ == "__main__":
    unittest.main()
