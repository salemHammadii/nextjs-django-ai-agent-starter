# Security policy

## Reporting a vulnerability

**Do not open a public issue** for a vulnerability. Write to the repository maintainer instead (see the owner's GitHub
profile) or use GitHub's **Security → Report a vulnerability** tab (private report).

Include: what you found, how to reproduce it, and the impact you imagine. We answer within a few days.

## What is in scope

The code of this repository: authentication, chat relay, documents, e-mail channel, front-end components.
See [`docs/security.md`](docs/security.md) for the threat model and what is left to harden in production.

## Important if you use it

This is an **educational starting point**. Before exposing it to real users, go through the "What is left for you in
production" checklist of `docs/security.md`. **Never** put an API key or a password in the repository: `.env` is
ignored by git, copy `.env.example`.
