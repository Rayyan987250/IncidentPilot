# Monitoring and instrumentation research

Informed by: SRC-SRE-004, SRC-SRE-005, SRC-SRE-006, SRC-PROM-001, SRC-PROM-002, SRC-PROM-003, SRC-PM-001, SRC-PM-002.

## Golden signals (SRC-SRE-004)

Latency, traffic, errors, saturation. Split **successful vs failed** latency. Saturation includes pools, queues, disk, not only CPU.

SLI as good/total events; error budget = 1 − SLO (SRC-SRE-005). 100% SLO is the wrong target.

## Prometheus practices (SRC-PROM-001–003)

- Online serving: QPS, errors, latency, in-flight. Count on **completion** so they align.
- Offline / queues: in, in-progress, out, last-success time or heartbeat.
- Client **and** server metrics when calling dependencies (IP-02).
- Labels: low cardinality; **no** `user_id` or raw URLs as labels.
- Initialize series at 0 so absence is meaningful.
- Page on **symptoms** (user latency/errors); cause metrics for dashboards. `for:` duration (often ≥ 5m) unless you have a reason.
- Metamonitoring: `up` on scrapes. If we only **simulate** Prometheus text files in ShopSphere, still name metrics as if scraped.

## Proposed metric conventions (not implemented)

Prefix: `shopsphere_`. Examples:

- `http_request_duration_seconds` + `http_requests_total{service,route,code}`
- `db_pool_checked_out`, `db_pool_acquire_timeouts_total`
- `payment_provider_request_duration_seconds`
- `rabbitmq_queue_messages_ready`, `rabbitmq_queue_messages_unacked` (or exporter-equivalent names)
- `notification_provider_auth_failures_total{reason}`

## Monitoring gaps that create IP-05

- Coarse scrape interval hiding bursts (SRC-PM-001).
- Health checks that do not exercise the failing resource (SRC-PM-002).
- Clock skew / missing logs for a window.
- Metrics stop emitting while health stays green (SRC-PM-007 analogue).

Runbooks should say: if `up==0` or a series **disappears**, treat that as evidence of a **telemetry** failure, not as “the system is fine.”
