# Source registry

Date accessed for all rows: **2026-12-16** unless noted.

How to use later: each ShopSphere document’s frontmatter should list `informed_by: [SRC-…]`.

| ID | Title | Org / author | URL | Category | Published / updated | Relevant scenario | Use |
|----|--------|--------------|-----|----------|---------------------|-------------------|-----|
| SRC-SRE-001 | Postmortem Culture (SRE Book) | Google | https://sre.google/sre-book/postmortem-culture/ | incident-response | SRE Book (CC) | all, IP-05 | Blameless PM structure, triggers |
| SRC-SRE-002 | Postmortem Culture (Workbook) | Google | https://sre.google/workbook/postmortem-culture/ | incident-response | Workbook | all | Practical PM process |
| SRC-SRE-003 | Managing Incidents | Google | https://sre.google/workbook/incident-response/ | incident-response | Workbook | all, IP-05 | IC / CL / OL, 3Cs, declare early |
| SRC-SRE-004 | Monitoring Distributed Systems | Google | https://sre.google/sre-book/monitoring-distributed-systems/ | monitoring | SRE Book | all | Four golden signals |
| SRC-SRE-005 | Implementing SLOs | Google | https://sre.google/workbook/implementing-slos/ | reliability | Workbook | all | SLI = good/total; error budget |
| SRC-SRE-006 | Alerting on SLOs | Google | https://sre.google/workbook/alerting-on-slos/ | monitoring | Workbook | all | Precision/recall of pages |
| SRC-SRE-007 | Monitoring (Workbook) | Google | https://sre.google/workbook/monitoring/ | monitoring | Workbook | IP-05 | Symptom vs cause dashboards |
| SRC-PG-001 | Connections and Authentication | PostgreSQL Global Development Group | https://www.postgresql.org/docs/current/runtime-config-connection.html | database | Docs “current” as of access | IP-01 | `max_connections`, reserved slots |
| SRC-PG-002 | Monitoring Database Activity | PGDG | https://www.postgresql.org/docs/current/monitoring.html | database | current | IP-01 | Monitoring chapter |
| SRC-PG-003 | The Statistics Collector / pg_stat_activity | PGDG | https://www.postgresql.org/docs/current/monitoring-stats.html | database | current | IP-01 | Backend `state`, wait events |
| SRC-SQLA-001 | Connection Pooling | SQLAlchemy | https://docs.sqlalchemy.org/en/20/core/pooling.html | database | 2.0 docs | IP-01 | QueuePool size, overflow, timeout |
| SRC-SQLA-002 | Connections / Engines FAQ | SQLAlchemy | https://docs.sqlalchemy.org/en/20/faq/connections.html | database | 2.0 docs | IP-01 | App-level pooling defaults |
| SRC-HIKARI-001 | HikariCP README | Brett Wooldridge | https://github.com/brettwooldridge/hikaricp | database | GitHub `dev` | IP-01 | `connectionTimeout`, leak detection |
| SRC-RMQ-001 | Queues | RabbitMQ | https://www.rabbitmq.com/docs/queues | queue | official docs | IP-03 | Ready vs unacked, memory |
| SRC-RMQ-002 | Consumer Acknowledgements | RabbitMQ | https://www.rabbitmq.com/docs/confirms | queue | official docs | IP-03 | Manual ack, prefetch, throughput |
| SRC-RMQ-003 | Consumer Prefetch | RabbitMQ | https://www.rabbitmq.com/docs/consumer-prefetch | queue | official docs | IP-03 | Per-consumer QoS |
| SRC-RMQ-004 | Dead Letter Exchanges | RabbitMQ | https://www.rabbitmq.com/docs/dlx | queue | official docs | IP-03 | Reject, TTL, length, delivery-limit |
| SRC-RMQ-005 | Queue Length Limit | RabbitMQ | https://www.rabbitmq.com/docs/maxlength | queue | official docs | IP-03 | Ready messages vs unacked |
| SRC-KAFKA-001 | Unhealthy Kafka consumers | Cloudflare | https://blog.cloudflare.com/intelligent-automatic-restarts-for-unhealthy-kafka-consumers/ | queue | 2023-01-24 | IP-03 | Lag, stuck consumers (Kafka, not RMQ) |
| SRC-KAFKA-002 | 1 trillion messages | Cloudflare | https://blog.cloudflare.com/en-us/using-apache-kafka-to-process-1-trillion-messages/ | queue | 2022-07-19 | IP-03 | Why Kafka is heavy for MVP |
| SRC-PROM-001 | Instrumentation | Prometheus | https://prometheus.io/docs/practices/instrumentation/ | monitoring | official | all | Online vs offline metrics |
| SRC-PROM-002 | Alerting practices | Prometheus | https://prometheus.io/docs/practices/alerting/ | monitoring | official | all | Alert on symptoms |
| SRC-PROM-003 | The Zen of Prometheus | Prometheus | https://prometheus.io/docs/practices/the_zen/ | monitoring | official | IP-05 | Cardinality, `up`, `for: 5m` |
| SRC-OWASP-001 | Secrets Management CS | OWASP | https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html | security | CS series, CC BY-SA 4.0 | IP-04 | Rotation, least privilege, audit |
| SRC-OWASP-002 | Key Management CS | OWASP | https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html | security | CC BY-SA 4.0 | IP-04 | No secrets in source |
| SRC-OWASP-003 | REST Security CS | OWASP | https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html | security | CC BY-SA 4.0 | IP-04 | API keys vs 401/429 |
| SRC-OWASP-004 | Logging CS | OWASP | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | security | CC BY-SA 4.0 | IP-04, IP-05 | Auth failures; never log secrets |
| SRC-STRIPE-001 | Advanced error handling | Stripe | https://docs.stripe.com/error-low-level | payments | official docs | IP-02 | Timeouts, idempotency, 5xx unknown |
| SRC-STRIPE-002 | Idempotent requests | Stripe | https://docs.stripe.com/api/idempotent_requests | payments | official docs | IP-02 | Idempotency-Key 24h window |
| SRC-STRIPE-003 | Error handling | Stripe | https://docs.stripe.com/error-handling | payments | official docs | IP-02 | Retry vs reconcile |
| SRC-PM-001 | Clerk database incident | Clerk | https://clerk.com/blog/2025-09-18-database-incident-postmortem | postmortem | 2025-09-18 | IP-01, IP-05 | Pool recycle sync; metric resolution |
| SRC-PM-002 | Database connection exhaustion | Buttondown | https://buttondown.com/blog/incident-0024 | postmortem | 2026-03-31 incident | IP-01, IP-05 | Healthy DB, exhausted slots; health-check lie |
| SRC-PM-003 | Cloudflare dashboard/API outage | Cloudflare | https://blog.cloudflare.com/deep-dive-into-cloudflares-sept-12-dashboard-and-api-outage/ | postmortem | 2025-09-13 | IP-02 | Retry storm, dependency overload |
| SRC-PM-004 | Cloudflare R2 credential rotation | Cloudflare | https://blog.cloudflare.com/cloudflare-incident-march-21-2025/ | postmortem | 2025-03-25 | IP-04 | Wrong env during rotation |
| SRC-PM-005 | GitHub Availability Dec 2023 | GitHub | https://github.blog/news-insights/company-news/github-availability-report-december-2023/ | postmortem | 2024-01-17 | IP-04 | Secret rotation + cache/SMTP mismatch |
| SRC-PM-006 | GitHub availability May 2023 | GitHub | https://github.blog/news-insights/company-news/addressing-githubs-recent-availability-issues/ | postmortem | 2023-05 | IP-01, IP-02 | Connection saturation; retry-on-timeout |
| SRC-PM-007 | Stripe RCA 2019-07-10 | Stripe | https://stripe.com/rcas/2019-07-10 | postmortem | 2019-07 | IP-05 | Stalled nodes, healthy checks, missing metrics |
| SRC-PRAC-001 | pgBouncer session vs transaction | nullalpha.dev | https://nullalpha.dev/pgbouncer-connection-pool-exhaustion-a-real-production-postmortem-2/ | practitioner | 2026-06-22 | IP-01 | Unofficial; pool mode lesson |
| SRC-PRAC-002 | Uneven load avalanche | VONNG | https://blog.vonng.com/en/pg/download-failure/ | practitioner | 2018-04-08 | IP-01 | Slow queries filling pool |

## Sources considered and rejected as evidence

| Item | Reason |
|------|--------|
| ProdRescue-style “Stripe API Timeout / circuit breaker RCA” | Reads as synthetic training content, not a named company’s public report. |
| Entire Google SRE books as files | License and size; use links + original notes. |
| AWS Health Dashboard individual events | Not used as a primary fetched report this pass. |

## License notes

- PostgreSQL docs: copyright PostgreSQL; quote sparingly, attribute.
- RabbitMQ / Prometheus docs: vendor docs; summarize.
- OWASP CS: CC BY-SA 4.0 — attribution required; ShareAlike if we adapt substantial text.
- Google SRE books: CC; typically non-commercial, no derivatives for the book text — **summarize, do not copy chapters**.
