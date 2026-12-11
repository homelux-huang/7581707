"""Promote only fully audited 114/115 questions to the existing GitHub Pages UI.

Reads the existing QA branch as DATA, never invokes its scripts or modifies any
original OCR, WebP, SQLite, source, localStorage or student history.
Import is per-question; audit/correction or teaching failures fail CLOSED.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from io import BytesIO
from collections import Counter, defaultdict
from pathlib import Path

YEARS = (114, 115)
# The exam years have distinct historical notice schemas; paths/dates come from
# the verified annual status file, never from a hardcoded 115-only filename.
NOTICE_SCHEMA = {
    114: {
        "allPagesReviewed": "allPagesInFourDocumentsReviewed",
        "candidateCompared": "comparedToExistingOfficialPdfTextCandidate",
        "answerChange": "changeFromExistingOfficialPdfTextCandidate",
        "requiresNamedFinalAnswerImageQa": True,
    },
    115: {
        "allPagesReviewed": "allPagesInThreeDocumentsReviewed",
        "candidateCompared": "comparedToOfficialPublishedTableCandidate",
        "answerChange": "changeFromPublishedAnswer",
        "requiresNamedFinalAnswerImageQa": False,
    },
}


def official_source_index(year: int) -> str | None:
    """Year-specific TCTE 4-year exam index, never a cross-year fallback."""
    return f"https://web1.tcte.edu.tw/EXAM/{year}_4y/" if year in YEARS else None

PAPERS = {"00-C": "國文", "00-E": "英文", "00-MB": "數學 B"}
COUNT = {114: 205, 115: 205}
LETTERS = set("ABCD")
SHA = re.compile(r"^[0-9a-f]{64}$")
QID = re.compile(r"^(114|115)-(00-C|00-E|00-MB|09-1|09-2)-(\d{2})$")
EMPTY = re.compile(r"^\s*(?:NA|N/A|待補|未完成|本題無金額計算)\s*$", re.I)

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def read(path: Path):
    with path.open(encoding="utf-8") as file:
        return json.load(file)

def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")

def good(text):
    return isinstance(text, str) and bool(text.strip()) and not EMPTY.fullmatch(text)

def subject_for(year: int, code: str, n: int) -> str | None:
    if code in PAPERS:
        return PAPERS[code]
    if code == "09-1":
        return "商業概論" if n <= 25 else "數位科技"
    if code == "09-2":
        return "會計學" if n <= 24 else "經濟學"
    return None

def stable(q: dict, year: int) -> tuple[str, str] | None:
    qid = q.get("questionId")
    m = QID.fullmatch(qid) if isinstance(qid, str) else None
    if not m or int(m.group(1)) != year or int(m.group(3)) < 1:
        return None
    number = int(m.group(3))
    subject = subject_for(year, m.group(2), number)
    if not subject or q.get("paperCode") != m.group(2) or q.get("originalQuestionNumber") != number:
        return None
    if q.get("subject") not in (subject, "數學B", "專業科目（一）", "專業科目(一)"):
        return None
    return qid, subject

def text_revision(q: dict, sha_webp: str, source: Path | None = None) -> str:
    """Return the actually admitted source revision, never a tableless alias.

    Plain 114/115 questions retain their original answer-hidden revision bytes.
    The original 115 MB23 2x3 table has its OWN previously admitted A G2 source
    revision, pinned to immutable original table evidence. A generic legacy
    question/options/WebP digest would silently omit the table; that would
    incorrectly reject genuine MB23, or risk accepting a forged table later.

    This function NEVER reads an official answer LETTER or author teaching.
    Its table-mode seed uses only source text, real table, original WebP digest
    and published-answer PDF digest (a document identity, not the answer key).
    """
    payload = {"question": q.get("question"), "options": q.get("options"),
               "singleQuestionWebpSha256": sha_webp}
    legacy = digest(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":")).encode())
    extraction = q.get("extraction")
    overlay = extraction.get("correctionOverlay") if isinstance(extraction, dict) else None
    if not isinstance(overlay, dict) or not any(key in overlay for key in (
            "sourceTables", "tableTextSha256", "tableEvidencePath")):
        return legacy

    # Explicit fail-closed dispatch: a future table source cannot claim a
    # previously approved revision merely by adding unverified table metadata.
    if q.get("questionId") != "115-00-MB-23" or source is None:
        return ""
    if not SHA.fullmatch(str(sha_webp)):
        return ""
    rel = "sudu/data/processed/115/review-evidence/115-00-MB-23-table-source-20261103.json"
    if overlay.get("tableEvidencePath") != rel or q.get("year") != 115:
        return ""
    root = Path(source).resolve()
    evidence_path = root / rel
    if (not evidence_path.is_file() or evidence_path.is_symlink()
            or not evidence_path.resolve().is_relative_to(root)):
        return ""
    try:
        raw = evidence_path.read_bytes()
        # Exact original A table source Git Blob is immutable for this gate.
        original_oid = hashlib.sha1(
            b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
        ).hexdigest()
        if original_oid != "0f63d6a5f91015dd2b146731c48dce08668c1fa2":
            return ""
        evidence = json.loads(raw)
        if (evidence.get("schemaVersion") != 1
                or evidence.get("questionId") != q["questionId"]):
            return ""
        original = evidence.get("originalTextAndTable")
        if not isinstance(original, dict):
            return ""
        table = original.get("sourceTable")
        if not isinstance(table, dict) or set(table) != {"title", "columns", "rows"}:
            return ""
        columns, rows = table["columns"], table["rows"]
        if (not isinstance(columns, list) or len(columns) != 3
                or not all(isinstance(c, str) and c.strip() for c in columns)
                or not isinstance(rows, list) or len(rows) != 2
                or any(not isinstance(row, list) or len(row) != 3
                       or not all(isinstance(cell, str) and cell.strip() for cell in row)
                       for row in rows)):
            return ""
        normalized_table = [{"heading": columns, "rows": rows}]
        if (q.get("tables") != normalized_table
                or overlay.get("sourceTables") != normalized_table
                or original.get("correctedQuestion") != q.get("question")
                or original.get("originalOptions") != q.get("options")
                or original.get("sourceTableIsMandatory") is not True):
            return ""
        correct_text = digest(json.dumps(
            {"question": q.get("question"), "options": q.get("options"),
             "table": table}, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8"))
        if (correct_text != original.get("correctedTextSourceSha256")
                or correct_text != overlay.get("tableTextSha256")
                or correct_text != (q.get("textQaEvidence") or {}).get("originalTableSha256")):
            return ""
        pdf_digest = pdf_sha(q, "answer")
        if not SHA.fullmatch(pdf_digest):
            return ""
        seed = ("ROLE_A_115_MB23_TABLE_G2_G3_SOURCE_EVIDENCE_V1\n"
                + correct_text + "\n" + sha_webp + "\n" + pdf_digest)
        real_revision = digest(seed.encode("utf-8"))
        if (original.get("sourceRevisionSeed") != seed
                or original.get("sourceRevisionSha256") != real_revision
                or overlay.get("questionRevision") != real_revision
                or (q.get("textQaEvidence") or {}).get("questionRevision") != real_revision):
            return ""
        return real_revision
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        return ""

def shared_material_ids(q: dict) -> tuple[str, ...] | None:
    """115 uses sharedMaterialId; 114 can use assets.sharedMaterialIds."""
    values = [q.get("sharedMaterialId"), q.get("sharedMaterialIds"),
              (q.get("assets") or {}).get("sharedMaterialIds")]
    found = []
    for value in values:
        if value in (None, "", []):
            continue
        if isinstance(value, str):
            ids = [value]
        elif isinstance(value, list) and all(isinstance(x, str) for x in value):
            ids = value
        else:
            return None
        for item in ids:
            if not item or item not in found:
                if not item:
                    return None
                found.append(item)
    return tuple(found)


def asset_rel_ok(rel: object, year: int, name: str, kind: str) -> bool:
    """Reject traversal and cross-question/cross-year WebP paths in QA data."""
    if not isinstance(rel, str):
        return False
    path = Path(rel)
    parts = path.parts
    if path.is_absolute() or ".." in parts or len(parts) != 7 or path.suffix != ".webp":
        return False
    if parts[:4] != ("sudu","data","processed",str(year)):
        return False
    if not re.fullmatch(r"webp-v[1-9][0-9]*",parts[4]):
        return False
    if kind == "single":
        match = QID.fullmatch(name)
        return bool(match and parts[5] == match.group(2) and path.name == name + ".webp")
    return parts[5] == "shared" and path.name == name + ".webp"


def image_sha(q: dict) -> str:
    return str((q.get("questionProvenance") or {}).get("webpSha256") or
               (q.get("assets") or {}).get("sha256") or "")


def pdf_sha(q: dict, kind: str) -> str:
    p = q.get("answerProvenance") if kind == "answer" else q.get("questionProvenance")
    return str((p or {}).get("officialPdfSha256") or (p or {}).get("pdfSha256") or "")


def individual_image_proof(q: dict, item: dict, src: Path) -> bool:
    if not item or item.get("qaStatus") != "PASS":
        return False
    out = item.get("output")
    h = item.get("sha256")
    ev = item.get("visualReviewEvidence") or {}
    year = int(q.get("year", 0))
    if not asset_rel_ok(out,year,str(q.get("questionId","")),"single"):
        return False
    if not SHA.fullmatch(str(h)) or ev.get("reviewedSha256") != h or not ev.get("reference"):
        return False
    if (q.get("assets") or {}).get("singleQuestionWebp") != out or image_sha(q) != h:
        return False
    file=src / out
    return file.is_file() and not file.is_symlink() and file.resolve().is_relative_to(src.resolve())


def image_proof(q: dict, item: dict, shared: dict, src: Path) -> bool:
    if not individual_image_proof(q,item,src):
        return False
    ids=shared_material_ids(q)
    if ids is None:
        return False
    for sid in ids:
        group = shared.get(sid)
        gev = (group or {}).get("visualReviewEvidence") or {}
        if not group or group.get("qaStatus") != "PASS" or gev.get("reviewedSha256") != group.get("sha256"):
            return False
        if not asset_rel_ok(group.get("output"),int(q["year"]),sid,"shared"):
            return False
        file=src/group["output"]
        if not file.is_file() or file.is_symlink() or not file.resolve().is_relative_to(src.resolve()):
            return False
    return True

def source_proof(q: dict, image_good: bool, db_good: bool, revision: str) -> tuple[bool, bool]:
    """Separate question/OCR and official-final-answer gates; no legacy flags."""
    prov = q.get("questionProvenance") or {}
    ans = q.get("answerProvenance") or {}
    text = q.get("textQaEvidence") or {}
    official = q.get("officialFinalQaEvidence") or {}
    options = q.get("options")
    correct_text = (
        image_good and db_good and q.get("questionVerified") is True
        and q.get("textQaStatus") == "PASS"
        and good(q.get("question")) and isinstance(options, list)
        and len(options) == 4 and all(good(x) for x in options)
        and SHA.fullmatch(pdf_sha(q,"question")) is not None
        and text.get("questionRevision") == revision
        and text.get("sourceImageSha256") == (prov.get("pixelSourceSha256") or (q.get("assets") or {}).get("sourceSha256"))
        and good(text.get("reviewer")) and good(text.get("reviewedAt"))
        and good(text.get("evidencePath"))
    )
    final_answer = (
        q.get("answerVerified") is True and q.get("officialCorrectionChecked") is True
        and str(q.get("officialFinalAnswer", "")).upper() in LETTERS
        and SHA.fullmatch(pdf_sha(q,"answer")) is not None
        and official.get("answerPdfSha256") == pdf_sha(q,"answer")
        and official.get("finalCorrectionsReviewed") is True
        and good(official.get("reviewer")) and good(official.get("reviewedAt"))
        and good(official.get("evidencePath"))
    )
    return correct_text, final_answer

def independently_solved(q: dict, revision: str) -> str:
    """No solve evidence = pending, NEVER copy q.answer into a second column."""
    s = q.get("independentSolve") or {}
    if not all((
        s.get("solvedWithoutOfficialAnswer") is True,
        s.get("officialAnswerHiddenDuringSolve") is True,
        s.get("questionRevision") == revision,
        good(s.get("solvedAt")), good(s.get("solver")),
        good(s.get("reasoning")), good(s.get("auditEvidencePath")),
        str(s.get("answer", "")).upper() in LETTERS,
        str(q.get("officialFinalAnswer", "")).upper() in LETTERS,
    )):
        return "not_checked"
    return "matched" if s["answer"].upper() == q["officialFinalAnswer"].upper() else "mismatch"

def teaching_content_complete(t: dict, subject: str, official_answer: str, *,
                              envelope_calculation_reviewed: object = None) -> bool:
    """Validate content without modifying bytes used for the teaching digest."""
    if not (isinstance(t, dict) and good(t.get("teacherSummary")) and good(t.get("elementarySummary"))
            and good(t.get("memory")) and good(t.get("concept")) and good(t.get("extension"))
            and good(t.get("source"))):
        return False
    opts = t.get("optionExplanations") or {}
    if not isinstance(opts, dict) or set(opts) != LETTERS:
        return False
    if not all(isinstance(opts[L], dict) and good(opts[L].get("teacher")) and good(opts[L].get("elementary"))
               and good(opts[L].get("reason")) for L in LETTERS):
        return False
    if type(t.get("hasExamCalculation")) is not bool:
        return False
    # Older native G5 pre-dates duplication of this attestation into lesson
    # content. Accept it only from the actual issuer, for an explicitly absent
    # calculation. Never override a present nested value or relax math lessons.
    reviewed_non_calculation = (
        envelope_calculation_reviewed is True and t["hasExamCalculation"] is False
        and "examCalculation" in t and t["examCalculation"] is None
        and "calculationReviewed" not in t
    )
    if t.get("calculationReviewed") is not True and not reviewed_non_calculation:
        return False
    if t["hasExamCalculation"]:
        c = t.get("examCalculation") or {}
        if not (isinstance(c.get("given"), list) and len(c["given"]) >= 1
                and all(good(x) for x in c["given"])
                and good(c.get("formulaUse"))
                and isinstance(c.get("substitution"), list) and c["substitution"]
                and all(good(x) for x in c["substitution"])
                and isinstance(c.get("steps"), list) and c["steps"]
                and all(good(x) for x in c["steps"])
                and good(c.get("result"))
                and c.get("option") == official_answer):
            return False
    elif t.get("examCalculation"):
        # No irrelevant examples or "no amount" placeholders masquerading as a calculation.
        return False
    return True


def teaching_complete(q: dict, subject: str, official_answer: str, *,
                      native_g5_applied: bool = False) -> bool:
    evidence = q.get("teachingQaEvidence") or {}
    if not (q.get("teachingQaStatus") == "PASS" and q.get("uiQaStatus") == "PASS"
            and q.get("studentReleaseApproved") is True
            and teaching_content_complete(
                q.get("teaching") or {}, subject, official_answer,
                envelope_calculation_reviewed=(
                    evidence.get("calculationReviewed") if native_g5_applied else None))):
        return False
    return bool(good(evidence.get("reviewer")) and good(evidence.get("reviewedAt"))
                and good(evidence.get("evidencePath")) and evidence.get("allFourOptionsReviewed") is True
                and evidence.get("calculationReviewed") is True)

def verify_bytes(source: Path, rel: str, expected: str) -> bool:
    try:
        if not isinstance(rel,str) or ".." in Path(rel).parts or Path(rel).is_absolute():
            return False
        file = source / rel
        if not file.resolve().is_relative_to(source.resolve()):
            return False
        if file.is_symlink() or any(x.is_symlink() for x in file.parents if x != source.parent):
            return False
        if not file.is_file() or digest(file.read_bytes()) != expected:
            return False
        from PIL import Image
        with Image.open(file) as im:
            im.load()
            return im.format == "WEBP" and im.width > 0 and im.height > 0 and im.height < 2000
    except (OSError, ValueError, ImportError):
        return False

def certificate_exists(source: Path, proof: dict, field: str, hash_field: str) -> bool:
    """Reject synthetic PASS flags without the original SHA-pinned review document."""
    relative = proof.get(field)
    digest_expected = proof.get(hash_field)
    if not isinstance(relative, str) or not relative or not SHA.fullmatch(str(digest_expected)):
        return False
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.suffix.lower() not in {".json", ".md", ".txt"}:
        return False
    document = source / path
    return document.is_file() and not document.is_symlink() and digest(document.read_bytes()) == digest_expected


def certificates_complete(source: Path, q: dict, item: dict, shared: dict) -> bool:
    """Source page, OCR, official final, independent solve and teaching audit all exist."""
    checks = [
        (item.get("visualReviewEvidence") or {}, "reference", "referenceSha256"),
        (q.get("textQaEvidence") or {}, "evidencePath", "evidenceSha256"),
        (q.get("officialFinalQaEvidence") or {}, "evidencePath", "evidenceSha256"),
        (q.get("independentSolve") or {}, "auditEvidencePath", "auditEvidenceSha256"),
        (q.get("teachingQaEvidence") or {}, "evidencePath", "evidenceSha256"),
        (q.get("uiQaEvidence") or {}, "evidencePath", "evidenceSha256"),
    ]
    for sid in shared_material_ids(q) or []:
        ev = shared[sid].get("visualReviewEvidence") or {}
        checks.append((ev, "reference", "referenceSha256"))
    return all(certificate_exists(source, evidence, field, hash_field)
               for evidence, field, hash_field in checks)


# Keep the three already-admitted non-batch formats separate from the JSON
# batch validator. A manifest-supplied file hash is not an authorization.
_HISTORICAL_VISUAL_REPORTS = {
    "sudu/DEMO_VISUAL_QA.md":
        "50506b98dba9b3da2d58dd485fe2fe64aaf8e4f16b89efbe91313702b7a66124",
    "sudu/data/processed/115/VISUAL_QA_2026-10-22.json":
        "ca6507c62081bc1bbfa30cdd24172484a1c9b25b517ab04f7ae0f4caa74fa142",
    "sudu/data/processed/115/VISUAL_QA_2026-10-22_B2.json":
        "9a28eefef299d2b50f81c623cd4316b51f0091c0ecb705055c8bf12ba1815aa5",
}
# Exact legacy reports from frozen QA cf9427439d3c5e01b9bc3ffd65f33d9d86fdf5ab.
# Pin the actual file bytes even when an old manifest has no reference hash.
_HISTORICAL_LEGACY_RECORDS = {
    "sudu/data/processed/114/VISUAL_QA_BATCH_01_2026-10-22.json":
        "138fd565d64d4915b0a18bdc4e94d4d96ff75bf34d439f148492f7d050a3e5cd",
    "sudu/data/processed/115/VISUAL_QA_BATCH_03_2026-10-22.json":
        "6ea18c9ce3517c20305f79dfa8dc41b25bc213ce9e7b6070cf1bb80fd69999df",
}


def _visual_unique_object(pairs):
    """Reject duplicate JSON keys at every object depth before schema dispatch."""
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate visual certificate JSON key: " + key)
        obj[key] = value
    return obj


def _visual_json(payload: bytes):
    return json.loads(payload, object_pairs_hook=_visual_unique_object)


_SHARED_VISUAL_ID = re.compile(r"(114|115)-(00-C|00-E|00-MB|09-1|09-2)-SHARED-[0-9]+(?:-[0-9]+)*")


def _visual_sha(value) -> bool:
    return isinstance(value, str) and bool(SHA.fullmatch(value))


def _visual_crop(value) -> bool:
    return (isinstance(value, list) and len(value) == 4
            and all(type(v) is int for v in value)
            and 0 <= value[0] < value[2] and 0 <= value[1] < value[3])


def _visual_geometry(source: Path, item: dict, identity: str, row: dict,
                     historical_output: list[int] | None = None) -> bool:
    """Authenticate both files before checking the crop and decoded dimensions."""
    match = QID.fullmatch(identity) or _SHARED_VISUAL_ID.fullmatch(identity)
    if match is None:
        return False
    year, paper = match.group(1, 2)
    rel = item.get("source")
    if not isinstance(rel, str) or len(Path(rel).parts) != 6:
        return False
    if Path(rel).parts[:5] != ("sudu", "data", "original", year, paper):
        return False
    kind = "shared" if "-SHARED-" in identity else "single"
    if not asset_rel_ok(item.get("output"), int(year), identity, kind):
        return False

    def size_of(name, sha):
        if not _visual_sha(sha) or not isinstance(name, str):
            return None
        path = source / name
        if (not path.resolve().is_relative_to(source.resolve()) or path.is_symlink()
                or any(x.is_symlink() for x in path.parents if x != source.parent)):
            return None
        from PIL import Image
        data = path.read_bytes()
        if digest(data) != sha:
            return None
        with Image.open(BytesIO(data)) as im:
            if im.format != "WEBP":
                return None
            im.load()
            return list(im.size)

    try:
        page = size_of(rel, item.get("sourceSha256"))
        output = size_of(item.get("output"), item.get("sha256"))
    except (OSError, ValueError, ImportError, RuntimeError):
        return False
    crop = item.get("crop")
    if page is None or output is None or not _visual_crop(crop):
        return False
    left, top, right, bottom = crop
    target_size = historical_output if historical_output is not None else [right-left, bottom-top]
    if right > page[0] or bottom > page[1] or output != target_size:
        return False
    for record, key, measured in ((item, "sourceSize", page), (item, "outputSize", output),
                                  (row, "sourcePageSize", page), (row, "reviewedWebpSize", output)):
        if key in record:
            declared = record[key]
            if (not isinstance(declared, list) or any(type(v) is not int for v in declared)
                    or declared != measured):
                return False
    return True



# The pinned DEMO report describes these carried-over WebPs in prose, not
# table rows. The source crop and resized output are distinct in that archive.
_HISTORICAL_ACCOUNTING = {
    "115-09-2-02": ("f3b847cf2d16a4e217ecbdf6d6af3b0daeb48a817804e415c1e24d84815670bf", [90, 399, 1310, 750], 310),
    "115-09-2-03": ("16e5634a17680ca04fc76d82f72ef1e76c423aa5e5ed80062c0cec63b7c05163", [90, 751, 1310, 954], 170),
    "115-09-2-04": ("3b1493b56ac9296369fdbdf8771bf20dcfb86b90b74810324ad6ec22aba9123d", [90, 956, 1310, 1161], 168),
    "115-09-2-05": ("85e6398a3252c22a11455b5b7647d035ef6cd0bffe1887a4cf1010c58ec4e6aa", [90, 1161, 1310, 1440], 247),
    "115-09-2-06": ("260ff739935f3ac116b51e4b81f3c0397c4dfcb142e50a60002a4861fca2c900", [90, 1439, 1310, 1681], 222),
}


def _historical_visual_report(source: Path, rel: str, payload: bytes, item: dict,
                              identity: str) -> bool:
    """Validate the row in an exact, previously admitted non-batch report."""
    resized = _HISTORICAL_ACCOUNTING.get(identity)
    historical_output = None
    if resized:
        sha, crop, height = resized
        if not (item["sha256"] == sha and item.get("crop") == crop
                and item.get("source") ==
                "sudu/data/original/115/09-2/p002-fc88e0109e-v2-w1400-q66.webp"
                and item.get("sourceSha256") ==
                "b5837f1e08aef7dae1e935c4d7f80f9fbbe2cc5607236ad94652f04874604d3f"):
            return False
        historical_output = [1167, height]
    if rel.endswith(".md"):
        if historical_output is not None:
            return _visual_geometry(source, item, identity, {}, historical_output)
        q = QID.fullmatch(identity)
        if q is None or q.group(1) != "115":
            return False
        number = int(q.group(3))
        subject = subject_for(115, q.group(2), number)
        crop = item.get("crop")
        if not _visual_crop(crop):
            return False
        fields = [subject, str(number), ",".join(map(str, crop)),
                  f"{crop[2]-crop[0]}×{crop[3]-crop[1]}", "PASS", "`" + item["sha256"] + "`"]
        matches = [line for line in payload.decode("utf-8").splitlines()
                   if line.startswith("|") and [x.strip() for x in line.split("|")[1:-1]] == fields]
        return len(matches) == 1 and _visual_geometry(source, item, identity, {})

    try:
        report = _visual_json(payload)
    except (ValueError, RecursionError):
        return False
    if not isinstance(report, dict):
        return False
    rows = []
    shared = "-SHARED-" in identity
    field = "sharedMaterialId" if shared else "questionId"
    # The pinned October report explicitly records later visual rechecks in a
    # separate section. Read the recheck first for the same exact image version;
    # do not apply that precedence to any new or unpinned certificate.
    keys = ("sharedMaterials",) if shared else ("repairRechecks", "questions")
    for key in keys:
        for row in report.get(key, []):
            if (row.get(field) == identity
                    and row.get("assetSha256", row.get("sha256")) == item["sha256"]):
                rows.append(row)
        if rows:
            break
    if len(rows) != 1:
        return False
    row = rows[0]
    return bool(row.get("result") == "PASS_ASSISTANT_VISUAL_QA"
                and row.get("asset", row.get("output")) == item.get("output")
                and row.get("crop") == item.get("crop")
                and row.get("source") == item.get("source")
                and ("sourceSha256" not in row or row["sourceSha256"] == item.get("sourceSha256"))
                and _visual_geometry(source, item, identity, {}, historical_output))


def visual_certificate(source: Path, item: dict, identity: str) -> bool:
    """Validate image-only QA; never infer approval from SHA equality alone."""
    question = QID.fullmatch(identity) if isinstance(identity, str) else None
    shared = _SHARED_VISUAL_ID.fullmatch(identity) if isinstance(identity, str) else None
    if not shared and (not question or int(question.group(3)) < 1):
        return False
    evidence = item.get("visualReviewEvidence")
    if not isinstance(evidence, dict):
        return False
    rel = evidence.get("reference")
    if (not _visual_sha(item.get("sha256"))
            or evidence.get("reviewedSha256") != item.get("sha256")
            or not isinstance(rel, str) or not rel):
        return False
    p = Path(rel)
    if p.is_absolute() or ".." in p.parts or p.suffix not in {".json", ".md"}:
        return False
    record = source / p
    try:
        if (not record.resolve().is_relative_to(source.resolve()) or record.is_symlink()
                or not record.is_file()):
            return False
        payload = record.read_bytes()
    except (OSError, ValueError, RuntimeError):
        return False
    expected = evidence.get("referenceSha256")
    if expected is not None and (not _visual_sha(expected) or digest(payload) != expected):
        return False

    # Historical, separately reviewed reports remain usable only at the pinned
    # paths and exact hashes. They cannot serve as authority for new batches.
    if expected is not None and _HISTORICAL_VISUAL_REPORTS.get(rel) == expected:
        return _historical_visual_report(source, rel, payload, item, identity)

    if p.suffix != ".json":
        return False
    try:
        parsed = _visual_json(payload)
    except (ValueError, RecursionError):
        return False
    if not isinstance(parsed, dict):
        return False
    if "records" in parsed:
        # Caller-supplied hashes authenticate bytes, not historical authority.
        # Only exact admitted reports can use the legacy records schema.
        if _HISTORICAL_LEGACY_RECORDS.get(rel) != digest(payload):
            return False
        if any(key in parsed for key in ("items", "sharedMaterials", "questions")):
            return False
        rows = parsed["records"]
        if (shared or not question or not isinstance(rows, list)
                or type(parsed.get("year")) is not int
                or parsed["year"] != int(question.group(1))):
            return False
        matches = [row for row in rows if isinstance(row, dict) and
                   identity in (row.get("questionId"), row.get("sharedMaterialId"))]
        if len(matches) != 1:
            return False
        row = matches[0]
        return bool(
            "sharedMaterialId" not in row and row.get("questionId") == identity
            and row.get("result") == "PASS" and _visual_sha(row.get("webpSha256"))
            and row.get("webpSha256") == item["sha256"] and good(row.get("webpPath"))
            and row.get("webpPath") == item.get("output")
            and good(row.get("sourcePagePath"))
            and row.get("sourcePagePath") == item.get("source")
            and _visual_sha(row.get("sourceSha256"))
            and row.get("sourceSha256") == item.get("sourceSha256")
            and _visual_crop(row.get("cropPixels"))
            and row.get("cropPixels") == item.get("crop")
            and _visual_geometry(source, item, identity, {}))

    # Recognize only the batch schema, not unrelated historical report formats.
    if "questions" in parsed:
        return False
    year = parsed.get("year")
    if type(year) is not int or year not in YEARS or not identity.startswith(f"{year}-"):
        return False

    is_shared = shared is not None
    expected_collection = "sharedMaterials" if is_shared else "items"
    matches = []
    for collection, identity_field, other_field, pattern in (
            ("items", "questionId", "sharedMaterialId", QID),
            ("sharedMaterials", "sharedMaterialId", "questionId", _SHARED_VISUAL_ID)):
        rows = parsed.get(collection, [])
        if not isinstance(rows, list):
            return False
        for row in rows:
            if not isinstance(row, dict) or other_field in row:
                return False
            name = row.get(identity_field)
            if not isinstance(name, str) or not pattern.fullmatch(name):
                return False
            if name == identity:
                matches.append((collection, row))
    if len(matches) != 1 or matches[0][0] != expected_collection:
        return False
    row = matches[0][1]

    # Require every provenance field to be present and well-typed before
    # comparing it, so missing fields cannot pass as None == None.
    if not (_visual_sha(item.get("sha256")) and _visual_sha(row.get("reviewedWebpSha256"))
            and good(item.get("output")) and good(row.get("reviewedWebpPath"))
            and good(item.get("source")) and good(row.get("sourcePagePath"))
            and _visual_sha(item.get("sourceSha256"))
            and _visual_sha(row.get("sourcePageSha256"))
            and _visual_crop(item.get("crop")) and _visual_crop(row.get("cropPixels"))):
        return False

    # Check the required visual criteria by name; a nonempty dict of true
    # values with missing/misspelled keys is not a complete visual review.
    criteria = row.get("criteria")
    # Genuine 2026-10-23 batches (verified on qa/114-115-official-visual-review)
    # name these differently: 114 questions complete_stem+no_neighboring_question,
    # 115 questions complete_stem+no_other_question, 115 shared material
    # shared_passage_both_sections_complete+no_adjacent_question. Require one
    # completeness and one isolation criterion from those observed names.
    completeness = ({"shared_passage_both_sections_complete"} if is_shared
                    else {"complete_stem"})
    isolation = {"no_neighboring_question", "no_other_question",
                 "no_adjacent_question"}
    if not (isinstance(criteria, dict)
            and completeness & criteria.keys()
            and isolation & criteria.keys()
            and all(isinstance(k, str) and v is True for k, v in criteria.items())):
        return False

    return bool(
        row.get("result") == "PASS"
        and row["reviewedWebpSha256"] == item["sha256"]
        and row["reviewedWebpPath"] == item["output"]
        and row["sourcePagePath"] == item["source"]
        and row["sourcePageSha256"] == item["sourceSha256"]
        and row["cropPixels"] == item["crop"]
        and _visual_geometry(source, item, identity, row)
        and good(row.get("reviewedAt") or row.get("qaReviewedAt")
                 or parsed.get("reviewedAt"))
        and good(row.get("reviewer") or row.get("qaReviewer")
                 or parsed.get("reviewer")))


def certified_visual_assets(source: Path, q: dict, item: dict, shared: dict) -> list[tuple[str, str, str]] | None:
    """Return original source path, destination basename and sha for review-only assets."""
    if not image_proof(q, item, shared, source):
        return None
    qid = q["questionId"]
    if not visual_certificate(source,item,qid):
        return None
    ids = shared_material_ids(q)
    if ids is None:
        return None
    assets = [(item["output"], qid, item["sha256"])]
    for sid in ids:
        group = shared.get(sid)
        if not group or not visual_certificate(source,group,sid):
            return None
        assets.append((group["output"], sid, group["sha256"]))
    if not all(verify_bytes(source,rel,sha) for rel,_,sha in assets):
        return None
    return assets


def public_question(q: dict, year: int, subject: str, image_path: str) -> dict:
    t = q["teaching"]
    calc = t["examCalculation"] if t["hasExamCalculation"] else None
    lines = []
    if calc:
        lines = (
            ["已知條件："+x for x in calc["given"]]
            + ["公式用途："+calc["formulaUse"]]
            + ["代入："+x for x in calc["substitution"]]
            + calc["steps"]
            + ["結果："+calc["result"]+(("；單位："+calc["unit"]) if calc.get("unit") else ""),
               "對應選項："+calc["option"]]
        )
    return {
        "id": q["originalQuestionNumber"], "canonicalId":q["questionId"],
        "year":year, "subject":subject, "topic":str(t.get("topic") or subject),
        "question":q["question"], "options":q["options"], "answer":q["officialFinalAnswer"].upper(),
        "memory":re.sub(r"\*\*(.*?)\*\*",r"\1",t["memory"]),
        "highlights":t.get("highlights") or [],
        "concept":t["concept"],"extension":t["extension"],
        "formula":str(t.get("formula") or ""),"sourceText":t["source"],"extra":t.get("extra") or {},
        "teacherSummary":t["teacherSummary"], "elementarySummary":t["elementarySummary"],
        "optionExplanations":t["optionExplanations"],
        "examCalculation":{"hasExamCalculation":bool(calc),"lines":lines} if calc else None,
        "image":image_path,
        "imageSha256":image_sha(q),
    }

def reviewed_student_batches(source: Path, year: int) -> dict[str, dict]:
    """Additive, SHA-anchored certificates without rewriting huge OCR/DB sources."""
    file = source / f"sudu/data/processed/{year}/verified-student-batch.json"
    if not file.exists():
        return {}
    data = read(file)
    if data.get("schemaVersion") != 1 or data.get("year") != year:
        raise ValueError(f"{year} invalid verified-student-batch header")
    result = {}
    for item in data.get("items", []):
        qid = item.get("questionId")
        if not isinstance(qid,str) or not QID.fullmatch(qid) or not qid.startswith(str(year)+"-"):
            raise ValueError(f"{year} wrong student certificate ID")
        if qid in result:
            raise ValueError(f"Duplicate student certificate {qid}")
        result[qid] = item
    return result


def review_document(source: Path, year: int, rel: object, qid: str) -> tuple[dict, str] | None:
    """Proof is versioned in source commit; SHA is pinned to its actual bytes."""
    if not isinstance(rel,str):
        return None
    prefix=f"sudu/data/processed/{year}/review-evidence/"
    if not rel.startswith(prefix) or Path(rel).is_absolute() or ".." in Path(rel).parts or not rel.endswith(".json"):
        return None
    path=source/rel
    if not path.resolve().is_relative_to(source.resolve()) or path.is_symlink() or not path.is_file():
        return None
    raw=path.read_bytes()
    data=json.loads(raw)
    if data.get("questionId") != qid or data.get("year") != year or data.get("schemaVersion") != 1:
        return None
    return data,digest(raw)


def official_notice_scope_certified(source: Path, year: int, q: dict, proof: dict) -> bool:
    """Fail-closed TCTE notice-scope check for one 114/115 question.

    The official notice ledger is selected from the matching year's own status
    file, while the *known* historical document schemas remain separately
    validated. A paper containing one challenged question is NEVER treated as
    a paper-wide no-objection statement.
    """
    rules = NOTICE_SCHEMA.get(year)
    if not rules or not isinstance(q, dict) or not isinstance(proof, dict):
        return False
    paper = q.get("paperCode")
    qid = q.get("questionId")
    if (not isinstance(paper, str) or paper not in (*PAPERS, "09-1", "09-2")
            or not isinstance(qid, str) or not QID.fullmatch(qid)
            or not qid.startswith(f"{year}-{paper}-")):
        return False
    base = source / f"sudu/data/processed/{year}"
    status_path = base / "official-confirmation-status.json"
    if not status_path.is_file() or status_path.is_symlink():
        return False
    try:
        status = read(status_path)
        if (status.get("schemaVersion") != 1 or status.get("year") != year
                or status.get("source") != official_source_index(year)):
            return False
        record = (status.get("confirmations") or {}).get(paper) or {}
        state = record.get("officialStatus")
        if year == 114 and record.get("perQuestionOfficialNoticeScopeEvidenceComplete") is not True:
            return False
        if state == "no_objection_submitted":
            return bool(proof.get("noObjectionForPaper") is True
                        and record.get("revisionDocumentContent") == "not_applicable"
                        and proof.get("noCorrectionForThisQuestion") is not True
                        and proof.get("correctionForQuestionReviewed") is not True)
        if state != "question_or_answer_confirmation_document_exists":
            return False
        if proof.get("noObjectionForPaper") is True:
            return False
        if record.get("revisionDocumentContent") != "SHA_BOUND_OFFICIAL_PDF_ALL_PAGES_REVIEWED":
            return False
        expected_sha = record.get("revisionDocumentSha256")
        if (not SHA.fullmatch(str(expected_sha))
                or proof.get("confirmationPdfSha256") != expected_sha):
            return False
        # Only a same-year, flat, dated official evidence filename is allowed.
        # The historical 114/115 document dates are intentionally not hardcoded.
        ledger_relative = status.get("officialNoticeEvidencePath")
        pattern = (rf"sudu/data/processed/{year}/"
                   rf"QA_{year}_TCTE_OFFICIAL_CONFIRMATION_PDFS_[0-9]{{8}}\.json")
        if not isinstance(ledger_relative, str) or not re.fullmatch(pattern, ledger_relative):
            return False
        ledger_path = source / ledger_relative
        if (not ledger_path.is_file() or ledger_path.is_symlink()
                or not ledger_path.resolve().is_relative_to(source.resolve())):
            return False
        catalog = read(ledger_path)
        if (catalog.get("schemaVersion") != 1
                or catalog.get("year") != year
                or catalog.get("sourceIndexUrl") != official_source_index(year)
                or catalog.get(rules["allPagesReviewed"]) is not True):
            return False
        rows = [entry for entry in catalog.get("docs", [])
                if isinstance(entry, dict) and entry.get("paperCode") == paper]
        if len(rows) != 1:
            return False
        doc = rows[0]
        if (doc.get("pdfSha256") != expected_sha
                or doc.get("noticeScopeOnly") is not True
                or doc.get("pageCount") != record.get("revisionDocumentPages")
                or not isinstance(doc.get("confirmed"), list)
                or not doc["confirmed"]):
            return False
        by_id = {}
        for item in doc["confirmed"]:
            name = item.get("questionId") if isinstance(item, dict) else None
            if (not isinstance(name, str) or not QID.fullmatch(name)
                    or not name.startswith(f"{year}-{paper}-") or name in by_id):
                return False
            by_id[name] = item
        if qid not in by_id:
            return (proof.get("noCorrectionForThisQuestion") is True
                    and proof.get("correctionForQuestionReviewed") is not True)
        row = by_id[qid]
        return bool(proof.get("correctionForQuestionReviewed") is True
                    and proof.get("noCorrectionForThisQuestion") is not True
                    and row.get(rules["candidateCompared"]) == "MATCHED"
                    and row.get(rules["answerChange"]) == "NONE_OBSERVED"
                    and (not rules["requiresNamedFinalAnswerImageQa"]
                         or (proof.get("officialFinalAnswerImageQaPassed") is True
                             and row.get("publishedFinalAnswerImageIndependentlyVerified") is True))
                    and row.get("officialConfirmedAnswer") ==
                        proof.get("finalAnswer") == q.get("answer"))
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def apply_independently_certified_review(source: Path, year: int, q: dict, manifest: dict,
                                        audit: dict | None, review_policy: dict | None = None) -> dict:
    """Fail closed: a source or answer change invalidates the entire certificate.

    Never changes original QID, answer candidate, OCR source, crop or SQLite.
    OCR and answer review are separately evidenced; blind-solve doc does not
    contain the official key and is checked only after the independent solve.
    """
    if audit is None or audit.get("status") != "STUDENT_QA_APPROVED":
        return q
    qid=q["questionId"]
    if (audit.get("questionId") != qid or audit.get("year") != year
            or audit.get("questionBeforeReview") != q.get("question")
            or audit.get("optionsBeforeReview") != q.get("options")
            or audit.get("webpSha256") != (manifest or {}).get("sha256")
            or audit.get("officialPdfSha256") != pdf_sha(q,"answer")
            or audit.get("questionPdfSha256") != pdf_sha(q,"question")
            or audit.get("originalAnswerCandidate") != q.get("answer")
            or q.get("answerMatched") is not True):
        return q
    docs={}
    for key in ("ocr","official","blind","teaching","ui"):
        value=review_document(source,year,(audit.get("evidence") or {}).get(key),qid)
        if value is None:
            return q
        docs[key]=value
    ocr,off,blind,teach,ui=[docs[key][0] for key in ("ocr","official","blind","teaching","ui")]
    # P0: source-authored PASS, a reviewer field or a signed-teacher string
    # cannot certify a new student question. The active owner's policy uses a
    # DIFFERENT AI content reviewer with an authenticated exact evidence receipt.
    # The distinct-AI reviewer gate is additional to every source/answer/UI
    # check below; old five remain exact-Git-blob exceptions inside certified().
    try:
        from scripts import sudu_independent_review_gate as reviewer_gate
    except ModuleNotFoundError:
        import sudu_independent_review_gate as reviewer_gate
    policy=review_policy if review_policy is not None else reviewer_gate.policy_from_trusted_main()
    if (not isinstance(policy,dict)
            or policy.get("reviewMode")!="DISTINCT_AI_CONTENT_RECEIPT_V1"):
        return q  # Never fall back to old human-teacher signer admission.
    teaching_rel=audit["evidence"]["teaching"]
    teaching_raw=(source/teaching_rel).read_bytes()
    independently_authorized,identity_reason=reviewer_gate.certified(
        source,audit,q,manifest,teach,teaching_raw,policy=policy)
    if not independently_authorized:
        return q
    revision=text_revision(q,manifest["sha256"],source)
    if not all((
        ocr.get("questionRevision") == revision,
        ocr.get("webpSha256") == manifest["sha256"],
        ocr.get("question") == q.get("question"),
        ocr.get("options") == q.get("options"),
        ocr.get("visualTextCompared") is True,
        off.get("officialPdfSha256") == pdf_sha(q,"answer"),
        off.get("finalAnswer") == q.get("answer"),
        off.get("correctionNoticeReviewed") is True,
        off.get("officialPage") == official_source_index(year),
        official_notice_scope_certified(source,year,q,off),
        blind.get("questionRevision") == revision,
        blind.get("webpSha256") == manifest["sha256"],
        blind.get("officialAnswerHiddenDuringSolve") is True,
        blind.get("solvedWithoutOfficialAnswer") is True,
        blind.get("blindReasoning") and blind.get("answer") in LETTERS,
        "officialAnswer" not in blind and "officialPdfSha256" not in blind,
        teach.get("questionRevision") == revision,
        teach.get("allFourOptionsReviewed") is True,
        teach.get("calculationReviewed") is True,
        isinstance(teach.get("content"),dict),
        ui.get("testedQuestionRevision") == revision,
        # A changed four-option lesson/calculation MUST invalidate the old V4
        # browser receipt even if the original question/text/WebP did not move.
        # Missing digest remains allowed ONLY for the five immutable historic
        # published byte-for-byte review blobs, never for a new AI-E admission.
        (ui.get("testedTeachingDigest") ==
             reviewer_gate.digest(reviewer_gate.canonical(teach.get("content"))) or
         (identity_reason == "exact_five_historical_students_preserved"
          and ui.get("testedTeachingDigest") is None)),
        ui.get("browserSmokePassed") is True,
        ui.get("rwdPassed") is True,
        ui.get("verifiedYearQaMode") is True,
        isinstance(ui.get("ciRunUrl"),str) and ui["ciRunUrl"].startswith(
            "https://github.com/homelux-huang/7581707/actions/runs/"),
    )):
        return q
    reviewer=ocr.get("reviewer")
    date=ocr.get("reviewedAt")
    if not good(reviewer) or not good(date):
        return q
    def ev(key: str) -> dict:
        return {"reviewer":docs[key][0].get("reviewer") or reviewer,
                "reviewedAt":docs[key][0].get("reviewedAt") or date,
                "evidencePath":audit["evidence"][key],"evidenceSha256":docs[key][1]}
    reviewed=dict(q)
    reviewed.update({
        "questionVerified":True,"textQaStatus":"PASS",
        "textQaEvidence":{**ev("ocr"),"questionRevision":revision,
            "sourceImageSha256":(q.get("questionProvenance") or {}).get("pixelSourceSha256")
                or (q.get("assets") or {}).get("sourceSha256")},
        "officialFinalAnswer":off["finalAnswer"],"answerVerified":True,
        "officialCorrectionChecked":True,
        "officialFinalQaEvidence":{**ev("official"),"answerPdfSha256":pdf_sha(q,"answer"),
                                    "finalCorrectionsReviewed":True},
        "independentSolve":{
            **ev("blind"),"answer":blind["answer"],"reasoning":blind["blindReasoning"],
            "questionRevision":revision,"officialAnswerHiddenDuringSolve":True,
            "solvedWithoutOfficialAnswer":True,"solver":blind.get("solver") or reviewer,
            "solvedAt":blind.get("solvedAt") or date,
            "auditEvidencePath":audit["evidence"]["blind"],
            "auditEvidenceSha256":docs["blind"][1]},
        "teaching":teach["content"],"teachingQaStatus":"PASS",
        "teachingQaEvidence":{**ev("teaching"),"allFourOptionsReviewed":True,
                              "calculationReviewed":teach["calculationReviewed"]},
        "uiQaStatus":"PASS",
        "uiQaEvidence":ev("ui"),"studentReleaseApproved":True
    })
    return reviewed



def final_review_authorized(source: Path, q: dict, item: dict, audit: dict | None,
                            revision: str, review_policy: dict | None = None) -> tuple[bool, str]:
    """Final admission guard: source PASS flags and overlay pass-through are not authority."""
    try:
        try:
            from scripts import sudu_independent_review_gate as reviewer_gate
        except ModuleNotFoundError:
            import sudu_independent_review_gate as reviewer_gate
        policy = review_policy if review_policy is not None else reviewer_gate.policy_from_trusted_main()
        if not isinstance(policy, dict) or policy.get("reviewMode") != "DISTINCT_AI_CONTENT_RECEIPT_V1":
            return False, "trusted_ai_review_policy_missing"
        def evidence(proof):
            if not isinstance(proof, dict) or not certificate_exists(
                    source, proof, "evidencePath", "evidenceSha256"):
                raise ValueError("missing SHA-pinned evidence")
            rel = Path(proof["evidencePath"])
            path = source / rel
            root = source.resolve()
            if (rel.suffix != ".json" or not path.resolve().is_relative_to(root)
                    or any(p.is_symlink() for p in (path, *path.parents) if p != root.parent)):
                raise ValueError("unsafe evidence path")
            raw = path.read_bytes()
            doc = json.loads(raw, object_pairs_hook=reviewer_gate._no_duplicate_keys)
            if not isinstance(doc, dict):
                raise ValueError("invalid evidence object")
            return doc, raw
        teaching, raw_teaching = evidence(q.get("teachingQaEvidence"))
        if (teaching.get("questionRevision") != revision
                or teaching.get("content") != q.get("teaching")):
            return False, "teaching_document_not_current_content"
        authorized, reason = reviewer_gate.certified(
            source, audit, q, item, teaching, raw_teaching, policy=policy)
        if not authorized:
            return False, reason
        ui, _ = evidence(q.get("uiQaEvidence"))
        if ui.get("testedQuestionRevision") != revision:
            return False, "ui_question_revision_mismatch"
        digest_now = reviewer_gate.digest(reviewer_gate.canonical(q["teaching"]))
        tested = ui.get("testedTeachingDigest")
        if tested != digest_now and not (
                reason == "exact_five_historical_students_preserved" and tested is None):
            return False, "ui_teaching_digest_mismatch"
        if reason != "exact_five_historical_students_preserved":
            if ui.get("g8BridgeSchema") != "AUTHENTICATED_G8_BRIDGE_V1":
                return False, "authenticated_formal_g8_receipt_required"
            try:
                from scripts import sudu_g8_release_bridge as bridge
            except ModuleNotFoundError:
                import sudu_g8_release_bridge as bridge
            bridge.verify_native_ui_receipt(source, q, item, audit, ui)
        return True, reason
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError):
        return False, "independent_final_admission_evidence_invalid"

def snapshot(src: Path, output: Path, year: int, source_sha: str, review_policy: dict | None = None, *, diagnostics: dict | None = None) -> dict:
    d = src / f"sudu/data/processed/{year}"
    bank, manifest = read(d / "questions.json"), read(d / "webp-manifest.json")
    inventory = read(d / "inventory.json")
    questions = bank["questions"]
    certified_reviews = reviewed_student_batches(src,year)
    entries = {i["questionId"]:i for i in manifest["items"]}
    shared = {i["sharedMaterialId"]:i for i in manifest.get("sharedMaterialCrops", [])}
    db_good = bool((d/"question-bank.sqlite3").is_file()) and (
        (year == 115 and (d/"VALIDATION.json").is_file() and read(d/"VALIDATION.json").get("sqlite") == "SQLITE_ROUNDTRIP_PASS")
        or (year == 114 and bool(inventory.get("sqlite",{}).get("roundtripPass"))))
    qa_per_subject = defaultdict(lambda:{"expected":0, "candidate":0,"webpQaPass":0,"imagePreviewReady":0,"ocrQaPass":0,"finalAnswerQaPass":0,"studentReady":0})
    released, previewed, approved_files, blocked, ai = [], [], set(), [], Counter()
    seen=set()
    for q in questions:
        identity = stable(q, year)
        if not identity:
            blocked.append({"id":str(q.get("questionId")),"reason":"invalid_id_mapping"})
            continue
        qid,subject = identity
        if qid in seen:
            raise ValueError(f"Duplicate stable question ID: {qid}")
        seen.add(qid)
        item = entries.get(qid)
        reviewed = apply_independently_certified_review(src,year,q,item,certified_reviews.get(qid),review_policy)
        # The overlay returns a fresh dict only after native issuer and
        # review authorization checks. Source-only QA flags cannot opt in.
        native_g5_applied = reviewed is not q
        q = reviewed
        qa_per_subject[subject]["candidate"] += 1
        image_ok = image_proof(q, item, shared, src)
        if individual_image_proof(q,item,src):
            qa_per_subject[subject]["webpQaPass"] += 1
        certified = certified_visual_assets(src,q,item,shared) if image_ok else None
        if certified is not None:
            image_list=[]
            for source_rel,asset_id,asset_sha in certified:
                destination_rel=f"data/approved/webp/{year}/{asset_id}.webp"
                destination=output/"sudu"/destination_rel
                destination.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src/source_rel,destination)
                approved_files.add(destination.resolve())
                image_list.append({"image":destination_rel,"sha256":asset_sha})
            previewed.append({
                "canonicalId":qid,"year":year,"subject":subject,
                "questionNumber":q["originalQuestionNumber"],
                "image":image_list[0]["image"],"imageSha256":image_list[0]["sha256"],
                "sharedImages":image_list[1:],
                "reviewStage":"image_qa_pass_only",
            })
            qa_per_subject[subject]["imagePreviewReady"] += 1
        revision = text_revision(q, item.get("sha256", "") if item else "", src)
        ocr_ok, official_ok = source_proof(q,image_ok,db_good,revision)
        qa_per_subject[subject]["ocrQaPass"] += int(ocr_ok)
        qa_per_subject[subject]["finalAnswerQaPass"] += int(official_ok)
        solve = independently_solved(q,revision)
        ai[solve] += 1
        if diagnostics is not None:
            diagnostics[qid] = {"solve": solve, "ocr": ocr_ok, "official": official_ok}
        reason = ("image_pending" if not image_ok else "ocr_or_db_pending" if not ocr_ok
                  else "official_final_pending" if not official_ok else "ai_"+solve if solve != "matched"
                  else "teaching_pending")
        if not (ocr_ok and official_ok and solve == "matched"
                and teaching_complete(q,subject,str(q.get("officialFinalAnswer","")).upper(),
                                      native_g5_applied=native_g5_applied)):
            blocked.append({"id":qid,"reason":reason})
            continue
        if not certificates_complete(src,q,item,shared):
            blocked.append({"id":qid,"reason":"sha_pinned_qa_certificate_missing"})
            continue
        authorized, authorization_reason = final_review_authorized(
            src, q, item, certified_reviews.get(qid), revision, review_policy)
        if not authorized:
            blocked.append({"id":qid,"reason":"independent_review_"+authorization_reason})
            continue
        rel = item["output"]
        if not verify_bytes(src,rel,item["sha256"]):
            blocked.append({"id":qid,"reason":"asset_sha_or_decode_failed"})
            continue
        shared_ids = shared_material_ids(q) or []
        if not all(verify_bytes(src,shared[s]["output"],shared[s]["sha256"]) for s in shared_ids):
            blocked.append({"id":qid,"reason":"shared_asset_sha_or_decode_failed"})
            continue
        location = f"data/approved/webp/{year}/{qid}.webp"
        target = output / "sudu" / location
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src/rel,target)
        approved_files.add(target.resolve())
        released.append(public_question(q,year,subject,location))
        qa_per_subject[subject]["studentReady"] += 1
    if diagnostics is not None:
        for issue in blocked:
            if issue["id"] in diagnostics:
                diagnostics[issue["id"]]["reason"] = issue["reason"]
    expected = int(inventory.get("expected",manifest.get("expected",COUNT[year])))
    if expected != COUNT[year] or len(questions) != expected or len(entries) != expected or len(seen) != expected:
        raise ValueError(f"{year} mismatch expected/candidates/manifest/IDs: {expected}/{len(questions)}/{len(entries)}/{len(seen)}")
    # Revoke obsolete public copies; originals in QA source branch remain untouched.
    webp_dir = output / f"sudu/data/approved/webp/{year}"
    for p in webp_dir.glob("*.webp") if webp_dir.exists() else []:
        if p.resolve() not in approved_files:
            p.unlink()
    out = {"schemaVersion":1,"year":year,"sourceSha":source_sha,"expected":expected,
           "approvedCount":len(released),"questions":released}
    dump(output / f"sudu/data/approved/{year}.json",out)
    # Public preview contains ONLY individually reviewed original WebP images.
    # Never serialize draft OCR, answer candidates, option keys or teaching.
    dump(output / f"sudu/data/approved/preview/{year}.json",{
        "schemaVersion":1,"year":year,"expected":expected,"sourceSha":source_sha,
        "imagePreviewCount":len(previewed),"questions":previewed
    })
    shared_pass = sum(x.get("qaStatus") == "PASS" and
                      (x.get("visualReviewEvidence") or {}).get("reviewedSha256") == x.get("sha256")
                      for x in shared.values())
    return {
        "year":year,"expected":expected,"candidate":len(questions),
        "webpGenerated":len(entries), "webpQaPass":sum(x["webpQaPass"] for x in qa_per_subject.values()),
        "sharedWebpQaPass":shared_pass, "sharedWebpTotal":len(shared),
        "ocrCandidate":int(inventory.get("rawOcrRecords",len(questions))),
        "ocrQaPass":sum(x["ocrQaPass"] for x in qa_per_subject.values()),
        "officialCandidateMatches":int(inventory.get("answerCandidatesMatchedAcrossTextAndImage",
                                              inventory.get("officialPdfTextAnswerMatched",0))),
        "officialFinalQaPass":sum(x["finalAnswerQaPass"] for x in qa_per_subject.values()),
        "aiSolvedMatched":ai["matched"],"aiMismatch":ai["mismatch"],"aiNotChecked":ai["not_checked"],
        "approvedCount":len(released), "imagePreviewCount":len(previewed),
        "imagePreviewPercent":round(100*len(previewed)/expected,1),
        "imageQaPercent":round(100*sum(x["webpQaPass"] for x in qa_per_subject.values())/expected,1),
        "approvedPercent":round(100*len(released)/expected,1),
        "subjects":dict(sorted(qa_per_subject.items())),
        "pending":len(blocked), "pendingReasonCounts":dict(Counter(x["reason"] for x in blocked)),
        "reviewStatus":"not_all_gates_passed" if len(released)<expected else "all_question_gates_passed",
        "sourceSha":source_sha,
    }

def publication_provenance(source_sha: str, source_tree_signature: str = "") -> dict:
    """Pin the importer script so stricter gates always re-evaluate previous approvals."""
    return {
        "ref": "qa/114-115-official-visual-review",
        "commit": source_sha,
        "sourceTreeSignature": source_tree_signature or source_sha,
        "certificationSchemaVersion": "student-reviewed-batch-v1",
        "publisherCodeSha256": digest(Path(__file__).read_bytes()),
    }


def stage(source: Path, dest: Path, source_sha: str, source_tree_signature: str = "", *, review_policy: dict | None = None, diagnostics: dict | None = None):
    if review_policy is not None:
        from scripts import sudu_independent_review_gate as reviewer_gate
        if not reviewer_gate._ai_registry_exactly_matches_protected_main_policy(review_policy):
            raise ValueError("explicit publisher policy must equal current protected main")
    report = { "schemaVersion":1, "dataStage":"qa_verified_only",
        "notYetLiveUntilPagesSuccess":True,
        "provenance": publication_provenance(source_sha, source_tree_signature),
        "years":{}}
    for year in YEARS:
        report["years"][str(year)] = snapshot(source,dest,year,source_sha,review_policy,diagnostics=diagnostics)
    dump(dest/"sudu/data/approved/progress.json",report)
    return report

def site_check(dest: Path):
    status=read(dest/"sudu/data/approved/progress.json")
    for year in YEARS:
        p=read(dest/f"sudu/data/approved/{year}.json")
        qs=p["questions"]
        assert p["year"]==year and p["expected"]==COUNT[year]
        assert len(qs)==p["approvedCount"]==status["years"][str(year)]["approvedCount"]
        seen=set()
        preview_file=read(dest/f"sudu/data/approved/preview/{year}.json")
        pictures=preview_file.get("questions")
        assert isinstance(pictures,list)
        assert preview_file["year"]==year and preview_file["expected"]==COUNT[year]
        assert preview_file["imagePreviewCount"]==len(pictures)==status["years"][str(year)].get("imagePreviewCount",0)
        seen_preview=set()
        for item in pictures:
            identity=item["canonicalId"]
            assert identity not in seen_preview and QID.fullmatch(identity)
            seen_preview.add(identity)
            assert item["year"]==year and item["reviewStage"]=="image_qa_pass_only"
            assert item["image"]==f"data/approved/webp/{year}/{identity}.webp"
            assert digest((dest/"sudu"/item["image"]).read_bytes())==item["imageSha256"]
            for shared_image in item["sharedImages"]:
                assert shared_image["image"].startswith(f"data/approved/webp/{year}/{year}-")
                assert digest((dest/"sudu"/shared_image["image"]).read_bytes())==shared_image["sha256"]
            # Public image-only previews MUST NEVER leak answer candidates or OCR.
            assert not ({"answer","question","options","teaching","memory","independentSolve"} & set(item))
        for q in qs:
            qid=q["canonicalId"]
            assert qid not in seen and QID.fullmatch(qid)
            seen.add(qid)
            assert q["year"]==year and q["answer"] in LETTERS
            assert len(q["options"])==4 and all(good(x) for x in q["options"])
            assert set(q["optionExplanations"])==LETTERS
            assert all(good(q["optionExplanations"][l]["teacher"]) and good(q["optionExplanations"][l]["elementary"]) for l in LETTERS)
            c=q.get("examCalculation")
            if c is not None:
                assert c["hasExamCalculation"] is True and len(c["lines"])>=5
            path=dest/"sudu"/q["image"]
            assert path.is_file() and path.suffix==".webp"
            assert digest(path.read_bytes()) == q["imageSha256"], qid
    return status

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("command",choices=("stage","check"))
    parser.add_argument("--source",type=Path)
    parser.add_argument("--dest",type=Path,default=Path("."))
    parser.add_argument("--sha",default="unknown")
    parser.add_argument("--signature",default="")
    a=parser.parse_args()
    if a.command=="stage":
        if a.source is None:
            parser.error("--source is required")
        print(json.dumps(stage(a.source,a.dest,a.sha,a.signature),ensure_ascii=False,indent=2))
    else:
        result=site_check(a.dest)
        print("PASS: only QA-released 114/115 records can enter the official Pages artifact:",{k:v["approvedCount"] for k,v in result["years"].items()})

if __name__=="__main__":
    main()
