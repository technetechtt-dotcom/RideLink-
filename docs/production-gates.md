# Public launch gates

This is still a development MVP. Do not expose the development HTTP server directly to the internet or collect real identity documents.

## Required before launch
- Production application server, PostgreSQL migrations and tested rollback.
- TLS, secure cookies, restricted proxy trust, persistent rate limits and monitoring.
- Verified contact channels, account recovery, administrator MFA and identity document review.
- Independent security testing, concurrency tests, browser tests, backup restore drill.
- South African transport and insurance applicability review for each operator category, and POPIA legal review with the responsible party identified.
- Payment provider onboarding, signed webhook verification, reconciliation, refund and dispute controls before accepting money.
- Safety incident response staff, escalation procedures and evidence retention policy.

Guest access codes expire after 90 days; they are stored as SHA-256 digests. Existing codes are migrated on startup. Back up before deploying; database rollback to older code will not support migrated codes. Account deletion redacts selected structured fields but does not guarantee removal of personal information in free text or retained records.

A checklist or source change is not certification. Keep launch disabled until evidence for each gate is recorded.

The product now contains the controls for contact codes, recovery, encrypted documents, administrator MFA, journey state, shared tracking, retention, pooled PostgreSQL access, trip-scoped locks, health and metrics, concurrent booking tests, company and payment records, and the marketplace tools. It still does not contain an independent test report, a transport-authority decision, or a POPIA approval. Those three remain external on the administrator page and cannot be flipped to approved through the API.
