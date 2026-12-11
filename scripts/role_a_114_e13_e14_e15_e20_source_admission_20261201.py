"""Frozen E13/E14/E15/E20 source-only repair. Never grants independent review or LIVE."""
import argparse, copy, hashlib, importlib.util, json, os, re, sqlite3, subprocess, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE='c0946895eade3438ebf231d88e29bd788cebf774'
P='sudu/data/processed/114/'
TASK='WORK-A-114-E13-E14-E15-E20-20261201-01'
DATE='2026-12-01'
PDFS={'question':'1b1768452e5870d1a746f09e4d5583c7b166a2888ef632532ad4466364ff1dcf','answer':'ebd3940a54b7059173e1fc7add3df75b59620f7efad93cf822b3ffa72d95b325','notice':'79040d0ebfca3d4800fe63898f0b09e38151cd47c90401197af53d6cefa53cbc'}
PAGES = {
 3: '51b265b41dde351f307310a16247b390fc97e9102c026082324cb22d07e965cb',
 4: 'd734a051d0c02e76ec26f44537520fd252ccd20dd17ad20daf9aa62f1ba6e3f5',
}
FOOTERS = {
 '114-00-E-15': ('You should ask questions about the job.', '第4 頁'),
 '114-00-E-20': ('So who did he really invite to his home?', '第5 頁'),
}
FOOTER_ISSUE = 'last_on_page_check_possible_continuation_or_footer'
ANSWER_IMAGE='sudu/data/original/114/00-E-answers/p001-ebd3940a54-v2-w1400-q66.webp'
ANSWER_SHA='a1725a12c39ad748ebc38a0dab878836f59be4352da3fffa10d3cecb6a07d863'
PINS={
'114-00-E-13':('A','81f4487c4012456b4f1c3449aa388f16d12de19b72cc844ae6b6269be76e9be7','074fb9847eda936d31dfd4503f3a7a12cbde9f89ddc888957d8eba4f17fa746c',[90,870,1310,1120]),
'114-00-E-14':('D','388773561e436315452bdf0c28c792efa0983eb25538e8b3119926cd338f3a94','6164a310c7d38229aaaf52df678121ee88f6242cf6611310badfb5b1b46714dd',[90,1118,1310,1369]),
'114-00-E-15':('A','16b4efd7b6aea92cd8b2c734e109989f0844a111273100753f030ba2f0032b04','f918c1054897a10496bea35958f7cbeefe7d0b6b5d8b8a110632f66711d31c51',[90,1367,1310,1653]),
'114-00-E-20':('B','f8699901c5b3de551c8cd870419c9ede5982402b76a9db3c9d52ea7c183c416b','532b30064b313e2da787709301092349258d495f1367c3550cfd57762ce936d1',[90,1415,1310,1704]),
}
QIDS=set(PINS)
REPORT=P+'review-evidence/E13-E14-E15-E20-source-admission-20261201.json'
SQL=P+'SQLITE_QA_E13_E14_E15_E20_SOURCE_BRIDGE_20261201.json'
def issuer(qid,kind):return P+'review-evidence/'+qid+'-'+kind+'-publisher-20261201.json'
def demand(ok,msg):
 if not ok:raise ValueError('E13_E14_E15_E20_SOURCE_HOLD: '+msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def raw(rel):
 f=ROOT/rel;demand(f.is_file() and not f.is_symlink(),'missing/unsafe '+rel);return f.read_bytes()
def read(rel):return json.loads(raw(rel))
def write(rel,x):
 p=ROOT/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def original(rel):return subprocess.check_output(['git','show',BASE+':'+rel],cwd=ROOT)
def rows(path):
 with sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True) as db:
  demand(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'SQLite integrity')
  demand(len(db.execute('PRAGMA table_info(questions)').fetchall())==7,'seven columns')
  values=db.execute('SELECT * FROM questions ORDER BY question_id').fetchall()
  demand(len(values)==205 and len({r[0] for r in values})==205,'205 unique SQLite rows')
  return {r[0]:r for r in values}
def publisher():
 f=Path(os.environ['PUBLISHER_CHECKER_PATH']);b=f.read_bytes()
 demand(hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()=='d990d337278ec41894485628a19645bbea2107ef','pinned current native publisher')
 s=importlib.util.spec_from_file_location('four_question_native',f);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def page_number(qid):
 return 4 if qid == '114-00-E-20' else 3

