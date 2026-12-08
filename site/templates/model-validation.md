# AI model validation record

Use one record per model version and intended use. Keep the approved protocol, raw results, review decision and change records together under document control.

## Intended use and limitations

| Field | Entry |
|---|---|
| Model ID, version and owner | |
| Intended user and workflow step | |
| Inputs, outputs and supported population | |
| Excluded uses and escalation conditions | |
| Human confirmation, overrides and fallback | |
| Impact if an incorrect or missing output reaches the downstream process | |

## Performance acceptance

| Criterion | Threshold | Test-set version and sample size | Observed result and uncertainty | Evidence reference | Disposition |
|---|---|---|---|---|---|
| Primary intended-use metric | | | | | |
| Minimum result for each critical subgroup | | | | | |
| Critical error or missed detection rate | | | | | |
| Rejection or escalation for out-of-scope inputs | | | | | |

Record the evaluation protocol and approved criteria before testing. Identify independent data, label provenance, known coverage gaps, exceptions, and the approving reviewer.

## Monitoring

| Signal | Baseline | Threshold | Frequency | Owner | Alert routing and response |
|---|---|---|---|---|---|
| Labeled outcome performance | | | | | |
| Input distribution or missingness | | | | | |
| Overrides and escalations | | | | | |

Record who can suspend use, the fallback process, and the criteria for return to service.

## Change control log

| Change ID | Previous and proposed version | Reason | Impact assessment | Retest evidence | Approval and date | Deployment and rollback |
|---|---|---|---|---|---|---|
| | | | | | | |

## Release decision

- Decision and conditions:
- Deviations and residual risks:
- Reviewer name, role and date:
- Approved record and evidence references:
