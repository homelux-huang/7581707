"""V1.1 DESIGN-ONLY synthetic test harness. NOT imported by a production gate.

This module must never authorize real review, trust, readiness or release.
Synthetic authority inputs illustrate later verifier requirements only.
"""
import copy
import re
import unittest

ALLOWED = frozenset((
    "114-00-E-11", "114-00-E-07", "114-00-E-12",
    "115-00-MB-21", "115-00-MB-22", "115-00-MB-23",
    "115-00-MB-20", "115-00-MB-24", "115-00-MB-25",
))
HEX40 = re.compile(r"[0-9a-f]{40}\\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\\Z")
MATERIAL_KEYS = {
    "sourceCommit": HEX40, "questionRevision": HEX64,
    "webpSha256": HEX64, "teachingEvidenceGitBlob": HEX40,
    "teachingEvidenceSha256": HEX64, "teachingDigest": HEX64,
    "officialEvidenceSha256": HEX64,
    "g2GitBlob": HEX40, "g3GitBlob": HEX40, "g5GitBlob": HEX40,
}
def synthetic_candidate():
    return {
        "schemaVersion": "HISTORICAL_AUTHOR_PROVENANCE_EXCEPTION_V1_1",
        "questionId": "114-00-E-11", "historicalAuthorIdentityStatus": "UNVERIFIED",
        "originalAuthorSessionId": None,
        "historicalMaterial": {key: ("a" * 40 if pattern is HEX40 else "b" * 64)
                               for key, pattern in MATERIAL_KEYS.items()},
        "historicalReturnRefs": [6393689556],
        "e1": {"principal": "independent-e1", "execution": "external-run-1",
               "rawInputSha256": "c" * 64, "rawOutputSha256": "d" * 64,
               "authorityVerified": True, "sealedBeforeComparison": True,
               "findings": {option: option + " detailed independent reasoning" for option in "ABCD"}},
        "e2": {"principal": "independent-e2", "execution": "external-run-2",
               "rawInputSha256": "c" * 64, "rawOutputSha256": "e" * 64,
               "authorityVerified": True, "sealedBeforeComparison": True,
               "findings": {option: option + " detailed independent second opinion" for option in "ABCD"}},
        "security": {"independentPrincipal": "security-auditor", "verified": True},
        "owner": {"verified": True, "perQuestionExplicit": True},
        "externalEvidenceVerified": True,
        "protectedMainVerified": True,
        "sourceBytesVerified": True,
        "officialAnswerVerified": True,
        "fullMB20ImageVerified": True,
        "fullMB23TableVerified": True,
        "g6RealFirstResponseVerified": True,
        "g7SeparateVerified": True,
        "g8Original16Verified": True,
        "pagesSameShaVerified": True,
        "legacyFiveUntouched": True,
        "actualPolicyActivated": False,
        "receiptStatus": "PROPOSED_ONLY",
    }

def design_evidence_complete(record):
    """Structural synthetic example only: never consults real external authorities."""
    if not isinstance(record, dict) or record.get("schemaVersion") != "HISTORICAL_AUTHOR_PROVENANCE_EXCEPTION_V1_1":
        return False
    qid = record.get("questionId")
    if qid not in ALLOWED or record.get("historicalAuthorIdentityStatus") != "UNVERIFIED":
        return False
    if record.get("originalAuthorSessionId") is not None:
        return False
    m = record.get("historicalMaterial")
    if not isinstance(m, dict) or any(not isinstance(m.get(k), str) or not pattern.fullmatch(m[k])
                                     for k, pattern in MATERIAL_KEYS.items()):
        return False
    refs = record.get("historicalReturnRefs")
    if not isinstance(refs, list) or not refs or any(type(x) is not int or x <= 0 for x in refs):
        return False
    e1, e2 = record.get("e1"), record.get("e2")
    if not isinstance(e1, dict) or not isinstance(e2, dict):
        return False
    for item in (e1, e2):
        if item.get("authorityVerified") is not True or item.get("sealedBeforeComparison") is not True:
            return False
        if not isinstance(item.get("principal"), str) or not isinstance(item.get("execution"), str):
            return False
        if not all(isinstance(item.get(k), str) and HEX64.fullmatch(item[k])
                   for k in ("rawInputSha256", "rawOutputSha256")):
            return False
        f = item.get("findings")
        if (not isinstance(f, dict) or set(f) != set("ABCD")
                or any(not isinstance(f[k], str) or len(f[k]) < 20 for k in "ABCD")):
            return False
    if (e1["principal"] == e2["principal"] or e1["execution"] == e2["execution"]
            or e1["rawOutputSha256"] == e2["rawOutputSha256"]):
        return False
    if e1["rawInputSha256"] != e2["rawInputSha256"]:
        return False
    sec = record.get("security")
    if not isinstance(sec, dict) or sec.get("verified") is not True:
        return False
    if sec.get("independentPrincipal") in (e1["principal"], e2["principal"], None):
        return False
    own = record.get("owner")
    if not isinstance(own, dict) or own.get("verified") is not True or own.get("perQuestionExplicit") is not True:
        return False
    for name in ("externalEvidenceVerified", "protectedMainVerified", "sourceBytesVerified",
                 "officialAnswerVerified", "fullMB20ImageVerified", "fullMB23TableVerified",
                 "g6RealFirstResponseVerified", "g7SeparateVerified", "g8Original16Verified",
                 "pagesSameShaVerified", "legacyFiveUntouched"):
        if record.get(name) is not True:
            return False
    return record.get("actualPolicyActivated") is False and record.get("receiptStatus") == "PROPOSED_ONLY"

