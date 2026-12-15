# Security Policy

## Reporting a vulnerability

Please report security issues **privately**. Do not open a public issue for a vulnerability.

- Use GitHub's private vulnerability reporting:
  <https://github.com/rdxrahul12/OpenNodeShift/security/advisories/new>
  (repo → Security → Report a vulnerability), or
- contact the maintainer via the GitHub profile: <https://github.com/rdxrahul12>

Include: what the issue is, how to reproduce it, and the impact you expect.
We aim to acknowledge within 72 hours and to publish a fix with release notes.

## What we protect most

This project exists to keep personal data out of AI models. The highest-severity
class of bug for us is any path where raw personal/confidential data reaches a model
provider, a log, or another user without masking and audit. Please report such paths
first, even if you are unsure.

## Scope notes

- This programme covers this repository's code and configuration.
- Please do not test against third-party systems (model providers, NodeShift, or
  anyone else) — only software you own or run locally for this project.
- Good-faith research within this scope is welcome; denial of service, spam, and
  social engineering are not.
- We do not currently hold ISO 27001 or SOC 2 certification and do not claim to.
  We publish controls and audit evidence; certifications, if ever achieved, will be
  announced with the certificate as proof.
