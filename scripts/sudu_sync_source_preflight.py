"""Fail before staging if a SHA-pinned sync checkout is incomplete or modified.

This is a transport/completeness check, not a visual or student QA approval.
The existing publisher still validates its own SHA-256, geometry and gates.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from decimal import Decimal
import os
from pathlib import Path
import stat
import sys
import subprocess

INPUTS = (
    ("tree", "sudu/data/processed/114"),
    ("tree", "sudu/data/processed/115"),
    ("tree", "sudu/data/original/114"),
    ("tree", "sudu/data/original/115"),
    ("blob", "sudu/DEMO_VISUAL_QA.md"),
)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def tree_entries(root, commit, recursive=False, *, inputs_only=True):
    args = ["ls-tree", "-z"]
    if recursive:
        args.append("-r")
    paths = [p for _, p in INPUTS] if inputs_only else []
    raw = git(root, *args, commit, "--", *paths)
    entries = {}
    for entry in raw.split(b"\0"):
        if not entry:
            continue
        info, name = entry.split(b"\t", 1)
        mode, kind, oid = info.decode("ascii").split()
        rel = name.decode("utf-8")
        if rel in entries:
            raise ValueError(f"duplicate input path: {rel}")
        entries[rel] = (mode, kind, oid)
    return entries


def verify_blob(root, rel, oid, algorithm):
    parts = Path(rel).parts
    if not parts or Path(rel).is_absolute() or ".." in parts:
        raise ValueError(f"unsafe input path: {rel}")
    path = root / rel
    for parent in (path, *path.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError(f"symlink input: {rel}")
    try:
        info = path.stat()
    except FileNotFoundError as exc:
        raise ValueError(f"missing checkout input: {rel}") from exc
    if not stat.S_ISREG(info.st_mode) or (rel.endswith(".webp") and not info.st_size):
        raise ValueError(f"invalid checkout input: {rel}")
    digest = hashlib.new(algorithm)
    digest.update(f"blob {info.st_size}\0".encode("ascii"))
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    if digest.hexdigest() != oid:
        raise ValueError(f"checkout bytes do not match pinned Git blob: {rel}")


def checkout_root(source):
    # Check the lexical path BEFORE resolve() can hide a symlink. A symlink
    # anywhere in the root's ancestry is not an acceptable QA transport.
    root = Path(source).absolute()
    if ".." in root.parts:
        raise ValueError(f"unsafe source root: {root}")
    for part in (root, *root.parents):
        if part.is_symlink():
            raise ValueError(f"symlink source root or ancestor: {part}")
    if not root.is_dir():
        raise ValueError(f"missing source root: {root}")
    return root.resolve(strict=True)


def verify_inventory(root, allowed):
    """Inspect physical directory entries, including ignored/untracked files.

    No git-status filter, no symlink following, and no unbound empty directories.
    .git is transport metadata, not a Publisher data root. Worktrees may use a
    regular .git pointer file instead of a directory.
    """
    dirs = {parent.as_posix() for name in allowed
            for parent in Path(name).parents if parent != Path(".")}
    stack = [root]
    while stack:
        directory = stack.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                rel = path.relative_to(root).as_posix()
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError(f"symlink input: {rel}")
                if rel == ".git" and (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                    continue
                if stat.S_ISDIR(mode):
                    if rel not in dirs:
                        raise ValueError(f"unexpected checkout directory: {rel}")
                    stack.append(path)
                elif not stat.S_ISREG(mode) or rel not in allowed:
                    raise ValueError(f"unexpected checkout input: {rel}")


def verify_declared_dependencies(root, blobs):
    """Check the actual source-path fields used by Publisher and its gates.

    A missing optional certificate field stays absent; a nonempty declared
    dependency must identify a regular pinned input. This is not a QA PASS.
    Policy/code/owner G8 reports are separate protected-main dependencies,
    not data from the source QA checkout. Private G6 transport is not read by
    normal sync. No QA-supplied path can use .git or another unbound sibling.
    """
    def require_ref(value, field):
        if value is None or value == "":
            return
        if (not isinstance(value, str) or value not in blobs
                or "\\" in value or Path(value).is_absolute()
                or ".." in Path(value).parts or Path(value).as_posix() != value):
            raise ValueError(f"unbound declared source dependency: {field}: {value!r}")

    def read_doc(rel):
        data = json.loads((root / rel).read_bytes())
        if not isinstance(data, dict):
            raise ValueError(f"invalid source dependency document: {rel}")
        return data

    def proof_ref(row, key, field):
        proof = row.get(key)
        if isinstance(proof, dict):
            require_ref(proof.get(field), f"{row.get('questionId') or row.get('sharedMaterialId')}.{key}.{field}")

    for year in (114, 115):
        base = f"sudu/data/processed/{year}/"
        bank = read_doc(base + "questions.json")
        manifest = read_doc(base + "webp-manifest.json")
        for row in bank["questions"]:
            for key in ("textQaEvidence", "officialFinalQaEvidence", "teachingQaEvidence", "uiQaEvidence"):
                proof_ref(row, key, "evidencePath")
            proof_ref(row, "independentSolve", "auditEvidencePath")
            extraction = row.get("extraction") or {}
            overlay = extraction.get("correctionOverlay") if isinstance(extraction, dict) else None
            if isinstance(overlay, dict):
                require_ref(overlay.get("tableEvidencePath"), f"{row.get('questionId')}.tableEvidencePath")
        for row in manifest["items"] + manifest.get("sharedMaterialCrops", []):
            identity = row.get("questionId") or row.get("sharedMaterialId")
            for field in ("source", "output"):
                require_ref(row.get(field), f"{identity}.{field}")
            proof_ref(row, "visualReviewEvidence", "reference")
        status = base + "official-confirmation-status.json"
        if status in blobs:
            require_ref(read_doc(status).get("officialNoticeEvidencePath"), f"{year}.officialNoticeEvidencePath")
        batch = base + "verified-student-batch.json"
        if batch in blobs:
            for row in read_doc(batch)["items"]:
                for kind in ("ocr", "official", "blind", "teaching", "ui"):
                    require_ref((row.get("evidence") or {}).get(kind), f"{row.get('questionId')}.audit.{kind}")
                rel = row.get("independentAiContentEvidence")
                require_ref(rel, f"{row.get('questionId')}.independentAiContentEvidence")
                if rel:
                    require_ref(read_doc(rel).get("reviewNotesPath"), f"{row.get('questionId')}.reviewNotesPath")


def source_signature(source, expected_commit, *, isolated=False):
    """Hash the five input roots, verifying actual bytes before stage.

    Production callers MUST use isolated=True, with an exact non-cone sparse
    checkout. The default preserves the signature-only helper contract for a
    clean full checkout (other committed files may be present, but no extras).
    """
    root = checkout_root(source)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("source must be the root of its own checkout")
    actual = git(root, "rev-parse", "HEAD").decode().strip()
    if actual != expected_commit:
        raise ValueError(f"source HEAD mismatch: {actual} != {expected_commit}")
    roots = tree_entries(root, actual)
    signature = hashlib.sha256(b"sudu-source-tree-signature-v2\n")
    for kind, path in INPUTS:
        entry = roots.get(path)
        if entry is None or entry[1] != kind:
            raise ValueError(f"missing committed {kind}: {path}")
        signature.update(f"{path}\t{entry[2]}\n".encode("utf-8"))
    blobs = tree_entries(root, actual, recursive=True)
    for year in (114, 115):
        original = f"sudu/data/original/{year}/"
        if not any(p.startswith(original) and p.endswith(".webp") for p in blobs):
            raise ValueError(f"missing committed original WebP: {year}")
        for name in ("questions.json", "webp-manifest.json", "inventory.json", "question-bank.sqlite3"):
            rel = f"sudu/data/processed/{year}/{name}"
            if rel not in blobs:
                raise ValueError(f"missing committed required input: {rel}")
    algorithm = git(root, "rev-parse", "--show-object-format").decode().strip()
    for rel, (mode, kind, oid) in sorted(blobs.items()):
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError(f"non-regular committed input: {rel}")
        verify_blob(root, rel, oid, algorithm)
    # The five input roots must contain exactly their committed files. In
    # production, require the WHOLE physical worktree (except Git metadata)
    # to be this projection, so a dynamic evidence path cannot accidentally
    # consume an unbound sibling from cone-mode checkout.
    allowed = blobs if isolated else tree_entries(root, actual, recursive=True, inputs_only=False)
    verify_inventory(root, allowed)
    if isolated:
        verify_declared_dependencies(root, blobs)
    if git(root, "rev-parse", "HEAD").decode().strip() != actual:
        raise ValueError("source HEAD changed during preflight")
    return signature.hexdigest()


def _unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _strict_publication_json(raw):
    # parse_constant rejects JSON extensions; parse_float also rejects finite
    # syntax that overflows to infinity (for example 1e999).
    def reject_constant(value):
        raise ValueError(f"non-finite JSON number: {value}")

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            reject_constant(value)
        # Keep the original decimal value, not a rounded binary float.
        return Decimal(value)

    data = json.loads(raw, object_pairs_hook=_unique_json_pairs,
                      parse_constant=reject_constant, parse_float=finite_float)
    if type(data) is not dict:
        raise ValueError("invalid publication JSON document")
    return data


def _publication_rows(data, year, preview):
    count = data["imagePreviewCount" if preview else "approvedCount"]
    rows = data["questions"]
    if (type(count) is not int or type(rows) is not list or count != len(rows)
            or type(data["year"]) is not int or data["year"] != year):
        raise ValueError(f"invalid publication count/year: {year} preview={preview}")
    indexed = {}
    for row in rows:
        qid = row["canonicalId"]
        if (not isinstance(qid, str) or not qid.startswith(f"{year}-")
                or type(row["year"]) is not int or row["year"] != year or qid in indexed):
            raise ValueError(f"invalid or duplicate publication QID: {qid}")
        if preview and (type(row.get("questionNumber")) is not int
                        or not 1 <= row["questionNumber"] <= 205):
            raise ValueError(f"invalid preview questionNumber: {qid}")
        indexed[qid] = row
    return indexed


def _canonical_publication_row(row):
    # Dict/list equality conflates True/1, False/0 and int/float. Recursively
    # tag every JSON type, retaining exact decimal values and array order.
    # Only object key ordering is ignored; no numeric precision is discarded.
    if type(row) is dict:
        return ("object", tuple((key, _canonical_publication_row(value))
                                for key, value in sorted(row.items())))
    if type(row) is list:
        return ("array", tuple(_canonical_publication_row(value) for value in row))
    if type(row) is Decimal:
        return ("decimal", row)
    return (type(row).__name__, row)


def _hex_pin(value, size):
    return (type(value) is str and len(value) == size
            and all(c in "0123456789abcdef" for c in value))


def _progress_pins(progress):
    provenance = progress["provenance"]
    commit, signature = provenance["commit"], provenance["sourceTreeSignature"]
    if not _hex_pin(commit, 40) or not _hex_pin(signature, 64):
        raise ValueError("invalid publication provenance pins")
    return commit, signature


def _validate_progress(progress, totals, pins, *, require_source_fields):
    if _progress_pins(progress) != pins:
        raise ValueError("publication progress provenance differs from pinned source")
    years = progress["years"]
    if type(years) is not dict or set(years) != {"114", "115"}:
        raise ValueError("invalid progress years")
    for year in (114, 115):
        data = years[str(year)]
        for kind, key in (("approved", "approvedCount"), ("preview", "imagePreviewCount")):
            if type(data[key]) is not int or data[key] != totals[f"{year}_{kind}"]:
                raise ValueError(f"publication progress count mismatch: {year} {key}")
        if "year" in data and (type(data["year"]) is not int or data["year"] != year):
            raise ValueError(f"invalid progress year: {year}")
        if (require_source_fields or "sourceSha" in data) and data.get("sourceSha") != pins[0]:
            raise ValueError(f"publication progress year source mismatch: {year}")


def _verify_publication_inventory(root, allowed):
    """All physical candidate entries must belong to the five docs or bound assets."""
    base = root / "sudu/data/approved"
    # Preserve the standard layout's empty directories (including empty years).
    dirs = {"preview", "webp", "webp/114", "webp/115"}
    for name in allowed:
        dirs.update(p.as_posix() for p in Path(name).parents if p != Path("."))
    for part in (base, *base.parents):
        if part == root:
            break
        if part.is_symlink():
            raise ValueError(f"symlink candidate publication path: {part}")
    if not stat.S_ISDIR(base.lstat().st_mode):
        raise ValueError("non-directory candidate publication root")
    seen = set()
    stack = [base]
    while stack:
        with os.scandir(stack.pop()) as entries:
            for entry in entries:
                path = Path(entry.path)
                rel = path.relative_to(base).as_posix()
                mode = entry.stat(follow_symlinks=False).st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError(f"symlink candidate publication path: {rel}")
                if stat.S_ISDIR(mode):
                    if rel not in dirs:
                        raise ValueError(f"unbound candidate publication directory: {rel}")
                    stack.append(path)
                elif not stat.S_ISREG(mode):
                    raise ValueError(f"non-regular candidate publication path: {rel}")
                elif rel not in allowed:
                    raise ValueError(f"unbound candidate publication file: {rel}")
                else:
                    seen.add(rel)
    if seen != allowed:
        raise ValueError(f"missing candidate publication files: {sorted(allowed - seen)}")


def _publication_assets(row, year, preview):
    shared = row["sharedImages"] if preview else row.get("sharedImages", [])
    if not isinstance(shared, list):
        raise ValueError("invalid sharedImages list")
    pairs = [(row["image"], row["imageSha256"])] + [
        (item["image"], item["sha256"]) for item in shared]
    assets = {}
    prefix = f"data/approved/webp/{year}/"
    for rel, digest in pairs:
        if (not isinstance(rel, str) or not rel.startswith(prefix)
                or not rel.endswith(".webp") or "\\" in rel
                or Path(rel).is_absolute() or ".." in Path(rel).parts
                or Path(rel).as_posix() != rel or rel in assets
                or not isinstance(digest, str) or len(digest) != 64
                or any(c not in "0123456789abcdef" for c in digest)):
            raise ValueError(f"invalid or duplicate publication asset: {rel}")
        assets[rel] = digest
    return assets


def _regular_candidate_bytes(root, rel):
    path = root / rel
    for part in (path, *path.parents):
        if part == root:
            break
        if part.is_symlink():
            raise ValueError(f"symlink candidate publication path: {rel}")
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"non-regular candidate publication path: {rel}")
    return path.read_bytes()


def _pinned_publication_bytes(root, baseline_sha, rel):
    rows = git(root, "ls-tree", "-z", baseline_sha, "--", rel).split(b"\0")
    rows = [row for row in rows if row]
    if len(rows) != 1:
        raise ValueError(f"missing or ambiguous baseline publication path: {rel}")
    info, name = rows[0].split(b"\t", 1)
    mode, kind, oid = info.decode("ascii").split()
    if mode not in ("100644", "100755") or kind != "blob" or name.decode() != rel:
        raise ValueError(f"non-regular baseline publication path: {rel}")
    return git(root, "cat-file", "blob", oid)


def verify_publication_preservation(source, baseline_sha, *, source_sha=None, source_signature=None):
    """PR231 guard: compare against committed baseline, never staged baseline bytes.

    This bounded repair admits incremental previews only. An intentional change
    to approved IDs/rows or existing preview rows/images needs explicit review;
    Publisher's independent admission gates remain authoritative and unchanged.
    """
    root = checkout_root(source)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("preservation requires checkout root")
    if git(root, "rev-parse", "HEAD").decode().strip() != baseline_sha:
        raise ValueError("preservation baseline HEAD mismatch")
    # Production callers provide both pins obtained before stage. The two-arg
    # form permits same-source comparison only: pins come from committed
    # baseline progress, never from untrusted staged progress or missing data.
    progress_rel = "sudu/data/approved/progress.json"
    baseline_progress = _strict_publication_json(_pinned_publication_bytes(root, baseline_sha, progress_rel))
    baseline_pins = _progress_pins(baseline_progress)
    explicit_pins = source_sha is not None or source_signature is not None
    if explicit_pins and (not _hex_pin(source_sha, 40) or not _hex_pin(source_signature, 64)):
        raise ValueError("both valid source pins are required")
    pins = (source_sha, source_signature) if explicit_pins else baseline_pins
    totals = {}
    baseline_totals = {}
    baseline_assets = {}
    candidate_assets = {}
    for year in (114, 115):
        for preview in (False, True):
            rel = f"sudu/data/approved/{'preview/' if preview else ''}{year}.json"
            old_doc = _strict_publication_json(_pinned_publication_bytes(root, baseline_sha, rel))
            new_doc = _strict_publication_json(_regular_candidate_bytes(root, rel))
            if "sourceSha" in old_doc and old_doc["sourceSha"] != baseline_pins[0]:
                raise ValueError(f"baseline publication source mismatch: {rel}")
            if (explicit_pins or "sourceSha" in old_doc or "sourceSha" in new_doc) and new_doc.get("sourceSha") != pins[0]:
                raise ValueError(f"candidate publication source mismatch: {rel}")
            old = _publication_rows(old_doc, year, preview)
            new = _publication_rows(new_doc, year, preview)
            if old.keys() - new.keys():
                raise ValueError(f"missing existing {'preview' if preview else 'approved'} QIDs: {sorted(old.keys()-new.keys())}")
            if not preview and old.keys() != new.keys():
                raise ValueError(f"approved QID set changed: {year}")
            for qid, row in old.items():
                if _canonical_publication_row(row) != _canonical_publication_row(new[qid]):
                    raise ValueError(f"existing publication row changed: {qid}")
                for path, digest in _publication_assets(row, year, preview).items():
                    if baseline_assets.setdefault(path, digest) != digest:
                        raise ValueError(f"conflicting baseline asset SHA: {path}")
            for row in new.values():
                for path, digest in _publication_assets(row, year, preview).items():
                    if candidate_assets.setdefault(path, digest) != digest:
                        raise ValueError(f"conflicting candidate asset SHA: {path}")
            key = f"{year}_{'preview' if preview else 'approved'}"
            totals[key] = len(new)
            baseline_totals[key] = len(old)
    for path, digest in candidate_assets.items():
        actual = _regular_candidate_bytes(root, "sudu/" + path)
        if not actual or hashlib.sha256(actual).hexdigest() != digest:
            raise ValueError(f"candidate publication asset bytes/SHA mismatch: {path}")
        if path in baseline_assets:
            original = _pinned_publication_bytes(root, baseline_sha, "sudu/" + path)
            if (hashlib.sha256(original).hexdigest() != baseline_assets[path]
                    or original != actual or baseline_assets[path] != digest):
                raise ValueError(f"baseline publication asset bytes changed: {path}")
    candidate_progress = _strict_publication_json(_regular_candidate_bytes(root, progress_rel))
    _validate_progress(baseline_progress, baseline_totals, baseline_pins, require_source_fields=False)
    _validate_progress(candidate_progress, totals, pins, require_source_fields=explicit_pins)
    allowed = {"114.json", "115.json", "preview/114.json", "preview/115.json", "progress.json"}
    allowed.update(path.removeprefix("data/approved/") for path in candidate_assets)
    _verify_publication_inventory(root, allowed)
    if git(root, "rev-parse", "HEAD").decode().strip() != baseline_sha:
        raise ValueError("preservation baseline HEAD changed")
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    try:
        signature = source_signature(args.source, args.sha, isolated=True)
        # The signature is the sole stdout line (used by shell command substitution).
        count = len(tree_entries(checkout_root(args.source), args.sha, recursive=True))
        print(f"SOURCE_CHECKOUT_VERIFIED: commit={args.sha} pinned_files={count}", file=sys.stderr)
        print(signature)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"SOURCE_CHECKOUT_INCOMPLETE_OR_CHANGED: {exc}\n")


if __name__ == "__main__":
    main()
