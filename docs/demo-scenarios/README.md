# Demo scenarios

Approved synthetic ShopSphere incidents live under `data/scenarios/`. Ground truth stays in `data/scenarios/ground_truth/` and is used only by the offline evaluator.

| ID | Family |
| --- | --- |
| IP-01-A … IP-01-E | Payment database / pool mechanisms |
| IP-02 | PayOrbis timeout and unknown payment outcome |
| IP-03 | Notification / RabbitMQ backlog |
| IP-04 | MsgGrid credential rejection |
| IP-05 | Conflicting or incomplete evidence; must remain inconclusive |

Start a run with `POST /v1/investigations` or the NiceGUI console. Do not invent telemetry.
