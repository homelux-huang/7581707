"""Check the archival E14, E15 and E20 rebind. This does not run independent release gates."""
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
AUTHORS = {
    "14": ("2ae0af298bb803547698ebd279efe8a291f89e63", "02", 6393689556),
    "15": ("a45d318d5227bc7ed94fb288a061671f5f37c99b", "06", 6394157528),
    "20": ("a45d318d5227bc7ed94fb288a061671f5f37c99b", "06", 6394157528),
}
IPA = {
    "dress": ("/dres/", "https://dictionary.cambridge.org/us/pronunciation/english/dress"),
    "professional": ("/prəˈfeʃ.ən.əl/", "https://dictionary.cambridge.org/pronunciation/english/professional"),
}
BANK = "sudu/data/processed/114"
ISSUERS = {n: f"{BANK}/review-evidence/114-00-E-{n}-teaching-publisher-20261202.json" for n in AUTHORS}
TEST = "tests/test_role_b_114_e14_e15_e20_teaching_rebind_20261202.py"
WORKFLOW = ".github/workflows/role-b-114-e14-e15-e20-teaching-rebind-20261202.yml"

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def composed(issuer):
    body = {
        "questionId": issuer["questionId"], "sourceRevision": issuer["questionRevision"],
        "webpSha256": issuer["webpSha256"], "teaching": issuer["content"],
        "enrichment": issuer["enrichment"],
    }
    if "sourceImageTranscriptSha256" in issuer:
        body["sourceImageTranscriptSha256"] = issuer["sourceImageTranscriptSha256"]
    return sha(canonical(body))


@unittest.skipUnless(os.environ.get("E141520_REBIND_CHECK") == "1", "dedicated fixed-source workflow")
class E141520Rebind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("pinned_publisher", os.environ["PUBLISHER_CHECKER_PATH"])
        cls.publisher = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.publisher)

    def setUp(self):
        self.n = self._testMethodName.rsplit("_", 1)[1]
        self.qid = f"114-00-E-{self.n}"
        self.issuer = ISSUERS[self.n]
        self.author_head, batch, self.return_id = AUTHORS[self.n]
        self.author_path = f"sudu/teaching-candidates/114-role-b-20261025-batch{batch}/{self.qid}.json"
        self.doc = json.loads((ROOT / self.issuer).read_bytes())
        self.author_raw = git("show", f"{self.author_head}:{self.author_path}")
        self.author = json.loads(self.author_raw)
        self.question = next(q for q in json.loads((ROOT / BANK / "questions.json").read_bytes())["questions"]
                             if q["questionId"] == self.qid)

    def test_only_expected_paths_14(self):
        actual = set(git("diff", "--name-only", BASE, "HEAD").decode().splitlines())
        self.assertEqual(actual, {*ISSUERS.values(), TEST, WORKFLOW})

    def test_e14_14(self):
        self.run_rebind_checks()

    def test_e15_15(self):
        self.run_rebind_checks()

    def test_e20_20(self):
        self.run_rebind_checks()

    def run_rebind_checks(self):
        self.author_content_is_immutable()
        self.rebind_to_actual_source_merge()
        self.native_document_and_negative_content()
        self.no_independent_or_release_attestation()

    def author_content_is_immutable(self):
        d, a = self.doc, self.author
        self.assertEqual(d["sourceAuthorCommit"], self.author_head)
        self.assertEqual(d["sourceAuthorGitBlobSha1"], git("rev-parse", f"{self.author_head}:{self.author_path}").decode().strip())
        self.assertEqual(d["sourceAuthorRawSha256"], sha(self.author_raw))
        self.assertEqual(d["sourceAuthorTaskId"], a["taskId"])
        self.assertEqual(d["sourceAuthorReturnIssueCommentId"], self.return_id)
        expected = copy.deepcopy(a["enrichment"])
        if self.n == "15":
            for term in expected["englishVocabulary"]:
                if term["headword"] in IPA:
                    term["ipa"], term["dictionaryUrl"] = IPA[term["headword"]]
        expected_content = dict(a["teaching"])
        if self.n != "14":
            term = {"15": "professional", "20": "light"}[self.n]
            self.assertNotIn("extension", expected_content)
            expected_content["extension"] = next(
                item["usageNote"] for item in a["enrichment"]["englishVocabulary"] if item["headword"] == term
            )
            self.assertEqual(d["historicalCanonicalTeachingSha256"], sha(canonical(a["teaching"])))
        self.assertEqual((d["content"], d["enrichment"]), (expected_content, expected))
        self.assertEqual(d["canonicalTeachingSha256"], sha(canonical(d["content"])))
        self.assertEqual(sha(canonical(a["teaching"])), a["teachingCanonicalSha256"])
        if self.n == "14":
            self.assertEqual(d["canonicalTeachingSha256"], a["teachingCanonicalSha256"])
        self.assertEqual(d["composedTeachingSha256"], composed(d))
        source = a["source"]
        historical = {**d, "questionRevision": source["questionRevision"],
                      "enrichment": a["enrichment"], "content": a["teaching"]}
        self.assertEqual(composed(historical), a["composedTeachingSha256"])
        self.assertEqual(d["historicalComposedTeachingSha256"], a["composedTeachingSha256"])
        if self.n == "14":
            self.assertEqual(d["composedTeachingSha256"], a["composedTeachingSha256"])
        else:
            self.assertNotEqual(d["composedTeachingSha256"], a["composedTeachingSha256"])

    def rebind_to_actual_source_merge(self):
        d, q, a = self.doc, self.question, self.author
        self.assertEqual(d["sourceAdmissionCommit"], SOURCE_MERGE)
        self.assertEqual((q["question"], q["options"]), (a["question"], a.get("imageTranscribedOptions", a["options"])))
        self.assertEqual(q["officialFinalAnswer"], a["knownAnswerCandidate"])
        self.assertEqual(self.publisher.text_revision(q, d["webpSha256"]), d["questionRevision"])
        self.assertEqual(d["questionRevision"], a["source"].get("sourceImageTranscriptSha256", a["source"]["questionRevision"]))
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

    def native_document_and_negative_content(self):
        d = self.doc
        p = self.publisher
        self.assertEqual(p.review_document(ROOT, 114, self.issuer, self.qid)[0], d)
        self.assertIsNone(p.review_document(ROOT, 114, self.issuer, "114-00-E-13"))
        self.assertTrue(p.teaching_content_complete(d["content"], "英文", self.question["officialFinalAnswer"],
                                                    envelope_calculation_reviewed=d["calculationReviewed"]))
        altered = copy.deepcopy(d)
        altered["content"]["optionExplanations"]["A"]["reason"] = "unbound change"
        self.assertNotEqual(composed(altered), d["composedTeachingSha256"])
        altered = dict(d, questionRevision="0" * 64)
        self.assertNotEqual(composed(altered), d["composedTeachingSha256"])

    def no_independent_or_release_attestation(self):
        d = self.doc
        self.assertIs(d["independentAiContentReviewed"], False)
        self.assertIs(d["studentReleaseApproved"], False)
        self.assertEqual(d["sourceAuthorPlatformIdentity"], "UNVERIFIED")
        self.assertIsNone(d["sourceAuthorSessionId"])
        self.assertIsNone(d["reviewerSessionId"])


if __name__ == "__main__":
    unittest.main()
