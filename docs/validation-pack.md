# Validation pack for the validation workbench

## Intended use and scope

Draft and review synthetic validation protocols with an auditable author-to-reviewer handoff. The executed scope is server role enforcement, approval attribution, UTC audit filtering and the related protocol export. Test data and identities are synthetic. Record the CI run and code revision when using the pack as evidence.

## Risk assessment and traceability

| URS | Requirement | Risk and priority | Expected control | Automated evidence |
|---|---|---|---|---|
| URS-001 | Only an authorized QA Reviewer can approve the reviewed revision. | High. An unauthorized or stale approval could release unsuitable protocol content. | Require a valid Reviewer session and the exact draft digest. Protect the record from double approval. | `test_csv_urs_001_only_qa_reviewer_and_exact_digest` and browser captures 01–04 |
| URS-002 | Keep a UTC, attributable approval history linked to the exact draft. | High. A missing or modified decision prevents reconstruction of the record. | Store approval and hash-linked event in a single transaction. Reject changes to persisted audit events. | `test_csv_urs_002_audit_chain_and_database_append_only` and browser captures 04–05 |
| URS-003 | Allow inclusive UTC filtering of the audit history. | Medium. Incorrect boundaries could exclude relevant evidence. | Require timezone-aware inputs and use inclusive start and end bounds. | `test_csv_urs_003_inclusive_utc_filter` and browser capture 06 |

Inspect the [server validation workflow](https://github.com/cbvarsha/assurance-lab/actions/workflows/validation.yml) and download the **server-validation-evidence** artifact from a completed run. It contains pytest JUnit results, Playwright observations and captures, and a sample protocol exported by the system after authenticated QA review. The in-app protocol's six generated test scripts are draft artifacts. The independently written pytest and Playwright checks are the executed verification evidence.

## Local execution observed

Six pytest cases passed, including one Playwright workflow covering all three requirements. The browser run created three requirement records, drafted six scripts, approved one revision, verified the audit chain, and downloaded a PDF. An out-of-range filter returned zero events. The API rejected both Author and Admin approval, rejected a stale digest and accepted only one of two simultaneous Reviewer submissions.

[Browser observations](browser-results.json) · [Sample approved protocol](sample-approved-protocol.pdf)
