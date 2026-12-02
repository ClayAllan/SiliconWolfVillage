# Security Policy

## Supported versions

Security fixes are currently evaluated against the latest code on the default branch (`main`). No separate release-version support window is currently published.

## Reporting a vulnerability

Please do not report suspected vulnerabilities in a public GitHub issue, discussion, pull request, or public comment. Public reports can expose players, deployments, or maintainers before a fix is available.

1. If GitHub's **Private vulnerability reporting** is enabled for this repository, use the repository's **Security → Advisories → Report a vulnerability** flow.
2. If that private reporting option is unavailable, contact the repository maintainer through a private contact method listed on the maintainer's GitHub profile, or request a private reporting channel without posting exploit details publicly.
3. Include a concise description, affected commit or deployment if known, impact, reproduction steps, prerequisites, and any suggested mitigation. Use synthetic data and redact credentials, API keys, private saves, room tokens, personal data, and identifying log content.

Please avoid destructive testing, accessing data that is not yours, disrupting the hosted application, or testing against real users. Stop once the issue is demonstrated sufficiently to establish impact.

## What to include

- Affected component and version/commit.
- Preconditions and minimal reproduction steps.
- Expected versus actual behavior.
- Security impact and realistic attack scenario.
- Screenshots or logs only after secrets and private game information have been removed.

## Response and disclosure

The maintainer will assess reports in good faith and may request additional details. Acknowledgement, remediation, and coordinated disclosure timing will be agreed with the reporter based on severity and practical constraints; this project does not currently publish a guaranteed response-time SLA. Please allow time for investigation and a fix before any public disclosure.

## Sensitive areas

In particular, reports involving any of the following are important:

- Exposure of hidden roles, private reasoning, wolf-team information, or private save contents.
- Unauthorized spectator access, room-token leakage, or cross-session data access.
- Save import/restore validation, path traversal, symlink handling, or archive extraction.
- API key, credential, environment variable, or sensitive log exposure.
- Remote code execution, denial of service, or model-response injection that changes authoritative game state.
