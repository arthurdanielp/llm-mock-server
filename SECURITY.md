# Security

Use this server on a trusted development machine. It ignores authorization headers, accepts caller-selected scenarios and has no rate limits. Bind published ports to loopback and keep configuration files under your control.

Use dummy keys and synthetic data. The application does not log prompts by default. Client debug logs, tracing tools and proxies can still capture requests. Never attach real keys, prompts or unredacted logs to issues.

For a vulnerability in the latest release, use the repository's [private reporting form](https://github.com/arthurdanielp/llm-mock-server/security/advisories/new). If unavailable, open an issue requesting a private contact channel without disclosing vulnerability details. Include a minimal reproduction with synthetic data in the private report.
