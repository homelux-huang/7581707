"""Automated final-release admission tests: empty QA is not a green light."""
import tempfile
import unittest
from pathlib import Path

from scripts import sudu_verified_publish as v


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

    def test_answer_and_ocr_require_independent_evidence(self):
        self.assertEqual(v.source_proof(self.q,True,True,self.revision),(True,True))
        self.assertEqual(v.source_proof(self.q,False,True,self.revision),(False,True))
        self.q["answerVerified"]=False
        self.assertFalse(v.source_proof(self.q,True,True,self.revision)[1])

    def test_public_serialization_rejects_incomplete_options(self):
        self.q["teaching"]["optionExplanations"].pop("D")
        self.assertFalse(v.teaching_complete(self.q,"經濟學","B"))

    def test_image_preview_certificate_is_not_answer_qa(self):
        import hashlib, json
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            path=root/"sudu/data/processed/114/visual-review.json"
            path.parent.mkdir(parents=True)
            record={"questionId":"114-00-C-02","webpSha256":"f"*64,
                    "webpPath":"sudu/data/processed/114/webp-v1/00-C/114-00-C-02.webp",
                    "result":"PASS"}
            path.write_text(json.dumps({"records":[record]}))
            item={"sha256":"f"*64,"output":record["webpPath"],
                  "visualReviewEvidence":{"reference":str(path.relative_to(root)),
                                          "reviewedSha256":"f"*64}}
            self.assertTrue(v.visual_certificate(root,item,record["questionId"]))
            record["result"]="PENDING"
            path.write_text(json.dumps({"records":[record]}))
            self.assertFalse(v.visual_certificate(root,item,record["questionId"]))
            record["result"]="PASS"
            path.write_text(json.dumps({"records":[record]}))
            item["visualReviewEvidence"]["referenceSha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertTrue(v.visual_certificate(root,item,record["questionId"]))
            item["visualReviewEvidence"]["referenceSha256"]="0"*64
            self.assertFalse(v.visual_certificate(root,item,record["questionId"]))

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
                    "criteria":{"complete_stem":True,"no_neighboring_question":True}
                }
            q=record(qid)
            shared=record(shared_id,True)
            p.write_text(json.dumps({"year":115,"items":[q],"sharedMaterials":[shared]}))
            def item(row):
                return {"sha256":row["reviewedWebpSha256"],"output":row["reviewedWebpPath"],
                        "source":row["sourcePagePath"],"sourceSha256":row["sourcePageSha256"],
                        "crop":row["cropPixels"],"visualReviewEvidence":{
                            "reference":rel,"reviewedSha256":row["reviewedWebpSha256"]}}
            self.assertTrue(v.visual_certificate(root,item(q),qid))
            self.assertTrue(v.visual_certificate(root,item(shared),shared_id))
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
                    "criteria":{"complete_stem":True,"no_neighboring_question":True}
                }
            def item(row):
                return {"sha256":row["reviewedWebpSha256"],"output":row["reviewedWebpPath"],
                        "source":row["sourcePagePath"],"sourceSha256":row["sourcePageSha256"],
                        "crop":row["cropPixels"],"visualReviewEvidence":{
                            "reference":rel,"reviewedSha256":row["reviewedWebpSha256"]}}
            def write(items, shared_materials):
                p.write_text(json.dumps({"year":115,"items":items,
                                         "sharedMaterials":shared_materials}))
            q=record(qid)
            shared=record(shared_id,True)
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


if __name__ == "__main__":
    unittest.main()
