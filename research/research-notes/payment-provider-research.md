# Third-party payment latency research (IP-02)

Informed by: SRC-STRIPE-001, SRC-STRIPE-002, SRC-STRIPE-003, SRC-PM-003, SRC-PM-006, SRC-SRE-004.

## Architecture pattern (industry, not ShopSphere fact)

Checkout calls a **Payment Service**, which calls an **external processor** over HTTPS. Failure classes Stripe documents (SRC-STRIPE-001):

- **Content / 4xx:** invalid request, **401 invalid API key**, 429 rate limit. Often not cached as idempotent results until execution starts.
- **Network / timeout:** client may not know if the provider executed the charge. Restoring the TCP connection does not answer that.
- **5xx:** treat outcome as **indeterminate**; side effects may have occurred.

**Idempotency (SRC-STRIPE-002):** client supplies `Idempotency-Key` on POST. Same key + same params replays the first result (including cached 500s on API v1) within ~24 hours. Changing params with the same key is an error. After the window, the key is new work.

**Retries:** exponential backoff; Stripe SDKs can auto-retry network errors. GitHub May 2023 (SRC-PM-006) shows **retry-on-timeout** can multiply load on a struggling dependency. Cloudflare Sep 2025 (SRC-PM-003): dashboard bug + retries overwhelmed a shared authorization API; scaling the dependency helped only partially until the retry storm was stopped.

## Timeouts vs “the provider is slow”

| Signal | Interpretation |
|--------|----------------|
| Client wait ≈ configured timeout, then error | Local timeout; provider may still be working |
| Provider-reported latency high *and* client latency high | Processing or provider network |
| Client latency high, provider dashboards healthy | Path between us and them (DNS, egress, TLS) — needs both sides |
| Error rate up, latency of **successes** normal | Fast failures (auth, 4xx) — not “slowness” (SRC-SRE-004: split success vs error latency) |

## Circuit breakers

Industry pattern: stop calling a sick dependency so local pools do not fill with blocked threads. **Proposed: do not put circuit breakers in ShopSphere v1.** They were not in Phase 0, and they add a failure mode (open breaker vs actual provider outage) that confuses RAG and eval. Timeouts + bounded retries + idempotency keys are enough for IP-02.

## Public reports

- Cloudflare Sep 2025 (SRC-PM-003): dependency overload from a client retry/loop bug — analogue of “our payment client made the provider look worse.”
- Stripe 2019 RCA (SRC-PM-007): **not** a PSP latency story; it is a DB election / silent metrics story. Useful for IP-05, not IP-02.
- No official Stripe “P99 was 8s because circuit breaker” postmortem was found. Synthetic pages were discarded.

## Proposed ShopSphere (pending)

- Fictional processor **PayOrbis** (name only). Metrics: client-side `payment_provider_request_duration_seconds`, `payment_provider_requests_total{status,outcome}`.
- Log fields: `provider_request_id`, `idempotency_key` (not the secret), `timeout_ms`, HTTP status.
- Never log API keys (SRC-OWASP-004).
