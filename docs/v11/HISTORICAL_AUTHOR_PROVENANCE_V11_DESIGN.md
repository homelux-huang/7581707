# 7581707 | HISTORICAL_AUTHOR_PROVENANCE_EXCEPTION_V1_1 | DESIGN ONLY

Status: **PROPOSED / DRAFT PR / NOT ADMITTED / NO RELEASE**  
Authority: user's 2026-12-02 direction permits **isolated Draft PR, threat model and positive/negative design tests ONLY**. It does **not** authorize protected main, official QA, policy, trust, approved, Pages, production publisher changes, merging, real G6 inference, G8 execution, or release.

## 0. Baseline and non-overlap (refresh before review)

- Source repository: `homelux-huang/7581707`; MASTER: [Issue #36](https://github.com/homelux-huang/7581707/issues/36).
- At proposal creation: protected main `a9265566aeb32405bb672972ca608a5ecce58b1a`; official QA `d6df9b2141dc53f0b66216d6c5311934b61d4d8f`.
- Active V1 policy Git Blob `c77ee2ec8ca1381388fbbbe6bd36e679750678eb`, `reviewMode=DISTINCT_AI_CONTENT_RECEIPT_V1`, `requireHumanTeacher=false`, `trustedAiReviewReceipts={}`.
- This Draft changes **new `docs/v11/*` and `tests/test_v11_historical_provenance_design_only.py` ONLY**. No production integration code.
- In parallel, official QA #226 for E13/E14/E15/E20 was merged; ROLE B holds E13 G5 follow-up. No overlapping writes.
- Original protected V1 evaluator `scripts/sudu_independent_review_gate.py` and `scripts/sudu_verified_publish.py` are unmodified and MUST remain fail-closed.

## 1. Rationale and scope

Nine exact QIDs only:
`114-00-E-11`, `114-00-E-07`, `114-00-E-12`, `115-00-MB-21`, `115-00-MB-22`, `115-00-MB-23`, `115-00-MB-20`, `115-00-MB-24`, `115-00-MB-25`.

Existing source, original WebP, native G2/G3/G5, teaching content and SHA-bound E notes survive without rewriting. Original source-author and historical reviewer ChatGPT platform session/execution identities are presently **UNVERIFIED**, even where original GitHub PR, original RETURN, source commit, raw SHA256 and Git Blob are known. This proposal DOES NOT imply these identities can be reconstructed. See Issue #36 RETURN #6890394388 (B), #6889718031 (C/E), #7305262230 (MASTER).

The stated problem is *loss of historical identity evidence*, not a waiver of substantive teaching review. History cannot be retroactively authenticated with new GitHub actors, task IDs, AI-generated UUIDs, or a private conversation URL.

## 2. Mandatory evidence model

Evidence bands:
- P1: independently verifiable platform-issued original author/execution identity (prefer existing V1).
- P2: authenticated workspace/account historical export with original message/timestamps; **supporting only**, not provider-signed execution identity.
- P3: immutable Git material, original RETURN/PR and source/teaching/native digest integrity; supports provenance of *bytes*, not the actor's ChatGPT identity.
- P4: screenshots, freely typed `sessionId`, labels, self-written assertions; insufficient for trust.

When P1 is unavailable: `historicalAuthorIdentityStatus="UNVERIFIED"`; `originalAuthorSessionId=null`. Neither field may be filled in with a guess. Record P1/P2 discovery attempts and access limitations privately. Public PR stores no private conversation URLs, transcripts, credentials, or operator-only input.

Each per-QID source binding (not one global 9-question signature):
`questionId`, `year`, frozen `sourceCommit`, `questionRevision`, `originalWebpSha256`, exact `teachingEvidenceGitBlob`, `teachingEvidenceSha256`, canonical `teachingDigest`, `officialEvidenceSha256`, native `g2GitBlob`/`g3GitBlob`/`g5GitBlob`, original CLAIM/RETURN IDs and provenance evidence raw SHA.

Special version controls:
- MB20 must use full original v5 WebP, never partial crop.
- MB23 must use original full 3-column / 2-data-row table and table-aware QREV.
- E11 MASTER frozen source `#6889733217` remains immutable; E12 is separately HOLD, including its outstanding non-provenance gates.
- Source changes invalidate old bindings; do NOT update old SHA labels to manufacture matches.

## 3. Compensation, not rehabilitation of historical identity

Only **if separately approved after independent security review**, a new *exception mode* can require:
- `P`: historical evidence custodian, cannot approve an authored artifact;
- `E1`: fresh independent substantive AI reviewer; option A-D, official answer and correction notice, school-level and elementary explanations, calculations/reverse proof or no-calculation;
- `E2`: independently started blind-to-E1 substantive reviewer, original response sealed before E1 comparison;
- `S`: separate non-author security reviewer of source, tests, trust boundary and runner isolation;
- `MASTER`: separately verifies versions, approvals and protected refs;
- `OWNER`: explicit acceptance of the **remaining unverified historical identity**, per-QID applicability and irreversible history label.

Review principals must be demonstrably distinct from original content writers where knowable and from each other, with independently verifiable original input/output, trusted provider/runner execution provenance, UTC times and immutable sealed SHA. Two GitHub logins, two prompts, two user-generated UUIDs or two rows in the same JSON do **not** prove independent execution. Unverifiable new reviewer execution => HOLD.

A signed witness can prove it observed a specified transcript and bytes; **cannot** attest original ChatGPT identity unless the issuer actually has that authority. The witness proof MUST bind exact inputs, original responses, reviewer identities and a tamper-resistant custody record. Independent verification of witness authority/trust root and replay resistance is mandatory.

## 4. Proposed candidate record (untrusted input)

```json
{
  "schemaVersion": "HISTORICAL_AUTHOR_PROVENANCE_EXCEPTION_V1_1",
  "questionId": "114-00-E-11",
  "historicalAuthorIdentityStatus": "UNVERIFIED",
  "originalAuthorSessionId": null,
  "historicalMaterial": {
    "sourceCommit": "<verified 40hex>",
    "questionRevision": "<verified 64hex>",
    "webpSha256": "<verified 64hex>",
    "teachingEvidenceGitBlob": "<verified 40hex>",
    "teachingEvidenceSha256": "<verified 64hex>",
    "teachingDigest": "<verified 64hex>",
    "officialEvidenceSha256": "<verified 64hex>",
    "g2GitBlob": "<verified 40hex>",
    "g3GitBlob": "<verified 40hex>",
    "g5GitBlob": "<verified 40hex>",
    "historicalReturnRefs": ["<GitHub Issue36 IDs>"]
  },
  "e1EvidenceRef": "<private verified external attestation>",
  "e2EvidenceRef": "<private verified external attestation>",
  "securityReviewRef": "<independent evidence>",
  "ownerAcceptanceRef": "<later, explicit approval>",
  "receiptStatus": "PROPOSED_ONLY"
}
```

Any data in this candidate is **untrusted** until every datum is independently resolved against protected, immutable authoritative records. Strings saying `approved`, `verified`, `independent`, `PASS` and hashes merely copied from the candidate are not authority.

## 5. Future verification boundary; not implemented here

A later, separately authorized isolated implementation MAY introduce a new mode and a **separate** protected-main registry `trustedHistoricalExceptionsV11`, exact-QID + exact source/material/reviewer receipt Git Blobs, revocation and rollback. A candidate may never register itself. The active V1 `trustedAiReviewReceipts` remains unchanged, and all five historical published legacy records remain byte-exact exceptions ONLY.

The future verifier must authenticate all evidence from trusted external roots; reject unknown or unverifiable identity rather than invent an ID; reject conflicting E1/E2 findings; enforce OWNER and independent S approval, and reject if main protection, source, CI or external evidence cannot be verified. It must not treat a `DESIGN_EVIDENCE_COMPLETE` indicator as a release authority.

Existing G1-G5 source + content, original-answer-hidden G6 with real first response, separate G7, verified PRE_G8_ONLY, actual emitted G8 8 sizes × Light/Dark (16 PNGs) and same-SHA protected PR/CI/Pages/LIVE remain independently mandatory. No exception bypasses the release bridge, asset reprojection, original WebP/image-table semantics or LIVE check.

## 6. Proposed approval checkpoints

A. OWNER approves design discussion only (granted 2026-12-02).  
B. This **Draft PR** receives external, genuinely independent S review of threat model and test coverage. No APPROVED by the author.  
C. OWNER separately approves any *implementation* scope; independently reviewed code in a NEW explicit authorization/PR, with real negative/positive CI.  
D. OWNER separately approves *policy activation and each exception register*, under protected-main review; never inferred from this Draft.  
E. Only then, each QID progresses through real independent G6/G7/G8/normal release gates.

At every checkpoint, unauthorized or absent approval => HOLD. If original provider evidence becomes verifiable, prefer unmodified V1 instead of exception.

## 7. Required independent reviewer RETURN

Review exact Draft PR head/diff and disclose conflicts. Give `TECHNICAL_PASS/HOLD` individually for threat model, trust roots, source-version binding, P/E1/E2/S independence, privacy/custody, legacy-five nonregression, G6/G7/G8 boundaries, 24 negative and 5 positive scenarios. Identify any risk not covered. An independent GitHub review is a *code-review event*, not platform-authenticated E/G6 identity or student admission.

**Result of THIS proposal: DESIGN_ONLY; NO RECEIPT; NO TRUST; NO READY; NO NEW LIVE.**
