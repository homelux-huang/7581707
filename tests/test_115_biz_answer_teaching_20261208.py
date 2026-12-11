import json
import unittest
from pathlib import Path

ROOT=Path("sudu/teaching-candidates/115-biz01-biz06-20261208")
SOURCE=Path("sudu/data/processed/115")
class CandidateTests(unittest.TestCase):
  @classmethod
  def setUpClass(cls):
    cls.bank={q["questionId"]:q for q in json.loads((SOURCE/"questions.json").read_text(encoding="utf-8"))["questions"]}
    cls.official={x["questionId"]:x for x in json.loads((SOURCE/"QA_115_09_1_Q01_10_OFFICIAL_FINAL_ANSWERS_20261023.json").read_text(encoding="utf-8"))["records"]}
  def test_author_files_bind_originals_and_four_options(self):
    for qid,answer in [("115-09-1-01","D"),("115-09-1-06","B")]:
      d=json.loads((ROOT/(qid+".json")).read_text(encoding="utf-8"))
      q=self.bank[qid]
      self.assertEqual(d["source"]["question"],q["question"])
      self.assertEqual(d["source"]["options"],q["options"])
      self.assertEqual(d["source"]["individualWebpSha256"],q["assets"]["sha256"])
      self.assertEqual(d["officialAnswerEvidence"]["printedAnswerReadFromActualOriginalImage"],answer)
      self.assertEqual(d["officialAnswerEvidence"]["questionBankCandidate"],q["answer"])
      self.assertEqual(self.official[qid]["officialFinalAnswerReadDirectlyFromPublishedImage"],answer)
      self.assertEqual(set(d["teaching"]["optionExplanations"]),set("ABCD"))
      for key,opt in d["teaching"]["optionExplanations"].items():
        for label in ("teacher","elementary","reason"):
          self.assertGreater(len(opt[label].strip()),10)
        self.assertEqual(opt["isCorrect"],key==answer)
      self.assertTrue(d["teaching"]["teacherSummary"])
      self.assertTrue(d["teaching"]["elementarySummary"])
      self.assertFalse(d["teaching"]["hasExamCalculation"])
      self.assertIsNone(d["teaching"]["examCalculation"])
      self.assertFalse(d["studentReleaseApproved"])
      self.assertFalse(d["deploy"])
      self.assertFalse(d["review"]["independentContentReviewPassed"])
      self.assertFalse(d["answerReasoning"]["newBlindSolveClaimed"])
  def test_q08_existing_author_not_rewritten_and_source_still_hold(self):
    d=json.loads((ROOT/"115-09-1-08-CONTENT-CHECK-HOLD.json").read_text(encoding="utf-8"))
    q=self.bank["115-09-1-08"]
    self.assertEqual(d["currentSource"]["originalQuestion"],q["question"])
    self.assertEqual(d["currentSource"]["originalOptions"],q["options"])
    self.assertEqual(d["currentSource"]["imageSha256"],q["assets"]["sha256"])
    self.assertNotEqual(q["assets"]["visualQa"],"PASS")
    self.assertEqual(d["calculationCheck"]["steps"][-1],"回代驗算：1000000/200000=5 次，甲 130000/100000=1.3 倍")
    self.assertEqual(set(d["calculationCheck"]["optionResults"]),set("ABCD"))
    self.assertFalse(d["studentReleaseApproved"])
  def test_all_50_printed_answer_keys_match_canonical_and_old_visual_qa(self):
    d=json.loads((ROOT/"115-09-1-01-50-OFFICIAL-IMAGE-ANSWER-RECHECK.json").read_text(encoding="utf-8"))
    other=json.loads((SOURCE/"QA_115_09_1_Q11_50_OFFICIAL_FINAL_ANSWERS_20261023.json").read_text(encoding="utf-8"))
    prior={r["questionId"]:r for r in list(self.official.values())+other["records"]}
    self.assertEqual(len(d["records"]),50)
    self.assertEqual(d["summary"]["mismatches"],0)
    for index,row in enumerate(d["records"],1):
      qid="115-09-1-%02d"%index
      self.assertEqual(row["questionId"],qid)
      self.assertEqual(row["printedOfficialAnswer"],self.bank[qid]["answer"])
      self.assertEqual(row["printedOfficialAnswer"],
          prior[qid]["officialFinalAnswerReadDirectlyFromPublishedImage"])
      self.assertTrue(row["matchedBoth"])
    self.assertFalse(d["blindSolvePerformed"])
    self.assertFalse(d["studentReleaseApproved"])
    self.assertFalse(d["deploy"])
  def test_q03_official_key_preserved_ambiguity_isolated(self):
    d=json.loads((ROOT/"115-09-1-03-AMBIGUITY-HOLD.json").read_text(encoding="utf-8"))
    self.assertEqual(d["official"]["answerPrinted"],"C")
    self.assertEqual(self.bank["115-09-1-03"]["answer"],"C")
    self.assertIn("HOLD",d["status"])
    self.assertFalse(d["studentReleaseApproved"])
if __name__=="__main__":
  unittest.main()