def authorize_student_release(_record):
    """Permanently refuse. Production admission deliberately NOT implemented."""
    return False

class DesignContractTests(unittest.TestCase):
    def test_p01_synthetic_complete_is_only_design_complete(self):
        r = synthetic_candidate()
        self.assertTrue(design_evidence_complete(r))
        self.assertFalse(authorize_student_release(r))

    def test_p02_nine_explicit_qids_only(self):
        for qid in ALLOWED:
            r = synthetic_candidate()
            r["questionId"] = qid
            self.assertTrue(design_evidence_complete(r))

    def test_p03_non_production_even_when_indicators_true(self):
        r = synthetic_candidate()
        self.assertFalse(authorize_student_release(r))

    def test_p04_version_matches_synthetic_fixture(self):
        r = synthetic_candidate()
        r["historicalMaterial"]["teachingDigest"] = "f" * 64
        self.assertTrue(design_evidence_complete(r))
        self.assertFalse(authorize_student_release(r))

    def test_p05_legacy_five_never_extended_by_design(self):
        self.assertFalse(any(x.startswith("115-00-MB-0") for x in ALLOWED))
        self.assertFalse(authorize_student_release(synthetic_candidate()))

    def test_n01_to_n24_fail_closed_structural_examples(self):
        def mutate(r, number):
            m = r["historicalMaterial"]
            if number == 1: r["originalAuthorSessionId"] = "invented-session"
            elif number == 2: r["historicalAuthorIdentityStatus"] = "GITHUB_ACTOR_VERIFIED"
            elif number == 3: r["historicalReturnRefs"] = []
            elif number == 4: r["e2"]["execution"] = r["e1"]["execution"]
            elif number == 5: r["e2"] = None
            elif number == 6: r["e1"]["rawOutputSha256"] = "invalid"
            elif number == 7: m["teachingDigest"] = "changed"
            elif number == 8: m["questionRevision"] = "changed"
            elif number == 9: m["webpSha256"] = "changed"
            elif number == 10: r["fullMB23TableVerified"] = False
            elif number == 11: r["fullMB20ImageVerified"] = False
            elif number == 12: r["officialAnswerVerified"] = False
            elif number == 13: r["g6RealFirstResponseVerified"] = False
            elif number == 14: r["g7SeparateVerified"] = False
            elif number == 15: r["g8Original16Verified"] = False
            elif number == 16: r["sourceBytesVerified"] = False
            elif number == 17: r["protectedMainVerified"] = False
            elif number == 18: r["legacyFiveUntouched"] = False
            elif number == 19: r["questionId"] = "115-00-MB-01"
            elif number == 20: r["externalEvidenceVerified"] = False
            elif number == 21: r["e1"]["findings"]["A"] = ""
            elif number == 22: r["pagesSameShaVerified"] = False
            elif number == 23: r["owner"]["perQuestionExplicit"] = False
            elif number == 24: r["security"]["verified"] = False
        for number in range(1, 25):
            with self.subTest(negative_case=number):
                r = copy.deepcopy(synthetic_candidate())
                mutate(r, number)
                self.assertFalse(design_evidence_complete(r))
                self.assertFalse(authorize_student_release(r))

    def test_additional_independence_and_replay_negatives(self):
        for mode in ("principal", "rawOutputSha256", "sealedBeforeComparison", "rawInputSha256"):
            with self.subTest(mode=mode):
                r = synthetic_candidate()
                r["e2"][mode] = (r["e1"][mode] if mode != "sealedBeforeComparison" else False)
                if mode == "rawInputSha256":
                    r["e2"][mode] = "9" * 64
                self.assertFalse(design_evidence_complete(r))

if __name__ == "__main__":
    unittest.main()