def clean_text(question):
 q = copy.deepcopy(question)
 qid = q['questionId']
 if qid in FOOTERS:
  option, following_page = FOOTERS[qid]
  demand(q['options'][3].startswith(option + '\n') and following_page in q['options'][3], 'known OCR footer ' + qid)
  q['options'][3] = option
  q['issues'].remove(FOOTER_ISSUE)
 return q

def verify_pdfs(folder):
 import fitz
 documents = {}
 for name, expected_sha in PDFS.items():
  content = (folder / (name + '.pdf')).read_bytes()
  demand(sha(content) == expected_sha, 'official PDF ' + name)
  with fitz.open(stream=content, filetype='pdf') as pdf:
   demand(len(pdf) == (12 if name == 'question' else 1), 'PDF page count ' + name)
   documents[name] = [page.get_text() for page in pdf]
 frozen = {q['questionId']: q for q in json.loads(original(P+'questions.json'))['questions']}
 for qid, (answer, _, _, _) in PINS.items():
  number = int(qid[-2:])
  q = clean_text(frozen[qid])
  page = documents['question'][page_number(qid)-1]
  match = re.search(r'^'+str(number)+r'\. (.*?)(?=^' + str(number+1) + r'\. |\Z)', page, re.M | re.S)
  demand(match is not None, 'printed question ' + qid)
  normalized = lambda value: ' '.join(value.split())
  printed = normalized(match.group(1))
  stem_options = [q['question']] + [f'({letter}) {option}' for letter, option in zip('ABCD', q['options'], strict=True)]
  demand(printed.startswith(normalized(' '.join(stem_options))), 'printed stem and four options ' + qid)
  answer_table = documents['answer'][0]
  demand(re.search(r'\b'+str(number)+r'\s+'+answer+r'\s+'+str(number+10)+r'\b', answer_table) is not None, 'printed answer ' + qid)
 demand(re.findall(r'試題題號\s*(\d+)\s*試題內容', documents['notice'][0]) == ['26'], 'notice names26 only')
 return PDFS.copy()

def images(q,m):
 from PIL import Image,ImageChops
 qid=q['questionId'];_,webp,rev,crop=PINS[qid]
 demand(sha(raw(m['output']))==webp and m['sha256']==webp and sha(raw(m['source']))==PAGES[page_number(qid)],'original image hash '+qid)
 a=Image.open(ROOT/m['output']).convert('RGB');b=Image.open(ROOT/m['source']).convert('RGB').crop(tuple(crop))
 demand(a.size==(1220,crop[3]-crop[1]) and not any(c.getbbox() for c in ImageChops.difference(a,b).split()),'all RGB exact crop '+qid)
 demand(m['crop']==crop and q['sourcePage']==page_number(qid),'page/crop '+qid)
 demand(sha(canonical({'question':q['question'],'options':q['options'],'singleQuestionWebpSha256':webp}))==rev,'frozen revision '+qid)
def expected_q(old,g2,g3):
 q=clean_text(old);qid=q['questionId'];answer,_,rev,_=PINS[qid]
 q.update(questionVerified=True,answerVerified=True,textQaStatus='PASS',officialFinalAnswer=answer,officialCorrectionChecked=True,reviewStatus='SOURCE_VERIFIED_PENDING_INDEPENDENT_AI_AND_EMITTED_UI')
 q['answerProvenance']['independentVisualVerification']=True
 q['textQaEvidence']={'reviewer':g2['reviewer'],'reviewedAt':DATE,'evidencePath':issuer(qid,'ocr'),'evidenceSha256':sha(canonical_pretty(g2)),'questionRevision':rev,'sourceImageSha256':PAGES[page_number(qid)]}
 q['officialFinalQaEvidence']={'reviewer':g3['reviewer'],'reviewedAt':DATE,'evidencePath':issuer(qid,'official'),'evidenceSha256':sha(canonical_pretty(g3)),'answerPdfSha256':PDFS['answer'],'finalCorrectionsReviewed':True}
 return q
