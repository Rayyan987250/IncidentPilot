# Public incident reports (pointers only)

Do not copy full articles. Summaries live in research notes.

Verified as real public reports (fetched 2026-12-16):

- Clerk Postgres pooling, Sep 2025: https://clerk.com/blog/2025-09-18-database-incident-postmortem
- Buttondown connection exhaustion: https://buttondown.com/blog/incident-0024
- Cloudflare Tenant API / dashboard, Sep 2025: https://blog.cloudflare.com/deep-dive-into-cloudflares-sept-12-dashboard-and-api-outage/
- Cloudflare R2 credential rotation, Mar 2025: https://blog.cloudflare.com/cloudflare-incident-march-21-2025/
- GitHub Availability Report Dec 2023 (secret rotation): https://github.blog/news-insights/company-news/github-availability-report-december-2023/
- GitHub May 2023 availability (connection saturation / retries): https://github.blog/news-insights/company-news/addressing-githubs-recent-availability-issues/
- Stripe 2019-07-10 RCA (database election; not payment-latency): https://stripe.com/rcas/2019-07-10 (secondary summary: https://byu-se.github.io/idb/incidents/11.html)
- Stripe idempotency / timeouts (product docs, not a postmortem): https://docs.stripe.com/error-low-level
- Cloudflare Kafka consumer health: https://blog.cloudflare.com/intelligent-automatic-restarts-for-unhealthy-kafka-consumers/

**Not used as evidence:** AI-generated “incident reports” (e.g. some ProdRescue-style pages that invent Stripe circuit-breaker RCAs). Practitioner blogs (nullalpha.dev, vonng.com) are labeled as unofficial.

See `SRC-PM-*`.
