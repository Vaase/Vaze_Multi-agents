# Multi-Agent Banking Onboarding Case Reviewer

## Setup
Python 3.10+, pip install streamlit pydantic (Pydantic v2 required).
Run python app.py --init to generate submission support files.
Run python app.py --test, then python -m streamlit run app.py.
Optional: set ONBOARDING_DB in the shell to change the SQLite path.

## Architecture and responsibilities
Streamlit presentation calls a Python supervisor and SQLite persistence layer.
Document agent checks required evidence; identity agent consumes document findings;
risk agent consumes upstream findings and synthetic AML indicators; recommendation
agent aggregates typed findings. Pydantic validates case and agent outputs.
The supervisor executes bounded stages with three attempts per agent, validates
recommendations, and terminates in a simulated clearance or human review state.
Human decisions are separate from recommendations and recorded with justification.

## Completed functionality
Create/edit/upload/select synthetic JSON, KYC and AML checks, risk scoring,
Approve/Reject/Refer recommendations, two autonomy modes, retries, audit history,
JSON export and automated tests. Confirmed fictional fraud can recommend rejection;
no rejection is automatically executed. No real banking actions exist.

## Assumptions and limitations
Individual onboarding only; employment/company is a text field. All rules and
risk weights are illustrative, not bank policy. Mock AI is deterministic, not an
LLM. Document metadata is supplied, not OCR-verified. No actual screening.
Python-only implementation intentionally deviates from mandatory React, Node.js
and TypeScript. UI and service layers are logically separated in one source file.
Audit is local SQLite, not immutable; workflow is synchronous, not crash-resumable.

## Security and productionisation
Use only fictional data; confirmation is not a reliable PII detector. Add SSO,
RBAC, encryption, retention controls, input limits, secure document storage,
trusted KYC/AML integrations, versioned policies, durable queues, idempotency,
transactional checkpoints, monitoring and tamper-evident audit before production.
Validate against bank policy and applicable regulation with compliance owners.

## Progressive autonomy
Start with mandatory human approval; measure false clearances and reviewer
agreement in shadow mode. Permit narrowly scoped low-risk clearance only after
formal approval and monitoring. Escalate missing evidence, failures, sanctions,
PEP and other exceptions. Use kill switches, rollback and periodic sampling.
Keep actual account-opening actions behind independent authorization controls.

## AI disclosure and repository
ChatGPT generated the initial implementation and documentation. Candidate must
record their actual personal decisions, changes and validation; do not claim
unperformed work. Create repository at the start of the assessment, share screen,
commit actual milestones, and push to the repository shared with the interviewer.
