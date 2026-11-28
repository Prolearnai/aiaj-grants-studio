# AIAJ Grants Studio

Public code only. Do not commit financial records, credentials, browser profiles, grant packets or receipts.

## Free local worker
Use existing Windows Docker Desktop: `docker build -t aiaj-grants-worker .` then `docker run --rm --ipc=host aiaj-grants-worker`. This runs a synthetic Chromium smoke test, no applications. `docker run --rm aiaj-grants-worker python -m unittest -v` checks controls. No always-on paid service is required. For local interactive portal review install matching Playwright Python and Chromium, then `python worker.py portal-review https://official-funder.example /absolute/private/profile`; replace example URL only with the verified funder. The operator completes authentication and review. No automatic submit implementation exists for arbitrary forms.

## Channels
Email: requires exact approved RFC822 packet, authorization/eligibility evidence, official email-application permission, verified dedup check, deadline, and secure SMTP environment variables. Explicit opt-in is required; SMTP acceptance is pending receipt, not submission confirmation. Use a private local manifest and attempt directory. Do not use on an unclaimed central job or retry after any ambiguous send result.

Federal: read-only training WSDL probe with locally provisioned client certificate; production submission still requires official v2 MTOM reference implementation, package validation, registered certificate, Expanded AOR, and training acceptance. https://www.grants.gov/system-to-system/applicant-system-to-system/versions-wsdls

Portal: interactive user-authorized review only. Each funder needs a reviewed adapter and actual form receipt before live automation. No MFA bypass.

## Reconciliation
Separate from application processing. Canonical spreadsheet stays authoritative; compare eight written values with an independent exact read. Never count a transport acknowledgement, outreach, historical receipt or a synthetic test as a grant submission. Do not use a local lock as a distributed lock. A private central database must be consulted before live operations.
