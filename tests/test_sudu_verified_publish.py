"""Automated final-release admission tests: empty QA is not a green light."""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts import sudu_verified_publish as v

class FrozenE11TeachingTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("WORK_G8_FROZEN_SOURCE"), "frozen QA checkout required")
    def test_original_e11_g5_bytes_and_teaching_digest_unchanged(self):
        path=Path(os.environ["WORK_G8_FROZEN_SOURCE"])/(
            "sudu/data/processed/114/review-evidence/114-00-E-11-teaching-publisher-20261113.json")
        raw=path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         "67f15c7afd096d379b96b42cd30f7032ae3e6a2a58bf9e94f7aff0fbf879001b")
        issuer=json.loads(raw)
        content=issuer["content"]
        from scripts import sudu_independent_review_gate as gate
        canonical=gate.canonical(content)
        self.assertEqual(gate.digest(canonical),
                         "ade6afe6e6791c632f566fc3612dca7d66d06f16d33e0cfdc37fc58c8b75ebdb")
        self.assertIs(issuer["calculationReviewed"],True)
        self.assertNotIn("calculationReviewed",content)
        self.assertFalse(v.teaching_content_complete(content,"英文","A"))
        self.assertTrue(v.teaching_content_complete(content,"英文","A",
                            envelope_calculation_reviewed=issuer["calculationReviewed"]))
        self.assertEqual(gate.canonical(content),canonical)
        self.assertEqual(path.read_bytes(),raw)


@unittest.skipUnless(os.environ.get("SUDU_PR14_FROZEN_SOURCE"),
                     "explicit frozen PR14 QA checkout required")
class FrozenVisualCorpusTests(unittest.TestCase):
    def test_all_pinned_legacy_reports_and_real_batch_images(self):
        root = Path(os.environ["SUDU_PR14_FROZEN_SOURCE"]).resolve()
        expected = {
            "sudu/data/processed/114/QA_114_EN_Q06_Q20_SHA_BOUND_DIRECT_VISUAL_20261023.json": 15,
            "sudu/data/processed/115/QA_115_C_Q06_Q11_15_DIRECT_VISUAL_20261023.json": 7,
            "sudu/data/processed/114/VISUAL_QA_BATCH_01_2026-10-22.json": 9,
            "sudu/data/processed/115/VISUAL_QA_BATCH_03_2026-10-22.json": 2,
            "sudu/DEMO_VISUAL_QA.md": 30,
            "sudu/data/processed/115/VISUAL_QA_2026-10-22.json": 46,
            "sudu/data/processed/115/VISUAL_QA_2026-10-22_B2.json": 60,
        }
        found = {ref: [] for ref in expected}
        for year in (114, 115):
            manifest = v.read(root / f"sudu/data/processed/{year}/webp-manifest.json")
            shared = manifest["sharedMaterialCrops"]
            if isinstance(shared, dict):
                shared = list(shared.values())
            for item in manifest["items"] + shared:
                ref = (item.get("visualReviewEvidence") or {}).get("reference")
                if ref in found:
                    found[ref].append(item)
        for ref, count in expected.items():
            with self.subTest(reference=ref):
                rows = found[ref]
                self.assertEqual(len(rows), count)
                ids = [item.get("questionId") or item.get("sharedMaterialId") for item in rows]
                self.assertEqual(len(set(ids)), count)
                passed = []
                for item, qid in zip(rows, ids):
                    with self.subTest(qid=qid):
                        self.assertEqual(item["qaStatus"], "PASS")
                        self.assertTrue(v.visual_certificate(root, item, qid), (ref, qid))
                        passed.append(qid)
                self.assertEqual(len(passed), count)
                print(f"FROZEN VISUAL CORPUS {ref}: {len(passed)}/{count} PASS")
        self.assertEqual(sum(expected.values()), 169)
        aliases = set()
        for ref in list(expected)[:2]:
            document = v.read(root / ref)
            for row in document.get("items", []) + document.get("sharedMaterials", []):
                criteria = row["criteria"]
                for complete, isolated in (
                        ("complete_stem", "no_neighboring_question"),
                        ("complete_stem", "no_other_question"),
                        ("shared_passage_both_sections_complete", "no_adjacent_question")):
                    if criteria.get(complete) is True and criteria.get(isolated) is True:
                        aliases.add((complete, isolated))
        self.assertEqual(len(aliases), 3)


