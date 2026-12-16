# Incident response and unknown-failure research

Informed by: SRC-SRE-001, SRC-SRE-002, SRC-SRE-003, SRC-SRE-005, SRC-SRE-007, SRC-PM-001, SRC-PM-002, SRC-PM-007.

**Status:** research only. Not ShopSphere policy until Stage 5.

## What Google SRE actually teaches (verified pages)

**Incident command (SRC-SRE-003).** Large incidents are chaotic; pre-agreed structure reduces that. Principles: clear command, defined roles, a live working record of debug/mitigation, declare incidents early. Goals (“3Cs”): coordinate, communicate, control. Roles: Incident Commander (does not have to be the deepest debugger), Communications Lead, Operations Lead. The person who declares often starts as IC and delegates.

**Postmortems (SRC-SRE-001).** A postmortem is a written record of impact, mitigation, root cause(s), and follow-ups. Triggers are defined *before* an incident (user-visible SLO miss, data loss, on-call intervention, long TTR, **monitoring failure**). Blameless: assume people acted reasonably with the information they had; fix systems and information, not individuals. A postmortem that exists only as ritual is a failure of the practice.

**Unknown and incomplete evidence (SRC-SRE-007, SRC-PM-001, SRC-PM-007).** Dashboards show *that* an SLO is violated, not always *why*. Clerk (SRC-PM-001) shows overlapping signals (fraud traffic, 10/15/30-minute jobs, 60s metric buckets hiding a seconds-long recycle) produced a **wrong first hypothesis**. Stripe 2019 (SRC-PM-007): nodes looked healthy and **stopped emitting lag metrics**—absence of a metric is not proof of health. Buttondown (SRC-PM-002): HTTP health checks succeeded because some workers already held connections.

**Implication for IP-05:** policies and runbooks must instruct: if timestamps disagree, if a golden-signal dashboard contradicts a dependency dashboard, or if logs are missing for the window, **state “insufficient evidence”** and list what would disambiguate. Do not pick a root cause to make the report look complete.

## Proposed (not approved) policy ideas for later ShopSphere docs

- Severity from **user impact**, not from which component is “interesting.”
- Evidence log: time, observer, system, fact vs hypothesis.
- Escalation when impact continues and evidence is conflicting after a bounded investigation time.
- Historical postmortems must **not** clone the five evaluation scenarios.

## What we did not find

A single canonical “conflicting telemetry” public postmortem that matches IP-05 beat-for-beat. We use SRC-PM-001, SRC-PM-002, and SRC-PM-007 as **partial** analogues (hidden periodicity, lying health checks, silent metrics).
