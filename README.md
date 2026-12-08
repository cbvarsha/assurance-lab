# Assurance Lab

[![Assurance Lab CI](https://github.com/cbvarsha/assurance-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/cbvarsha/assurance-lab/actions/workflows/ci.yml)

[![Server validation](https://github.com/cbvarsha/assurance-lab/actions/workflows/validation.yml/badge.svg)](https://github.com/cbvarsha/assurance-lab/actions/workflows/validation.yml)

## Server validation workbench

Validation drafts often lack a reliable link between what was reviewed and what was approved. This workbench connects requirements, risk and test scripts to a digest-bound QA decision and an auditable PDF export.

### Quick start

```bash
docker compose up --build
```

Open [the server workbench](http://127.0.0.1:8000/). The local Compose sandbox listens on loopback and uses these synthetic accounts unless overridden in `.env`.

| Username | Local sandbox password | Role |
|---|---|---|
| `author` | `demo-author-local` | Create requirements and generate drafts |
| `reviewer` | `demo-reviewer-local` | Inspect drafts, approve and review audit history |
| `admin` | `demo-admin-local` | Inspect drafts and review audit history |

Pick a reporting, LIMS or document-management sample, generate a draft, and open it as Reviewer. Enter a review note, approve it and download the protocol.

[2-minute workflow walkthrough](docs/server-workflow.mp4) · [Reviewer screenshot](docs/reviewer.webp) · [Architecture, control mapping and limitations](docs/architecture.md) · [Validation pack](docs/validation-pack.md) · [Project article](docs/article.md) · [Changelog](CHANGELOG.md)

### Model behavior

The optional Ollama adapter sends the URS to the server-configured endpoint and asks for a schema-constrained risk rationale and two test scenarios per requirement. The API rejects malformed, duplicate or unlinked responses and uses a labeled rule-based fallback. Model output has no approval or execution capability.

To run model-assisted drafting, configure `CSV_LLM_URL` (Ollama base URL) and `CSV_LLM_MODEL` (installed model). The default local Compose workflow runs without a provider. The API tests exercise both successful structured responses and rejected outputs using a synthetic provider response.

### Verification and hosting

```bash
python -m pip install -r requirements-test.txt
python -m playwright install chromium
CSV_EVIDENCE_DIR=csv-evidence python -m pytest -v --junitxml=csv-evidence/results.xml
```

For hosting, `render.yaml` describes a Docker web service with a paid persistent disk. Its three account passwords are generated at deployment and available to the service owner. Deploying requires a Render account and billing authorization. Keep shared sandbox credentials out of hosted environments. The existing [GitHub Pages portfolio](https://cbvarsha.github.io/assurance-lab/) serves the original browser-only demos.

---

An independent portfolio by Varsha Chandrashekar Balaji at the intersection of computer systems validation, test automation and agentic AI. All data is synthetic.

| Project | Problem | Reproducible result |
|---|---|---|
| CSV drafting assistant | Handwritten risk and test documents can lose their links to requirements. | Three seeded URS records produce six traceable draft scripts. Approval requires a review note and records the reviewed revision digest. |
| Automated test evidence | Screenshots lose meaning if execution context and hashes are missing. | Six Playwright checks generate timestamped screenshots, a browser log, SHA-256 digests and an executed six-page PDF. |
| Audit trail reviewer | Reviewers need to see exceptions and the exact records that triggered them. | Five sample events produce three findings with event IDs and control references. |
| Trusted signing | Reviewers need evidence that an artifact still matches the content originally signed. | ECDSA verifies the original release manifest. The test changes the content and confirms signature verification fails. |
| Agent evaluation harness | Agent upgrades can break answers or tool arguments. | The fixture reports two of three cases passing and identifies one regression, including its unsupported claim and wrong tool arguments. |
| Model validation kit | Owners need a reusable record for acceptance, monitoring and release changes. | The sample 88% observed result misses its 90% acceptance threshold. The seven-percentage-point drop raises a monitoring alert. |

## Run the demos

Use Node.js 24 and Python 3.12. The browser-only interface uses synthetic, deterministic fixtures and runs without an account or API key. Use a localhost URL or HTTPS for the signing demo.

```bash
node --test
python -m pip install -r requirements.txt
python -m playwright install chromium
python tools/evidence.py
python -m http.server 8080 --bind 127.0.0.1 --directory site
```

Open [the local workbench](http://127.0.0.1:8080/). The evidence runs are written to `site/evidence/`, including `manifest.json`, `browser-log.json` and `executed-report.pdf`. If you already have Chromium installed, set `CHROMIUM_EXECUTABLE` to its absolute executable path.

### Model-assisted CSV drafting

The public browser demo uses a rules adapter. The local agent calls an installed Ollama model on loopback for each URS row, validates the proposal, preserves stable requirement and test identifiers, and records any fallback. Start Ollama with your chosen model installed, then run:

```bash
node tools/draft-agent.mjs sample-urs.txt YOUR_INSTALLED_OLLAMA_MODEL > model-draft.json
```

In the CSV workbench, select the JSON under **Import model-assisted draft** and click **Load model draft**. Review the assumptions and enter a decision note. Unit tests use a deterministic fake model to exercise success and failure handling. A live model run depends on your local installation.

### Agent evaluation inputs

Paste an array of cases with `id`, `allowedClaims`, `expectedTool`, `baseline` and `actual` fields. The actual output contains `claims` and a tool invocation or `null`. The harness compares structured claims and exact tool arguments and flags failures against the prior passing baseline. Use independently curated facts to score free-form outputs converted into this schema.

[Watch the two-minute demo walkthrough](site/demo.mp4). Each project also has a timed chapter link in the project notes.

## Architecture

```mermaid
flowchart TD
    U["Synthetic inputs and reviewer"] --> B["Browser workbench"]
    B --> C["Validation and evaluation rules"]
    B --> S["Web Crypto signing"]
    C --> O["Traceability, findings and model records"]
    M["Optional local Ollama agent"] -->|"Draft JSON"| B
    P["Playwright runner"] --> B
    P --> E["Evidence manifest, browser log and PDF"]
```

| Evidence view | Screenshot after an executed check |
|---|---|
| CSV draft review | [Approval and audit verification](https://cbvarsha.github.io/assurance-lab/evidence/approval.png) |
| Audit review | [Evidence-backed findings](https://cbvarsha.github.io/assurance-lab/evidence/audit.png) |
| Signed artifact | [Changed artifact verification](https://cbvarsha.github.io/assurance-lab/evidence/signing.png) |

[Open the GitHub Pages demo](https://cbvarsha.github.io/assurance-lab/) after the Pages workflow succeeds. To enable it, choose **Settings → Pages → Build and deployment → Source → GitHub Actions** and run **Publish working demos**. [Project notes and LinkedIn drafts](site/notes.html) include control references and portfolio copy.

## Assurance scope

The sample evidence illustrates attributable execution context, UTC capture, evidence hashes, and availability of readable source evidence and reports. The browser audit chain can detect a changed event within a saved sequence. An independently controlled store or signed external checkpoint would be necessary to detect a fully rewritten or truncated history. The browser reviewer is a demo persona. The signing key is ephemeral, and the sample does not enroll a trusted identity or issue certificates.

GAMP 5 provides risk-based lifecycle context. [EU GMP Annex 11](https://health.ec.europa.eu/document/download/8d305550-dd22-4dad-8463-2ddb4a1345f1_en) informs audit review. The [Annex 22 consultation](https://health.ec.europa.eu/consultations/stakeholders-consultation-eudralex-volume-4-good-manufacturing-practice-guidelines-chapter-4-annex_en) and [EMA workshop report](https://www.ema.europa.eu/en/documents/report/report-multistakeholder-workshop-expert-contributions-artificial-intelligence-guidance-development-annex-22_en.pdf) are draft and discussion references. The example uses concepts such as intended use, human review and monitoring. [FDA CSA guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/computer-software-assurance-production-and-quality-management-system-software) concerns medical device production or quality management system software. The demos make no compliance or qualification claim.

### Related PKI repositories

- [Secure Key and Code-Signing Control Plane](https://github.com/cbvarsha/secure-key-control-plane)
- [PKI Certificate Lifecycle Automation Service](https://github.com/cbvarsha/PKI-Certificate-Lifecycle-Automation-Service)