class VerifiedPublicationTests(unittest.TestCase):
    def setUp(self):
        self.q = {
            "questionId":"115-09-2-27","year":115,"paperCode":"09-2",
            "originalQuestionNumber":27,"subject":"經濟學",
            "question":"買兩份各30元的點心，總花費多少？",
            "options":["30","60","90","120"],
            "officialFinalAnswer":"B","answerVerified":True,"officialCorrectionChecked":True,
            "questionVerified":True,"textQaStatus":"PASS","teachingQaStatus":"PASS","uiQaStatus":"PASS",
            "studentReleaseApproved":True,
            "questionProvenance":{"officialPdfSha256":"a"*64,"pixelSourceSha256":"b"*64},
            "answerProvenance":{"officialPdfSha256":"c"*64},
            "teaching":{
                "teacherSummary":"依題目條件，數量乘單價","elementarySummary":"每個三十，買兩個就加兩次",
                "memory":"單價乘數量","concept":"乘法","extension":"也能用重複加法",
                "source":"高職課本｜頁數待核對",
                "optionExplanations":{l:{"teacher":"代回題目驗算","elementary":"一個一個數","reason":"與題意比較"} for l in "ABCD"},
                "calculationReviewed":True,"hasExamCalculation":True,
                "examCalculation":{"given":["2份","每份30元"],"formulaUse":"總價＝單價×數量",
                    "substitution":["30元×2"],"steps":["30＋30＝60"],"result":"60",
                    "unit":"元","option":"B"},
            },
            "teachingQaEvidence":{"reviewer":"reviewer","reviewedAt":"2026-10-22",
                                  "evidencePath":"audit.md","allFourOptionsReviewed":True,
                                  "calculationReviewed":True},
        }
        self.revision=v.text_revision(self.q,"d"*64)
        self.q["textQaEvidence"]={"questionRevision":self.revision,"sourceImageSha256":"b"*64,
                                  "reviewer":"reviewer","reviewedAt":"2026-10-22","evidencePath":"ocr-audit.md"}
        self.q["officialFinalQaEvidence"]={"answerPdfSha256":"c"*64,"finalCorrectionsReviewed":True,
                                           "reviewer":"reviewer","reviewedAt":"2026-10-22","evidencePath":"official-audit.md"}
        self.q["independentSolve"]={"solvedWithoutOfficialAnswer":True,"officialAnswerHiddenDuringSolve":True,
                 "questionRevision":self.revision,"solvedAt":"2026-10-22","solver":"independent-model",
                 "reasoning":"Two units at 30 each make 60","auditEvidencePath":"blind-solve.md","answer":"B"}

    def test_canonical_subject_split(self):
        self.assertEqual(v.stable(self.q,115),("115-09-2-27","經濟學"))
        self.assertEqual(v.subject_for(114,"09-1",26),"數位科技")
        self.assertIsNone(v.stable(self.q,114))

    def test_independent_answer_mismatch_not_approved(self):
        self.assertEqual(v.independently_solved(self.q,self.revision),"matched")
        self.q["independentSolve"]["answer"]="C"
        self.assertEqual(v.independently_solved(self.q,self.revision),"mismatch")
        self.q["independentSolve"]["solvedWithoutOfficialAnswer"]=False
        self.assertEqual(v.independently_solved(self.q,self.revision),"not_checked")

    def test_version_change_invalidates_answer(self):
        self.q["question"]="changed prompt"
        self.assertEqual(v.independently_solved(self.q,v.text_revision(self.q,"d"*64)),"not_checked")

    def test_calculation_only_when_really_calculated(self):
        self.assertTrue(v.teaching_complete(self.q,"經濟學","B"))
        public=v.public_question(self.q,115,"經濟學","data/approved/webp/115/test.webp")
        self.assertTrue(public["examCalculation"]["hasExamCalculation"])
        self.assertIn("代入：30元×2",public["examCalculation"]["lines"])
        self.q["teaching"]["hasExamCalculation"]=False
        self.assertFalse(v.teaching_complete(self.q,"經濟學","B"))
        self.q["teaching"]["examCalculation"]=None
        self.assertTrue(v.teaching_complete(self.q,"經濟學","B"))
        self.assertIsNone(v.public_question(self.q,115,"經濟學","x.webp")["examCalculation"])

    def test_envelope_attestation_is_narrow_and_not_inline_authority(self):
        lesson=copy.deepcopy(self.q["teaching"])
        lesson.pop("calculationReviewed")
        # Math lessons still require their nested attestation and full payload.
        self.assertFalse(v.teaching_content_complete(lesson,"經濟學","B",
                                    envelope_calculation_reviewed=True))
        lesson.update(hasExamCalculation=False,examCalculation=None)
        self.q["teaching"]=lesson
        self.assertFalse(v.teaching_complete(self.q,"經濟學","B"))
        self.assertTrue(v.teaching_complete(self.q,"經濟學","B",native_g5_applied=True))
        for invalid in (False,None,1,"true"):
            with self.subTest(invalid=invalid):
                self.assertFalse(v.teaching_content_complete(lesson,"經濟學","B",
                                            envelope_calculation_reviewed=invalid))
                self.assertFalse(v.teaching_content_complete({**lesson,"calculationReviewed":invalid},
                                            "經濟學","B",envelope_calculation_reviewed=True))
        for conflicting in (False,0,{},[],{"result":"30"}):
            with self.subTest(conflicting=conflicting):
                self.assertFalse(v.teaching_content_complete({**lesson,"examCalculation":conflicting},
                                            "經濟學","B",envelope_calculation_reviewed=True))
        for absent in ("hasExamCalculation","examCalculation"):
            with self.subTest(absent=absent):
                self.assertFalse(v.teaching_content_complete(
                    {k:x for k,x in lesson.items() if k!=absent},"經濟學","B",
                    envelope_calculation_reviewed=True))

    def test_answer_and_ocr_require_independent_evidence(self):
        self.assertEqual(v.source_proof(self.q,True,True,self.revision),(True,True))
        self.assertEqual(v.source_proof(self.q,False,True,self.revision),(False,True))
        self.q["answerVerified"]=False
        self.assertFalse(v.source_proof(self.q,True,True,self.revision)[1])

    def test_public_serialization_rejects_incomplete_options(self):
        self.q["teaching"]["optionExplanations"].pop("D")
        self.assertFalse(v.teaching_complete(self.q,"經濟學","B"))

    def test_image_preview_certificate_is_not_answer_qa(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rel = "sudu/data/processed/114/visual-review.json"
            path = root / rel
            qid = "114-00-C-02"
            image = {
                "sourcePagePath": "sudu/data/original/114/00-C/page.webp",
                "reviewedWebpPath": f"sudu/data/processed/114/webp-v1/00-C/{qid}.webp",
                "cropPixels": [90, 150, 1310, 480],
            }
            self._real_visual_fixture(root, image)
            record = {"questionId": qid, "result": "PASS",
                      "webpPath": image["reviewedWebpPath"],
                      "webpSha256": image["reviewedWebpSha256"],
                      "sourcePagePath": image["sourcePagePath"],
                      "sourceSha256": image["sourcePageSha256"],
                      "cropPixels": image["cropPixels"]}
            path.write_text(json.dumps({"year": 114, "records": [record]}))
            raw = path.read_bytes()
            pinned = hashlib.sha256(raw).hexdigest()
            item = {"sha256": record["webpSha256"], "output": record["webpPath"],
                    "source": record["sourcePagePath"], "sourceSha256": record["sourceSha256"],
                    "crop": record["cropPixels"], "sourceSize": [1400, 1981],
                    "outputSize": [1220, 330], "visualReviewEvidence": {
                        "reference": rel, "reviewedSha256": record["webpSha256"]}}
            self.assertFalse(v.visual_certificate(root, item, qid))
            item["visualReviewEvidence"]["referenceSha256"] = pinned
            self.assertFalse(v.visual_certificate(root, item, qid))
            # A synthetic pin is unit-test-only; the real pins are exercised
            # by FrozenVisualCorpusTests against the exact frozen QA checkout.
            with patch.dict(v._HISTORICAL_LEGACY_RECORDS, {rel: pinned}):
                self.assertTrue(v.visual_certificate(root, item, qid))
                item["visualReviewEvidence"].pop("referenceSha256")
                self.assertTrue(v.visual_certificate(root, item, qid))
                for field in ("source", "sourceSha256", "crop"):
                    bad = copy.deepcopy(item)
                    bad.pop(field)
                    self.assertFalse(v.visual_certificate(root, bad, qid))
                for field, value in (("sourceSha256", "0"*64),
                                     ("crop", [90, 151, 1310, 481]),
                                     ("outputSize", [1220, 331])):
                    bad = copy.deepcopy(item)
                    bad[field] = value
                    self.assertFalse(v.visual_certificate(root, bad, qid))
                other = path.with_name("new.json")
                other.write_bytes(raw)
                bad = copy.deepcopy(item)
                bad["visualReviewEvidence"]["reference"] = str(other.relative_to(root))
                self.assertFalse(v.visual_certificate(root, bad, qid))
                item["visualReviewEvidence"]["referenceSha256"] = "0"*64
                self.assertFalse(v.visual_certificate(root, item, qid))
                changed = {**record, "result": "PENDING"}
                path.write_text(json.dumps({"year": 114, "records": [changed]}))
                changed_hash = hashlib.sha256(path.read_bytes()).hexdigest()
                item["visualReviewEvidence"]["referenceSha256"] = changed_hash
                self.assertFalse(v.visual_certificate(root, item, qid))
                with patch.dict(v._HISTORICAL_LEGACY_RECORDS, {rel: changed_hash}):
                    self.assertFalse(v.visual_certificate(root, item, qid))
                path.write_bytes(raw)
                item["visualReviewEvidence"]["referenceSha256"] = pinned
                self.assertTrue(v.visual_certificate(root, item, qid))

    def test_visual_certificate_rejects_duplicate_json_keys_at_any_depth(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rel = "sudu/data/processed/115/evidence.json"
            path = root / rel
            qid = "115-00-C-06"
            row = {"questionId": qid, "result": "PASS",
                   "sourcePagePath": "sudu/data/original/115/00-C/page.webp",
                   "reviewedWebpPath": f"sudu/data/processed/115/webp-v2/00-C/{qid}.webp",
                   "cropPixels": [90, 150, 1310, 480],
                   "criteria": {"complete_stem": True, "no_other_question": True}}
            self._real_visual_fixture(root, row)
            doc = {"year": 115, "reviewer": "unit test", "reviewedAt": "2026-10-23",
                   "items": [row], "sharedMaterials": []}
            raw = json.dumps(doc)
            item = {"sha256": row["reviewedWebpSha256"], "output": row["reviewedWebpPath"],
                    "source": row["sourcePagePath"], "sourceSha256": row["sourcePageSha256"],
                    "crop": row["cropPixels"], "sourceSize": [1400, 1981],
                    "outputSize": [1220, 330], "visualReviewEvidence": {
                        "reference": rel, "reviewedSha256": row["reviewedWebpSha256"]}}
            def check(payload, expected):
                path.write_text(payload)
                item["visualReviewEvidence"]["referenceSha256"] = hashlib.sha256(
                    path.read_bytes()).hexdigest()
                self.assertEqual(v.visual_certificate(root, item, qid), expected)
            check(raw, True)
            for key, good_value, bad_value in (
                    ("items", [row], [{**row, "result": "FAIL"}]),
                    ("sharedMaterials", [], []),
                    ("year", 115, 114),
                    ("questionId", qid, "115-00-C-07"),
                    ("result", "PASS", "FAIL"),
                    ("criteria", row["criteria"], {"complete_stem": False}),
                    ("complete_stem", True, False)):
                original = json.dumps(key) + ": " + json.dumps(good_value)
                other = json.dumps(key) + ": " + json.dumps(bad_value)
                self.assertIn(original, raw)
                for pair in (other + ", " + original, original + ", " + other):
                    with self.subTest(key=key, pair_order=pair[:70]):
                        check(raw.replace(original, pair, 1), False)
            check(raw[:-1] + ', "extra": {"x": 1, "x": 1}}', False)
            check(raw.replace('"result": "PASS"',
                              '"result": "FAIL", "res\\u0075lt": "PASS"', 1), False)
            # Preserve the original mixed-schema and wrong-key collision negatives.
            check(json.dumps({**doc, "records": [{"questionId": qid, "result": "FAIL"}]}), False)
            check(json.dumps({**doc, "sharedMaterials": [{**row, "result": "FAIL"}]}), False)
            check(json.dumps({**doc, "items": [{**row, "sharedMaterialId": qid}]}), False)
            check(json.dumps({**doc, "items": [{**row, "result": "FAIL"}]}), False)
            check(raw, True)

    def _real_visual_fixture(self, root, row):
        from PIL import Image
        source = root / row["sourcePagePath"]
        output = root / row["reviewedWebpPath"]
        source.parent.mkdir(parents=True, exist_ok=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        page = Image.new("RGB", (1400, 1981), "white")
        page.save(source, format="WEBP", lossless=True)
        page.crop(row["cropPixels"]).save(output, format="WEBP", lossless=True)
        row["sourcePageSha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
        row["reviewedWebpSha256"] = hashlib.sha256(output.read_bytes()).hexdigest()

    def test_20261023_question_and_shared_batch_certificate_is_image_only(self):
        import json
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            rel="sudu/data/processed/115/QA_115_VISUAL.json"
            p=root/rel
            p.parent.mkdir(parents=True)
            qid="115-00-C-06"
            shared_id="115-00-C-SHARED-11-15"
            def record(identity, shared=False):
                return {
                    ("sharedMaterialId" if shared else "questionId"):identity,
                    "result":"PASS","reviewedWebpSha256":"a"*64,
                    "reviewedWebpPath":f"sudu/data/processed/115/webp-v2/{'shared' if shared else '00-C'}/{identity}.webp",
                    "sourcePagePath":"sudu/data/original/115/00-C/page.webp",
                    "sourcePageSha256":"b"*64,"cropPixels":[90,150,1310,480],
                    "reviewedAt":"2026-10-23","reviewer":"ChatGPT assistant",
                    "criteria": (
                        {"shared_passage_both_sections_complete":True,
                         "no_adjacent_question":True}
                        if shared else
                        {"complete_stem":True,"no_neighboring_question":True})
                }
            q=record(qid)
            shared=record(shared_id,True)
            self._real_visual_fixture(root, q)
            self._real_visual_fixture(root, shared)
            p.write_text(json.dumps({"year":115,"items":[q],"sharedMaterials":[shared]}))
            def item(row):
                return {"sha256":row["reviewedWebpSha256"],"output":row["reviewedWebpPath"],
                        "source":row["sourcePagePath"],"sourceSha256":row["sourcePageSha256"],
                        "crop":row["cropPixels"],"sourceSize":[1400,1981],
                        "outputSize":[row["cropPixels"][2]-row["cropPixels"][0],
                                      row["cropPixels"][3]-row["cropPixels"][1]],
                        "visualReviewEvidence":{
                            "reference":rel,"reviewedSha256":row["reviewedWebpSha256"]}}
            self.assertTrue(v.visual_certificate(root,item(q),qid))
            self.assertTrue(v.visual_certificate(root,item(shared),shared_id))
            sha_bound = item(q)
            sha_bound["visualReviewEvidence"]["referenceSha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertTrue(v.visual_certificate(root,sha_bound,qid))
            self.assertFalse(v.visual_certificate(root,item(q),"115-00-C-07"))
            wrong=item(q);wrong["sha256"]="f"*64
            self.assertFalse(v.visual_certificate(root,wrong,qid))
            wrong=item(q);wrong["crop"]=[91,150,1310,480]
            self.assertFalse(v.visual_certificate(root,wrong,qid))
            q["criteria"]["no_neighboring_question"]=False
            p.write_text(json.dumps({"year":115,"items":[q],"sharedMaterials":[shared]}))
            self.assertFalse(v.visual_certificate(root,item(q),qid))
            self.assertTrue(v.visual_certificate(root,item(shared),shared_id))
            p.write_text("null")
            self.assertFalse(v.visual_certificate(root,item(q),qid))

    def test_20261023_batch_certificate_rejects_malformed_or_conflicting_rows(self):
        import copy, json
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            rel="sudu/data/processed/115/QA_115_VISUAL.json"
            p=root/rel
            p.parent.mkdir(parents=True)
            qid="115-00-C-06"
            shared_id="115-00-C-SHARED-11-15"
            def record(identity, shared=False):
                return {
                    ("sharedMaterialId" if shared else "questionId"):identity,
                    "result":"PASS","reviewedWebpSha256":"a"*64,
                    "reviewedWebpPath":f"sudu/data/processed/115/webp-v2/{'shared' if shared else '00-C'}/{identity}.webp",
                    "sourcePagePath":"sudu/data/original/115/00-C/page.webp",
                    "sourcePageSha256":"b"*64,"cropPixels":[90,150,1310,480],
                    "reviewedAt":"2026-10-23","reviewer":"ChatGPT assistant",
                    "criteria": (
                        {"shared_passage_both_sections_complete":True,
                         "no_adjacent_question":True,"legible":True}
                        if shared else
                        {"complete_stem":True,"no_other_question":True,
                         "readable":True})
                }
            def item(row):
                return {"sha256":row["reviewedWebpSha256"],"output":row["reviewedWebpPath"],
                        "source":row["sourcePagePath"],"sourceSha256":row["sourcePageSha256"],
                        "crop":row["cropPixels"],"sourceSize":[1400,1981],
                        "outputSize":[row["cropPixels"][2]-row["cropPixels"][0],
                                      row["cropPixels"][3]-row["cropPixels"][1]],
                        "visualReviewEvidence":{
                            "reference":rel,"reviewedSha256":row["reviewedWebpSha256"]}}
            def write(items, shared_materials):
                p.write_text(json.dumps({"year":115,"items":items,
                                         "sharedMaterials":shared_materials}))
            q=record(qid)
            shared=record(shared_id,True)
            self._real_visual_fixture(root, q)
            self._real_visual_fixture(root, shared)
            write([q],[shared])
            self.assertTrue(v.visual_certificate(root,item(q),qid))
            self.assertTrue(v.visual_certificate(root,item(shared),shared_id))

            # Missing provenance on both sides must not pass as None == None,
            # and malformed SHA/crop values must be rejected before comparison.
            for row_field,item_field in (("sourcePagePath","source"),
                                         ("sourcePageSha256","sourceSha256"),
                                         ("cropPixels","crop")):
                with self.subTest(missing=row_field):
                    bad=copy.deepcopy(q); bad.pop(row_field)
                    bad_item=item(q); bad_item.pop(item_field)
                    write([bad],[shared])
                    self.assertFalse(v.visual_certificate(root,bad_item,qid))
            for row_field,item_field,value in (
                    ("sourcePageSha256","sourceSha256","not-a-sha"),
                    ("cropPixels","crop",[90,150,90,480]),
                    ("cropPixels","crop",["90",150,1310,480])):
                with self.subTest(malformed=(row_field,value)):
                    bad=copy.deepcopy(q); bad[row_field]=value
                    bad_item=item(q); bad_item[item_field]=value
                    write([bad],[shared])
                    self.assertFalse(v.visual_certificate(root,bad_item,qid))

            # Required criteria are checked by name, not just truthiness.
            for criteria in ({"typo":True},
                             {"complete_stem":True},
                             {"no_other_question":True},
                             {"complete_stem":True,"no_neighboring_question":True,
                              "extra_check":False}):
                with self.subTest(criteria=criteria):
                    bad=copy.deepcopy(q); bad["criteria"]=criteria
                    write([bad],[shared])
                    self.assertFalse(v.visual_certificate(root,item(q),qid))

            # A question cannot be certified by sharedMaterials, and a shared
            # material cannot be certified by items.
            cross_q=record(qid,True)
            write([],[cross_q])
            self.assertFalse(v.visual_certificate(root,item(q),qid))
            cross_shared=record(shared_id,False)
            write([cross_shared],[])
            self.assertFalse(v.visual_certificate(root,item(shared),shared_id))

            # Duplicate rows for one identity fail closed, whether the extra
            # row conflicts with the PASS or repeats it.
            failed=copy.deepcopy(q); failed["result"]="FAIL"
            for rows in ([q,failed],[failed,q],[q,copy.deepcopy(q)]):
                with self.subTest(duplicate_results=[r["result"] for r in rows]):
                    write(rows,[shared])
                    self.assertFalse(v.visual_certificate(root,item(q),qid))

    def test_image_geometry_decodes_a_valid_boundary_crop(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ident = "115-00-C-06"
            row = {"sourcePagePath": "sudu/data/original/115/00-C/page.webp",
                   "reviewedWebpPath": f"sudu/data/processed/115/webp-v2/00-C/{ident}.webp",
                   "cropPixels": [1380, 1960, 1400, 1981]}
            self._real_visual_fixture(root, row)
            item = {"source": row["sourcePagePath"], "sourceSha256": row["sourcePageSha256"],
                    "output": row["reviewedWebpPath"], "sha256": row["reviewedWebpSha256"],
                    "crop": row["cropPixels"], "sourceSize": [1400, 1981],
                    "outputSize": [20, 21]}
            self.assertTrue(v._visual_geometry(root, item, ident, {}))
            # Missing historical dimensions are decoded rather than guessed.
            item.pop("sourceSize")
            item.pop("outputSize")
            self.assertTrue(v._visual_geometry(root, item, ident, {}))
            for crop in (None, [], [0, 0, 0, 1], [1, 1, 2.0, 2], [False, 0, 5, 5]):
                with self.subTest(invalid_coordinate_type=type(crop)):
                    self.assertFalse(v._visual_crop(crop))

    def test_importer_sha_revokes_stale_schema_snapshots(self):
        import hashlib
        provenance=v.publication_provenance("f"*40, "e"*64)
        self.assertEqual(provenance["commit"], "f"*40)
        self.assertEqual(provenance["sourceTreeSignature"], "e"*64)
        self.assertEqual(provenance["publisherCodeSha256"],
                         hashlib.sha256(Path(v.__file__).read_bytes()).hexdigest())

    def test_zero_does_not_mean_year_complete(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for year in (114,115):
                v.dump(root/f"sudu/data/approved/{year}.json",{"year":year,"expected":205,"questions":[],"approvedCount":0})
            for year in (114,115):
                v.dump(root/f"sudu/data/approved/preview/{year}.json",{
                    "schemaVersion":1,"year":year,"expected":205,
                    "imagePreviewCount":0,"questions":[]
                })
            v.dump(root/"sudu/data/approved/progress.json",{
                "years":{"114":{"approvedCount":0,"imagePreviewCount":0},
                         "115":{"approvedCount":0,"imagePreviewCount":0}}
            })
            self.assertIsNotNone(v.site_check(root))

    def test_114_115_aliases_and_cross_question_path_traversal(self):
        self.assertEqual(v.image_sha({"assets":{"sha256":"e"*64}}),"e"*64)
        self.assertEqual(v.pdf_sha({"questionProvenance":{"pdfSha256":"a"*64}},"question"),"a"*64)
        self.assertTrue(v.asset_rel_ok("sudu/data/processed/115/webp-v2/09-2/115-09-2-27.webp",115,"115-09-2-27","single"))
        self.assertFalse(v.asset_rel_ok("sudu/data/processed/115/webp-v2/09-2/115-09-2-28.webp",115,"115-09-2-27","single"))
        self.assertFalse(v.asset_rel_ok("../../private/secrets.webp",115,"115-09-2-27","single"))
        self.assertFalse(v.asset_rel_ok("sudu/data/processed/114/webp-v1/09-2/114-09-2-27.webp",115,"115-09-2-27","single"))
        self.assertEqual(v.shared_material_ids({"sharedMaterialId":"115-00-C-SHARED-11-15"}),("115-00-C-SHARED-11-15",))
        self.assertEqual(v.shared_material_ids({"assets":{"sharedMaterialIds":["114-09-2-SHARED-1-2"]}}),("114-09-2-SHARED-1-2",))


class PerQuestionOfficialCorrectionScopeTests(unittest.TestCase):
    """Prove correction papers fail closed; other questions are not blocked."""

    def fixture(self,root,confirmation=True):
        p=root/"sudu/data/processed/115"
        p.mkdir(parents=True,exist_ok=True)
        official_sha="b0a3f02ce083442ce67f48eb7355aa245d43199bc86677862c0861e0e8027133"
        v.dump(p/"official-confirmation-status.json",{
            "schemaVersion":1,"year":115,
            "source":"https://web1.tcte.edu.tw/EXAM/115_4y/",
            "confirmations":{
                "00-MB":{"officialStatus":"no_objection_submitted",
                         "revisionDocumentContent":"not_applicable"},
                "09-2":{"officialStatus":"question_or_answer_confirmation_document_exists",
                        "revisionDocumentContent":"SHA_BOUND_OFFICIAL_PDF_ALL_PAGES_REVIEWED",
                        "revisionDocumentSha256":official_sha,"revisionDocumentPages":3}
            },
            "officialNoticeEvidencePath":"sudu/data/processed/115/QA_115_TCTE_OFFICIAL_CONFIRMATION_PDFS_20261023.json"
        })
        if confirmation:
            v.dump(p/"QA_115_TCTE_OFFICIAL_CONFIRMATION_PDFS_20261023.json",{
                "schemaVersion":1,"year":115,"allPagesInThreeDocumentsReviewed":True,
                "sourceIndexUrl":"https://web1.tcte.edu.tw/EXAM/115_4y/",
                "docs":[{"paperCode":"09-2","pdfSha256":official_sha,
                         "pageCount":3,"noticeScopeOnly":True,
                         "confirmed":[
                             {"questionId":"115-09-2-06","officialConfirmedAnswer":"D",
                              "comparedToOfficialPublishedTableCandidate":"MATCHED",
                              "changeFromPublishedAnswer":"NONE_OBSERVED"},
                             {"questionId":"115-09-2-28","officialConfirmedAnswer":"A",
                              "comparedToOfficialPublishedTableCandidate":"MATCHED",
                              "changeFromPublishedAnswer":"NONE_OBSERVED"},
                             {"questionId":"115-09-2-44","officialConfirmedAnswer":"A",
                              "comparedToOfficialPublishedTableCandidate":"MATCHED",
                              "changeFromPublishedAnswer":"NONE_OBSERVED"}
                         ]}]
            })
        return official_sha

    def test_09_2_q34_is_unaffected_but_not_no_objection_paper(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            sha=self.fixture(root)
            q={"questionId":"115-09-2-34","paperCode":"09-2","answer":"A"}
            proof={"noCorrectionForThisQuestion":True,"confirmationPdfSha256":sha,"finalAnswer":"A"}
            self.assertTrue(v.official_notice_scope_certified(root,115,q,proof))
            self.assertFalse(v.official_notice_scope_certified(root,115,q,{
                **proof,"noObjectionForPaper":True}))
            self.assertFalse(v.official_notice_scope_certified(root,115,q,{
                **proof,"confirmationPdfSha256":"0"*64}))
            self.assertFalse(v.official_notice_scope_certified(root,115,q,{
                **proof,"noCorrectionForThisQuestion":False}))
            self.assertFalse(v.official_notice_scope_certified(root,114,q,proof))

    def test_named_notice_q28_is_never_accidentally_unaffected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            sha=self.fixture(root)
            q={"questionId":"115-09-2-28","paperCode":"09-2","answer":"A"}
            base={"noCorrectionForThisQuestion":True,"confirmationPdfSha256":sha,"finalAnswer":"A"}
            self.assertFalse(v.official_notice_scope_certified(root,115,q,base))
            self.assertTrue(v.official_notice_scope_certified(root,115,q,{
                **base,"noCorrectionForThisQuestion":False,"correctionForQuestionReviewed":True}))
            self.assertFalse(v.official_notice_scope_certified(root,115,q,{
                **base,"noCorrectionForThisQuestion":False,"correctionForQuestionReviewed":True,
                "finalAnswer":"C"}))

    def test_00_mb_no_objection_requires_actual_official_no_objection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            self.fixture(root)
            q={"questionId":"115-00-MB-05","paperCode":"00-MB","answer":"B"}
            self.assertTrue(v.official_notice_scope_certified(root,115,q,{"noObjectionForPaper":True}))
            self.assertFalse(v.official_notice_scope_certified(root,115,q,{"noCorrectionForThisQuestion":True}))

    def test_no_ledger_or_incomplete_notice_blocks_any_claim(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            sha=self.fixture(root,confirmation=False)
            q={"questionId":"115-09-2-34","paperCode":"09-2","answer":"A"}
            proof={"noCorrectionForThisQuestion":True,"confirmationPdfSha256":sha,"finalAnswer":"A"}
            self.assertFalse(v.official_notice_scope_certified(root,115,q,proof))
            self.fixture(root,confirmation=True)
            file=root/"sudu/data/processed/115/QA_115_TCTE_OFFICIAL_CONFIRMATION_PDFS_20261023.json"
            data=v.read(file);data["allPagesInThreeDocumentsReviewed"]=False;v.dump(file,data)
            self.assertFalse(v.official_notice_scope_certified(root,115,q,proof))



class YearRoutedOfficialNoticeSafetyTests(unittest.TestCase):
    """Synthetic 114/115 positive and negative tests; NEVER student approval."""

    def fixture(self, root, year):
        from copy import deepcopy
        self.assertIn(year, v.YEARS)
        p = root / f"sudu/data/processed/{year}"
        p.mkdir(parents=True, exist_ok=True)
        sha = "c" * 64
        paper = "00-E"
        qid = f"{year}-{paper}-26" if year == 114 else f"{year}-{paper}-34"
        candidate = {"questionId": qid, "officialConfirmedAnswer": "C",
                     "publishedFinalAnswerImageIndependentlyVerified": year == 114,
                     "comparedToExistingOfficialPdfTextCandidate": "MATCHED",
                     "changeFromExistingOfficialPdfTextCandidate": "NONE_OBSERVED",
                     "comparedToOfficialPublishedTableCandidate": "MATCHED",
                     "changeFromPublishedAnswer": "NONE_OBSERVED"}
        filename = f"QA_{year}_TCTE_OFFICIAL_CONFIRMATION_PDFS_20261103.json"
        rel = f"sudu/data/processed/{year}/{filename}"
        status = {"schemaVersion": 1, "year": year,
                  "source": v.official_source_index(year),
                  "officialNoticeEvidencePath": rel,
                  "confirmations": {
                      "00-E": {"officialStatus": "question_or_answer_confirmation_document_exists",
                               "revisionDocumentContent": "SHA_BOUND_OFFICIAL_PDF_ALL_PAGES_REVIEWED",
                               "revisionDocumentSha256": sha,
                               "revisionDocumentPages": 1,
                               "perQuestionOfficialNoticeScopeEvidenceComplete": True},
                      "00-MB": {"officialStatus": "no_objection_submitted",
                                "revisionDocumentContent": "not_applicable",
                                "perQuestionOfficialNoticeScopeEvidenceComplete": True}}}
        catalog = {"schemaVersion": 1, "year": year,
                   "sourceIndexUrl": v.official_source_index(year),
                   "allPagesInFourDocumentsReviewed": True,
                   "allPagesInThreeDocumentsReviewed": True,
                   "docs": [{"paperCode": "00-E", "pdfSha256": sha,
                             "noticeScopeOnly": True, "pageCount": 1,
                             "confirmed": [deepcopy(candidate)]}]}
        v.dump(p/"official-confirmation-status.json", status)
        v.dump(p/filename, catalog)
        return p, filename, status, catalog, sha, qid

    def test_both_years_official_indexes_are_distinct(self):
        self.assertEqual(v.official_source_index(114),
                         "https://web1.tcte.edu.tw/EXAM/114_4y/")
        self.assertEqual(v.official_source_index(115),
                         "https://web1.tcte.edu.tw/EXAM/115_4y/")
        self.assertIsNone(v.official_source_index(113))

    def test_114_and_115_challenged_and_unchallenged(self):
        for year in v.YEARS:
            with self.subTest(year=year), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                _, _, _, _, sha, named_qid = self.fixture(root, year)
                named = {"questionId": named_qid, "paperCode": "00-E", "answer": "C"}
                other = {"questionId": f"{year}-00-E-12", "paperCode": "00-E", "answer": "C"}
                base = {"confirmationPdfSha256": sha, "finalAnswer": "C"}
                named_proof = {**base, "correctionForQuestionReviewed": True,
                               "officialFinalAnswerImageQaPassed": True}
                self.assertTrue(v.official_notice_scope_certified(root, year, named, named_proof))
                self.assertTrue(v.official_notice_scope_certified(
                    root, year, other, {**base, "noCorrectionForThisQuestion": True}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, year, named, {**base, "noCorrectionForThisQuestion": True}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, year, other, {**base, "noObjectionForPaper": True}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, year, named, {**named_proof, "finalAnswer": "A"}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, year, named, {**named_proof, "confirmationPdfSha256": "0" * 64}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, 115 if year == 114 else 114, named, named_proof))
                self.assertFalse(v.official_notice_scope_certified(root, 113, named, named_proof))
                no_objection = {"questionId": f"{year}-00-MB-11",
                                "paperCode": "00-MB", "answer": "B"}
                self.assertTrue(v.official_notice_scope_certified(
                    root, year, no_objection, {"noObjectionForPaper": True}))
                self.assertFalse(v.official_notice_scope_certified(
                    root, year, no_objection, {"noCorrectionForThisQuestion": True}))
                if year == 114:
                    self.assertFalse(v.official_notice_scope_certified(
                        root, year, named, {**named_proof, "officialFinalAnswerImageQaPassed": False}))

    def test_114_named_image_receipt_cannot_be_forged_by_source_boolean(self):
        # The real historic 114 named E26 row currently has false image QA.
        # Even a forged source-authored True must not pass without the
        # independently reviewed named official correction ledger row.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p, filename, _, catalog, sha, qid = self.fixture(root, 114)
            q = {"questionId": qid, "paperCode": "00-E", "answer": "C"}
            proof = {"confirmationPdfSha256": sha, "finalAnswer": "C",
                     "correctionForQuestionReviewed": True,
                     "officialFinalAnswerImageQaPassed": True}
            self.assertTrue(v.official_notice_scope_certified(root, 114, q, proof))
            for flag in (False, None, "true", 1):
                with self.subTest(independent_flag=flag):
                    candidate = dict(catalog["docs"][0]["confirmed"][0])
                    if flag is None:
                        candidate.pop("publishedFinalAnswerImageIndependentlyVerified")
                    else:
                        candidate["publishedFinalAnswerImageIndependentlyVerified"] = flag
                    changed = {**catalog, "docs": [
                        {**catalog["docs"][0], "confirmed": [candidate]}]}
                    v.dump(p/filename, changed)
                    self.assertFalse(v.official_notice_scope_certified(root, 114, q, proof))
            # An unaffected QID (E12/E11) must still pass individual
            # no-correction checks even when another named row lacks image QA.
            other = {"questionId": "114-00-E-12", "paperCode": "00-E", "answer": "C"}
            self.assertTrue(v.official_notice_scope_certified(
                root, 114, other, {"confirmationPdfSha256": sha,
                                  "finalAnswer": "C",
                                  "noCorrectionForThisQuestion": True}))
            v.dump(p/filename, catalog)
            self.assertFalse(v.official_notice_scope_certified(
                root, 114, q, {**proof, "officialFinalAnswerImageQaPassed": False}))

    def test_wrong_year_path_pdf_document_and_flags_fail_closed(self):
        for year in v.YEARS:
            with self.subTest(year=year), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                p, filename, status, catalog, sha, qid = self.fixture(root, year)
                q = {"questionId": qid, "paperCode": "00-E", "answer": "C"}
                proof = {"confirmationPdfSha256": sha, "finalAnswer": "C",
                         "correctionForQuestionReviewed": True,
                         "officialFinalAnswerImageQaPassed": True}
                for mutation in (
                    {"officialNoticeEvidencePath": f"sudu/data/processed/{115 if year == 114 else 114}/{filename}"},
                    {"officialNoticeEvidencePath": "../secrets/forged.json"},
                    {"officialNoticeEvidencePath": f"sudu/data/processed/{year}/QA_{year}_TCTE_OFFICIAL_CONFIRMATION_PDFS_20261103.json/evil"},
                    {"year": 113},
                    {"source": v.official_source_index(115 if year == 114 else 114)},
                ):
                    with self.subTest(mutation=mutation):
                        v.dump(p/"official-confirmation-status.json", {**status, **mutation})
                        self.assertFalse(v.official_notice_scope_certified(root, year, q, proof))
                v.dump(p/"official-confirmation-status.json", status)
                for mutation in (
                    {"sourceIndexUrl": v.official_source_index(115 if year == 114 else 114)},
                    {v.NOTICE_SCHEMA[year]["allPagesReviewed"]: False},
                    {"year": 113},
                ):
                    with self.subTest(catalog_mutation=mutation):
                        v.dump(p/filename, {**catalog, **mutation})
                        self.assertFalse(v.official_notice_scope_certified(root, year, q, proof))
                v.dump(p/filename, catalog)
                tampered = {**catalog, "docs": [{**catalog["docs"][0], "pdfSha256": "0"*64}]}
                v.dump(p/filename, tampered)
                self.assertFalse(v.official_notice_scope_certified(root, year, q, proof))
                v.dump(p/filename, catalog)
                duplicate = {**catalog, "docs": [
                    {**catalog["docs"][0], "confirmed":
                     catalog["docs"][0]["confirmed"]*2}]}
                v.dump(p/filename, duplicate)
                self.assertFalse(v.official_notice_scope_certified(root, year, q, proof))
                (p/filename).unlink()
                self.assertFalse(v.official_notice_scope_certified(root, year, q, proof))


if __name__ == "__main__":
    unittest.main()
