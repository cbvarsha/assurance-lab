# Changelog

## Server validation workbench

- Added authenticated FastAPI workflows for URS creation, versioned protocol drafts, reviewer approval, audit filtering and PDF export.
- Persisted protocol provenance and append-only, hash-linked audit events in SQLite.
- Added three synthetic URS sets, a structured Ollama adapter and a labeled rules fallback.
- Added independent server acceptance tests and CI evidence for the workbench, plus a local Docker Compose setup.
- Retained the original browser-only public portfolio demos.
