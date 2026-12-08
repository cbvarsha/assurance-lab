# I validated my own validation tool

A validation tool should be able to show how it was tested. I built a server-backed CSV workbench that takes a set of user requirements through risk assessment, test drafting, traceability and QA approval. The reviewer signs off on the exact draft revision, and the API stores the decision and audit event together.

For the synthetic reporting workflow, three requirements produced six test scripts. I independently verified three controls with pytest and Playwright. Authors and Admins could not approve, simultaneous Reviewer submissions produced only one decision, and the date filter excluded events outside the selected period. The browser run exported the approved protocol and verified the audit chain.

The optional model can propose test steps. Structured output and requirement coverage are checked before a response becomes a reviewable draft. The reviewer owns the approval.

This project brings together the work I care most about in CSV, test automation and AI assurance. The repository includes the tool's requirements, risk rationale, test execution evidence and traceability.

[Source and validation evidence](https://github.com/cbvarsha/assurance-lab)
