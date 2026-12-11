# V1.1 Historical Provenance | Threat Model / Independent Security Review

**DESIGN ONLY — UNTRUSTED CANDIDATE — NO POLICY ACTIVATION.**

## Assets and trust roots

Protected main V1 policy, original official QA source bytes, official answer/notice, preserved historical Git Blobs, current G2/G3/G5, original E notes, signed/original execution records for new E1 and E2, independent security review and owner approval, isolated G6/G7, original formal G8 report/16 PNGs, Pages exact output.

**Attacker capabilities:** author controls an unprotected branch, candidate JSON, copied digests and Issue comments; may substitute stage assets, replay evidence and fabricate apparent sessions. Assume attacker can control one reviewer or witness unless independent externally verifiable separation is established. An attacker may try to exfiltrate private conversations or use an answer-exposed model as a purportedly answer-naive G6 solver.

**Trusted authorities (future implementation only):** protected and independently verified main; GitHub-authenticated immutable events; independent externally verifiable provider or witnessed runner proof; distinct independent S and owner decisions. GitHub account identity alone is NOT ChatGPT execution identity. A signed witness only attests observed bytes, not a provider identity they cannot authenticate.

## Threats and mitigations

| ID | Attack | Required mitigation | Residual risk |
|---|---|---|---|
| T01 | Fake author/reviewer Session ID | Keep historical author UNVERIFIED; reject unverified new E identities | historical original identity remains unknown |
| T02 | Author creates their own E1/E2 | Different verified principals and independently sealed outputs before comparison | collusion requires governance |
| T03 | Same reviewer execution submitted twice | Distinct authority-bound invocation and first-output raw hashes | provider may withhold identity |
| T04 | Replayed E1/E2 from another lesson | Bind QID, QREV, WebP, original official and teaching digests | service custody |
| T05 | Copied SHA labels without original bytes | Recompute source Git Blob and raw SHA from trusted refs | source endpoint unavailable -> HOLD |
| T06 | Forged Issue RETURN | Read actual GitHub Issue #36 event and real commit/tree | GitHub auth outage -> HOLD |
| T07 | Wrong official answer/correction | Original TCTE PDF and correction artifact SHA, conflict -> HOLD | upstream revisions |
| T08 | MB20 cropped version or MB23 mangled table | Exact original v5 image / full table-aware QREV | visual QA still mandatory |
| T09 | New lesson edited after review | Complete teaching raw bytes/Git Blob and canonical digest comparison | none until re-review |
| T10 | Source branch self-registers approval | Separate protected-main trusted registry only after later owner authority | privileged compromise |
| T11 | Trust registry enlarged to entire year | Strict nine explicit IDs, exact revision, explicit per-QID exception | owner governance |
| T12 | Five legacy approvals silently changed | Byte-exact comparison of all five immutable entries | release pipeline bugs |
| T13 | E2 sees E1 answers before solving | Isolated blind second run, seal original bytes/timestamp before comparison | operator collusion |
| T14 | G6 model leaked answers | Answer-free input, isolated model/session, real first response; reject replay | hidden model prior knowledge |
| T15 | G7 substituted by E content findings | Require separate actual G7 proof | separate operator |
| T16 | Stage HTML/runtime re-sealed after modification | Re-derive from immutable git tree and exact public manifest | runner compromise |
| T17 | G8 screenshots fabricated | Authentic browser-run provenance and exact 8x2 screenshot archive | browser compromise |
| T18 | PR CI substituted for same-head CI | Verify immutable head/source/code/CI lineage | CI permission issue |
| T19 | Fake owner approval via self assertion | Separate authenticated owner decision; future protected-main approval | compromised account |
| T20 | Private chat URL / transcript posted publicly | Keep raw P1/P2 in private restricted custody; public only nonsecret hashes | access misconfiguration |
| T21 | Expired/revoked witness authority | Pin signing authority, validity interval, revocation and timestamp | audit-log continuity |
| T22 | Payload JSON duplicates/path symlink/unsafe join | Strict canonical parsing and path containment; no arbitrary evaluation | parser bugs |
| T23 | Witness unavailable/missing original I/O | Fail closed, do not bootstrap from SHA-only claim | availability |
| T24 | Design-only code invoked as an admission gate | Tests must demonstrate production V1 remains HOLD; no production import/call | future developer misuse |

## Approval firewall

Current permission: ONLY documents, synthetic tests and isolated Draft PR. No changes to policy, publisher, protected main/QA, trusted receipts, approved, original G1-G8, Pages, or LIVE. Draft's author is NOT the independent security reviewer. If formal reviewer cannot verify their identity independently, return **HOLD**, do not self-approve.

Required final S review: read exact PR SHA, diff and test files; perform independent 24-negative/5-positive review; independently assess trusted external attestation mechanics (including replay and revocation), private evidence custody, protected main verification, original five exact-byte preservation and fail-closed G6/G7/G8. Record distinct review with exact head and unresolved risks. **A passing synthetic unittest is not formal authority.**
