# Security policy

spinup controls your local Docker engine, so we take security reports seriously.

## Reporting

Please **do not open a public issue**. Use GitHub's
"Report a vulnerability" (Security → Advisories) on this repository instead.
Include steps to reproduce and the impact you see.

## Threat model

- spinup is a single-user tool that listens on `127.0.0.1` by default.
- It rejects requests whose `Host` or `Origin` is not local (DNS rebinding / CSRF), and requires
  JSON bodies for state-changing requests.
- Templates are validated against an allow/deny list before use (no privileged containers,
  host namespaces, Docker socket or host-path mounts).
- Running with `--host 0.0.0.0` exposes Docker control to your network; there is no
  authentication in v0.1. Only do this on networks you trust.
