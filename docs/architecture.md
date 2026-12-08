# Server validation architecture

```mermaid
flowchart TB
    A["Author browser"] --> API["FastAPI API"]
    Q["QA Reviewer browser"] --> API
    R["Admin browser"] --> API
    API --> AUTH["Password verification, sessions and roles"]
    API --> D["Drafting and coverage"]
    D --> M["Optional Ollama endpoint"]
    API --> DB[("SQLite with WAL")]
    API --> PDF["Approved protocol PDF"]
    DB --> AUD["Append-only audit events"]
```

Author creates a URS and generates a new draft. Draft requirements, risks, scripts and generation metadata are bound by a SHA-256 digest. The Reviewer submits that digest with a note. SQLite serializes writers and records the approval and event in one transaction. Admin can inspect drafts and audit events. Passwords are configured at boot, salted and hashed with scrypt. Session tokens are random, held in memory in the browser, persisted as hashes, expire after one hour and can be revoked at logout.

The API records a prompt version, exact system prompt, immutable input requirements, response model and creation timestamp. This lets a reviewer reconstruct the generation inputs and inspect the preserved result. Model versions and outputs can vary across provider runs. Keep the provider and model weights pinned when conducting reproducibility studies.

SQLite audit triggers reject normal updates and deletes. The verification endpoint checks continuity from genesis against the stored digests. A privileged disk operator could rewrite or truncate the chain. Retain protected off-host checkpoints and routine backup verification for stronger assurance.

Approval records identify the logged-in demo reviewer, approval time, meaning, note and exact revision. Shared public credentials are unsuitable for unique signatory identity. Use individually issued accounts for meaningful attribution. This app demonstrates protocol sign-off and exports human-readable approval evidence. A PDF carries no certificate-backed signature.

## Control mapping

| Reference | Project design alignment | Remaining assurance work |
|---|---|---|
| [ISPE GAMP 5](https://ispe.org/topics/gamp) | Risk-based test planning and traceability from intended use to test evidence. | Document process impact and approval responsibilities for actual use. |
| [EU GMP Annex 11](https://health.ec.europa.eu/document/download/8d305550-dd22-4dad-8463-2ddb4a1345f1_en) | §4 validation lifecycle evidence, §9 audit trail review, §12 authorization and §14 signature context. | Evaluate the applicable scope, security administration, retention, records and identity controls. |
| [21 CFR Part 11](https://www.govinfo.gov/content/pkg/CFR-2025-title21-vol1/xhtml/CFR-2025-title21-vol1-part11.html) | §11.10 access and time-stamped audit concepts, §11.50 signer, time and meaning in the export. | Assess predicate rules, system controls, identity verification and electronic-signature procedures. |
| [Proposed EU GMP Annex 22](https://health.ec.europa.eu/consultations/stakeholders-consultation-eudralex-volume-4-good-manufacturing-practice-guidelines-chapter-4-annex_en) | Intended-use and human-oversight concepts inform the drafting boundary. | The EMA workshop report describes draft scope limits and ongoing discussions about LLM use in GMP. This prototype provides no basis for critical GMP use. |

[EMA workshop report on Annex 22](https://www.ema.europa.eu/en/documents/report/report-multistakeholder-workshop-expert-contributions-artificial-intelligence-guidance-development-annex-22_en.pdf)

## Limitations and roadmap

- Single SQLite service and demo account provisioning. Roadmap: individual users, SSO/MFA, rate limiting, protected checkpoints and tested backup/restore.
- Generated content is provisional. The generic rules fallback leaves case-specific boundaries for reviewer refinement. Roadmap: an editable revision and return-for-changes workflow, and a scored benchmark of generated test quality.
- The model adapter is configured by the operator. Run an approved model with synthetic URSs, record the provider environment and test outputs against an independent protocol.
