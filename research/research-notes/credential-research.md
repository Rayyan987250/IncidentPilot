# Credential and notification-provider research (IP-04)

Informed by: SRC-OWASP-001–004, SRC-PM-004, SRC-PM-005, SRC-STRIPE-001.

## HTTP semantics (REST CS + Stripe)

- **401:** unauthenticated — missing/invalid/expired key or token. Stripe documents 401 for invalid API key (SRC-STRIPE-001).
- **403:** authenticated but not allowed (scope, IP allowlist, disabled key with remaining identity).
- **429:** rate limit; not a credential bug (SRC-OWASP-003).

Do not treat all provider errors as “auth.” Runbooks must branch on status code **and** provider error body `code` when present.

## OWASP practices (summarized, CC BY-SA sources)

- Secrets in a **secrets manager**, not git or world-readable config (SRC-OWASP-001, SRC-OWASP-002).
- Least privilege, separate admin vs workload roles, prefer automated injection.
- Rotate on compromise immediately; otherwise on a risk-based schedule. Dual-run (old + new) until production **proves** it uses the new secret, then revoke old.
- Audit: access, rotation, auth failures, policy changes.
- **Never log plaintext keys** (SRC-OWASP-004). Log `credential_id`, `auth_result`, HTTP status.

## Public incidents (verified)

- **Cloudflare R2, 2025-03-21 (SRC-PM-004):** new storage credentials deployed **without `--env production`**; old keys deleted; production could not auth. Impact delayed because deletion propagated slowly. Detection: availability burn. Lesson: verify **which identity production is presenting** before destroying the old one. Wrong-environment deploy is a first-class failure mode.
- **GitHub Dec 2023 (SRC-PM-005):** three incidents during secret rotation — Key Vault rollback disabled a still-needed key; SMTP servers missed the new credential (notifications failed); frontend **cache** not updated so signed-out vs signed-in diverged. Lesson: rotation is a **distributed** change (every consumer + cache).
- Jenkins infra GitHub issue (expired Cloudflare tokens) is a ticket, not a full PM; still illustrates calendar expiry without rotation automation.

## Proposed ShopSphere (pending)

- Notification Service calls a fictional **MsgGrid** HTTP API with an API key from a secrets store; key has an expiry field in metadata (not the secret value).
- Staging vs production keys are distinct (`key_id` in logs only).
- IP-04 ground truth (later, not in RAG corpus) can be expiry or wrong-environment key — **not** both in the same eval item if we want a clean label.

No real credentials anywhere in git.