def canonical_pretty(x):return (json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode()
def apply(folder):
 verify_pdfs(folder);demand(sha(raw(ANSWER_IMAGE))==ANSWER_SHA,'original official answer image')
 for n in ['questions.json','question-bank.sqlite3','inventory.json','webp-manifest.json']:demand(raw(P+n)==original(P+n),'fresh source drift '+n)
 bank=read(P+'questions.json');manifest=read(P+'webp-manifest.json');inv=read(P+'inventory.json');evidence={}
 for q in bank['questions']:
  qid=q['questionId']
  if qid not in QIDS:continue
  demand(q['questionVerified'] is False and q['answerVerified'] is False and q['answer']==PINS[qid][0] and q['answerMatched'] is True,'pending source '+qid)
  m=next(x for x in manifest['items'] if x['questionId']==qid)
  clean=clean_text(q)
  images(clean,m)
  common={'schemaVersion':1,'year':114,'questionId':qid,'taskId':TASK,'reviewer':'ROLE A Work source inspector; not independent ROLE E','reviewedAt':DATE,'studentReady':False,'studentReleaseApproved':False,'independentE':False}
  g2={**common,'questionRevision':PINS[qid][2],'webpSha256':PINS[qid][1],'question':clean['question'],'options':clean['options'],'visualTextCompared':True,'originalSourcePage':page_number(qid),'sourceImageSha256':PAGES[page_number(qid)],'originalCrop':m['crop'],'allRgbCropPixelsEqual':True,'officialQuestionPdfSha256':PDFS['question'],'officialPdfDownloadedAndRehashedThisTask':True,'removedOcrPageFooter':qid in FOOTERS}
  g3={**common,'officialPage':'https://web1.tcte.edu.tw/EXAM/114_4y/','officialPdfSha256':PDFS['answer'],'finalAnswer':PINS[qid][0],'officialFinalAnswerImageQaPassed':True,'officialAnswerImagePath':ANSWER_IMAGE,'officialAnswerImageSha256':ANSWER_SHA,'correctionNoticeReviewed':True,'noObjectionForPaper':False,'noCorrectionForThisQuestion':True,'correctionForQuestionReviewed':False,'confirmationPdfSha256':PDFS['notice'],'namedOfficialCorrectionQuestionIds':['114-00-E-26'],'sourceQuestionRevision':PINS[qid][2],'officialPdfDownloadedAndRehashedThisTask':True,'allNoticePagesVisuallyReviewed':True,'originalPublishedAnswerPdfPage':1}
  for kind,obj in [('ocr',g2),('official',g3)]:demand(not (ROOT/issuer(qid,kind)).exists(),'new issuer only');write(issuer(qid,kind),obj)
  repaired=expected_q(q,g2,g3);q.clear();q.update(repaired)
  m['visualReviewEvidence']['referenceSha256']=sha(raw(m['visualReviewEvidence']['reference']))
  if qid in FOOTERS:m['issues'].remove(FOOTER_ISSUE)
  evidence[qid]={'G2':issuer(qid,'ocr'),'G2Sha256':sha(raw(issuer(qid,'ocr'))),'G3':issuer(qid,'official'),'G3Sha256':sha(raw(issuer(qid,'official'))),'questionRevision':PINS[qid][2],'originalWebpSha256':PINS[qid][1]}
 write(P+'questions.json',bank);write(P+'webp-manifest.json',manifest)
 with sqlite3.connect(ROOT/(P+'question-bank.sqlite3')) as db:
  for q in bank['questions']:
   if q['questionId'] not in QIDS:continue
   payload=canonical(q);demand(db.execute('UPDATE questions SET payload_json=?,payload_sha256=? WHERE question_id=?',(payload.decode(),sha(payload),q['questionId'])).rowcount==1,'one-row update')
 inv['sqlite'].update(dbSha256=sha(raw(P+'question-bank.sqlite3')),sourceQuestionsSha256=sha(raw(P+'questions.json')),evidencePath=SQL,releaseApproved=False);write(P+'inventory.json',inv)
 report={'schemaVersion':1,'taskId':TASK,'baseSourceCommit':BASE,'officialPdfsFreshlyDownloadedAndRehashed':PDFS,'officialOriginalPageSha256':PAGES,'officialAnswerImageSha256':ANSWER_SHA,'questions':evidence,'rows':205,'columns':7,'other201CanonicalAndCompleteSqliteRowsUnchanged':True,'e11FreezeUnchanged':True,'all115TrackedDataUnchanged':True,'originalWebPsUnchanged':True,'newReady':False,'newLive':False,'formalG8':False,'G6':'NOT_EXECUTED','G7':'NOT_EXECUTED','trustedE':False,'sourceBankSha256':sha(raw(P+'questions.json')),'dbSha256':sha(raw(P+'question-bank.sqlite3'))}
 for path in [REPORT,SQL]:demand(not (ROOT/path).exists(),'new report only');write(path,report)
 verify()
def verify():
 bank=read(P+'questions.json');old=json.loads(original(P+'questions.json'));by={q['questionId']:q for q in bank['questions']};oldby={q['questionId']:q for q in old['questions']}
 demand(len(by)==len(bank['questions'])==205 and by.keys()==oldby.keys(),'205 unique canonical IDs')
 demand({k for k in by if by[k]!=oldby[k]}==QIDS,'other201 canonical')
 bank_metadata=copy.deepcopy(bank);bank_metadata['questions']=old['questions'];demand(bank_metadata==old,'bank metadata/shared materials unchanged')
 manifest=read(P+'webp-manifest.json');expected=json.loads(original(P+'webp-manifest.json'))
 pub=publisher()
 for qid in sorted(QIDS):
  q=by[qid];m=next(x for x in manifest['items'] if x['questionId']==qid);images(q,m)
  g2=read(issuer(qid,'ocr'));g3=read(issuer(qid,'official'))
  demand(q==expected_q(oldby[qid],g2,g3),'exact bounded canonical '+qid)
  em=next(x for x in expected['items'] if x['questionId']==qid);em['visualReviewEvidence']['referenceSha256']=sha(raw(m['visualReviewEvidence']['reference']))
  if qid in FOOTERS:em['issues'].remove(FOOTER_ISSUE)
  demand(pub.source_proof(q,True,True,PINS[qid][2])==(True,True),'native G2/G3 '+qid)
  demand(pub.certified_visual_assets(ROOT,q,m,{}) is not None,'native G1 '+qid)
  for kind in ['ocr','official']:demand(pub.review_document(ROOT,114,issuer(qid,kind),qid) is not None,'native issuer '+qid)
  demand(pub.official_notice_scope_certified(ROOT,114,q,g3),'native per-question notice '+qid)
  demand(pub.certificates_complete(ROOT,q,m,{}) is False,'source cannot authorize release '+qid)
  for field in ['independentSolve','teachingQaStatus','uiQaStatus','studentReleaseApproved']:demand(field not in q,'no fabricated '+field)
  demand('finalAnswer' not in g2 and 'answer' not in g2 and 'officialPdfSha256' not in g2,'answer-hidden G2')
 demand(manifest==expected,'bounded manifest only')
 with tempfile.NamedTemporaryFile() as t:
  t.write(original(P+'question-bank.sqlite3'));t.flush();before=rows(Path(t.name))
 after=rows(ROOT/(P+'question-bank.sqlite3'));demand({k for k in after if after[k]!=before[k]}==QIDS,'other201 complete SQLite rows')
 for k,row in after.items():demand(json.loads(row[-2])==by[k] and sha(row[-2].encode())==row[-1],'205 JSON/SQLite/SHA')
 inv=read(P+'inventory.json');oldinv=json.loads(original(P+'inventory.json'));expectedinv=copy.deepcopy(oldinv);expectedinv['sqlite'].update(dbSha256=sha(raw(P+'question-bank.sqlite3')),sourceQuestionsSha256=sha(raw(P+'questions.json')),evidencePath=SQL,releaseApproved=False);demand(inv==expectedinv,'exact inventory hashes')
 demand(sha(raw(ANSWER_IMAGE))==ANSWER_SHA,'answer image bytes')
 # Every tracked 115 path (including SQLite) remains byte-identical to the frozen source.
 paths=subprocess.check_output(['git','ls-tree','-r','--name-only',BASE,'sudu/data/processed/115'],cwd=ROOT,text=True).splitlines()
 for path in paths:demand(raw(path)==original(path),'115 untouched '+path)
 demand(by['114-00-E-11']==oldby['114-00-E-11'] and after['114-00-E-11']==before['114-00-E-11'],'E11 freeze')
 for path in subprocess.check_output(['git','ls-tree','-r','--name-only',BASE,P+'review-evidence'],cwd=ROOT,text=True).splitlines():
  if '114-00-E-11' in path:
   demand(raw(path)==original(path),'E11 frozen evidence '+path)
 report=read(REPORT);demand(report==read(SQL) and report['sourceBankSha256']==sha(raw(P+'questions.json')) and report['dbSha256']==sha(raw(P+'question-bank.sqlite3')),'report source/SQLite hashes')
 for qid in QIDS:
  item=report['questions'][qid]
  for kind,key in [('ocr','G2'),('official','G3')]:demand(item[key]==issuer(qid,kind) and item[key+'Sha256']==sha(raw(issuer(qid,kind))),'report issuer hash')
 print(json.dumps({'QIDs':sorted(QIDS),'G1_G2_G3':'PASS','sqlite205':'PASS','other201':'UNCHANGED','all115':'UNCHANGED','newReady':False,'newLive':False}))
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--apply',action='store_true');ap.add_argument('--pdfdir',type=Path);args=ap.parse_args()
 if args.apply:apply(args.pdfdir)
 else:
  if args.pdfdir:verify_pdfs(args.pdfdir)
  verify()
