# PRD — Secure AI / ML Development Platform

| Field | Value |
| --- | --- |
| Version | 0.1 (workshop draft) |
| Owner | Team 3 |
| Status | For review |
| Reference architecture | [`02-architecture.md`](02-architecture.md) |
| Decision log | [`03-decisions.md`](03-decisions.md) |

---

## 1. Summary

Build a platform where 50 data scientists can work productively on the company's most sensitive
data without that data — or the models trained on it — ever leaving a controlled UK boundary, and
where a model reaching production is the output of an auditable pipeline rather than a manual act.

The platform delivers four user-visible capabilities:

1. **A workspace** — browser-based notebooks and remote IDE sessions, on CPU by default, with no
   internet access and no credentials to manage.
2. **Governed dataset access** — versioned, immutable dataset snapshots, with column- and row-level
   policy enforced centrally and every read logged against a purpose.
3. **On-demand GPU training** — containerised jobs submitted to a quota'd queue, running on
   ephemeral GPU capacity that scales to zero.
4. **Approved deployment** — a gated promotion pipeline from model registry to production, with
   two-person approval, canary rollout and automatic rollback.

Everything else in the design exists to make one of those four things safe, reproducible or
affordable.

---

## 2. Problem statement

Data science work today is blocked or unsafe in four ways:

| Problem | Consequence |
| --- | --- |
| Sensitive data is only reachable by copying it to somewhere less controlled | Uncontrolled data sprawl; no answer to "who has a copy of the customer table?" |
| GPU capacity is either absent or permanently allocated to individuals | Either people wait, or the platform burns money on idle accelerators |
| Experiments live in notebooks on personal machines | Results cannot be reproduced; a model that works cannot be rebuilt six months later |
| Production deployment is a manual handover | No approval record, no rollback path, no lineage from a prediction back to its training data |

The platform must close all four without making the day-to-day loop — *read data, try an idea, train,
compare, ship* — meaningfully slower than working unrestricted. If it does, users will route around
it, and the security posture becomes fiction.

---

## 3. Goals and non-goals

### Goals

| ID | Goal | Measure |
| --- | --- | --- |
| `G1` | Sensitive data is usable in place, never copied out | Zero approved data-egress events outside the boundary; 100% of dataset reads attributable to a snapshot ID and a purpose |
| `G2` | Every production model is reproducible from recorded inputs | 100% of registry versions carry a complete lineage tuple; spot-check rebuild reproduces headline metric within tolerance |
| `G3` | GPU cost tracks actual training demand | GPU utilisation while allocated ≥ 60%; zero GPU nodes running with no active job for > 15 min |
| `G4` | Promotion to production is gated and auditable | 100% of production deployments trace to an approved registry version; zero manual production mutations |
| `G5` | No secret material exists in code, notebooks or images | Secret scanning finds zero true positives in main branches; zero long-lived cloud keys issued to humans or jobs |
| `G6` | Customer data and trained model weights remain in the UK | Continuous region-conformance check reports zero out-of-region resources holding classified artefacts |
| `G7` | The platform does not become the bottleneck | Time-to-first-useful-result for a new joiner ≤ 1 day; p95 GPU queue wait within SLO (§10) |

### Non-goals

| Not doing | Why |
| --- | --- |
| Replacing the enterprise data warehouse / lake | The platform consumes governed data; it does not own ingestion or modelling of source systems |
| A general-purpose internal PaaS | Scope is the ML lifecycle. Application hosting stays where it is |
| Training foundation models from scratch | No requirement stated; capacity model assumes fine-tuning and classical ML. Revisit if this changes (see `Q6`) |
| Serving third-party hosted LLM APIs | Incompatible with the residency constraint unless a UK-hosted option exists. Out of scope for v1 (see [`05-uk-residency.md`](05-uk-residency.md)) |
| Automated retraining without human approval | The approval gate is a hard requirement (`C6`). Auto-retrain may *produce* candidates; it may not promote them |
| Real-time streaming feature engineering | Only if a use case demands it. Batch features cover the stated need |

---

## 4. Personas

| Persona | Count | Primary job | What they must not be able to do |
| --- | --- | --- | --- |
| **Data scientist** | 50 | Explore data, train and compare models, hand off a candidate | Move data out of the boundary; run unbounded GPU spend; deploy to production |
| **ML engineer** | ~5 | Harden candidate models, own serving code and eval suites | Bypass promotion gates |
| **Data owner / steward** | per domain | Classify datasets, approve access requests, define masking policy | Grant standing access to raw PII without an approval record |
| **Platform / MLOps engineer** | ~3 | Own the platform, quotas, images, pipelines | Read customer data in the course of normal operations |
| **Model risk / governance approver** | ~2 | Second-person approval for production promotion | Approve their own model |
| **FinOps** | 1 (shared) | Own budgets, showback, commitment purchasing | — |
| **Security / audit** | shared | Verify controls, review evidence | Mutate production directly |

The separation of the last three from the first two is the point: the platform must be operable and
auditable by people who are **not** entitled to the data.

---

## 5. Constraints from the brief

These are the seven "must handle" items plus the design goal and curveball, restated as testable
constraints. Every functional requirement in §7 cites at least one.

| ID | Constraint | Interpretation |
| --- | --- | --- |
| `C1` | Sensitive corporate data | Data is classified; access is least-privilege, purpose-bound, masked by default and fully audited. Copies are tracked or impossible |
| `C2` | Restricted internet access | No direct egress from workspaces or training. Software and model dependencies arrive via an internal, scanned supply chain |
| `C3` | GPU only when needed | GPU is never a standing allocation. It is requested, queued against a quota, provisioned ephemerally and reclaimed automatically |
| `C4` | Versioned models | Model artefacts are immutable, content-addressed, signed, and carry metrics + lineage. Mutable tags (`latest`) are prohibited |
| `C5` | Reproducible experiments | A run is only valid if it records code SHA + image digest + dataset snapshot ID + resolved params + seeds. Runs missing this are rejected at admission |
| `C6` | Approved production promotion | Promotion is a pipeline with automated quality gates and a recorded two-person approval. No path exists that skips it |
| `C7` | No secrets in code/notebooks | No static credential is ever issued to a human or a job. Identity is federated and short-lived; commits and notebook outputs are scanned |
| `DG` | 50 data scientists; notebooks, dataset access, GPU training, approved deployment | Multi-tenant self-service with per-project isolation, sized for ~30 concurrent interactive sessions |
| `CB` | Customer data and trained models must never leave the UK | Region-pinned by org policy, not by convention. **Model weights are classified at the level of their training data.** DR must be achieved without leaving the UK |

---

## 6. Scope

### 6.1 In scope (v1)

Workspace provisioning · dataset catalog + access brokering · dataset snapshotting · container image
factory · internal package mirror · training job queue with GPU quotas · experiment tracking · model
registry · evaluation harness · gated promotion pipeline · batch + online inference · private
networking · workload identity + secrets · observability + audit · cost showback · region
conformance enforcement.

### 6.2 Phasing

| Phase | Delivers | Exit criterion |
| --- | --- | --- |
| **M0 — Landing zone** | Accounts/subscriptions, network hub, region policy, IdP integration, log archive | A resource created outside the UK region is *denied*, and the denial is visible in the audit log |
| **M1 — Analyse safely** | Notebooks with no egress, package mirror, image factory, catalog + snapshot reads, workload identity | A data scientist reads a masked curated dataset from a notebook using zero credentials and cannot reach the internet |
| **M2 — Train reproducibly** | Job queue, ephemeral GPU, quotas + auto-teardown, tracking, lineage admission control | A job missing its lineage tuple is rejected; a completed run can be re-executed to the same headline metric |
| **M3 — Ship safely** | Registry, eval harness, promotion gates, two-person approval, canary + auto-rollback, batch and online serving | A model reaches production only via the pipeline; a deliberately degraded canary is rolled back automatically |
| **M4 — Operate** | Cost showback + budget enforcement, drift monitoring, residency evidence dashboard, runbooks | Budget breach blocks new GPU submissions; residency dashboard is clean and exportable as audit evidence |

### 6.3 Out of scope

See §3 non-goals. Additionally out of scope for v1: on-prem GPU burst, federated learning across
entities, cross-entity data sharing, model marketplace/monetisation, and any inference path that
egresses raw features to a third party.

---

## 7. Functional requirements

Acceptance is written as something demonstrable. `Constraint` links back to §5.

### 7.1 Workspace — `FR-WS`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-WS-1` | Data scientists get a browser-accessible notebook/IDE session reached only over private connectivity behind SSO + MFA + device posture | `C1` `C2` `DG` | No public DNS name or public IP resolves to a workspace; access from an unmanaged device is refused |
| `FR-WS-2` | Workspaces default to CPU-only. GPU attachment to an interactive session is explicit, time-boxed and quota-checked | `C3` | Default profile has no accelerator; a GPU session auto-releases at the end of its box |
| `FR-WS-3` | Workspaces have no direct internet route | `C2` | `curl` to an arbitrary external host fails; `pip install` from the internal mirror succeeds |
| `FR-WS-4` | Idle sessions auto-stop after a configured period; user state (home volume, git checkout) survives restart | `C3` `G3` | Session stops after idle timeout; restart restores the working directory |
| `FR-WS-5` | Workspace images come from the internal image factory, are pinned by digest, and are rebuilt on a schedule with CVE scanning | `C2` | Launching an unapproved image is denied; image list shows scan status and digest |
| `FR-WS-6` | Each project gets an isolated workspace scope: its own storage prefix, identity, quota and network policy. No cross-project read | `C1` `DG` | A user in project A cannot list or read project B's workspace storage |
| `FR-WS-7` | Notebook outputs are stripped of data and secrets before commit | `C1` `C7` | A commit containing cell output with sample rows is rejected by the pre-commit and server-side hook |

### 7.2 Data access — `FR-DA`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-DA-1` | All datasets are registered in a catalog with an owner, a classification and a schema | `C1` | An unregistered data location is unreadable by any workspace identity |
| `FR-DA-2` | Access is evaluated by a central policy engine using attributes: project, purpose, data classification, user training status, approval state | `C1` | The same user is allowed a dataset under project A's purpose and denied it under project B's |
| `FR-DA-3` | Column- and row-level masking is applied by the policy engine, not by client code. PII columns are tokenised or withheld by default | `C1` | A default-entitled read returns tokenised values for PII columns; the raw values are not retrievable through any client path |
| `FR-DA-4` | Raw zone has no interactive human access. Only ingestion and promotion jobs can write or read it | `C1` | A data scientist identity is denied on the raw zone regardless of project |
| `FR-DA-5` | Training consumes **immutable versioned snapshots** identified by a snapshot ID, not live tables | `C5` | Two runs against the same snapshot ID read byte-identical inputs; snapshots cannot be modified after creation |
| `FR-DA-6` | Reads are authorised with short-lived, prefix-scoped, read-only credentials issued per job/session | `C1` `C7` | Issued token expires within the configured TTL and cannot write, and cannot read a sibling prefix |
| `FR-DA-7` | Every dataset access is logged with principal, purpose, columns, snapshot ID and timestamp, to an append-only store the platform team cannot alter | `C1` | Audit query returns the full read history for a dataset; log deletion attempt is denied |
| `FR-DA-8` | Data leaving the boundary requires an explicit export workflow: two-person approval, DLP scan, recorded justification, egress via a single inspected path | `C1` `CB` | Direct writes to any external destination fail; the export workflow produces an audit record |
| `FR-DA-9` | Sandbox environments carry synthetic or fully anonymised data only | `C1` | Real customer data cannot be provisioned to sandbox; policy denies the copy |

### 7.3 Compute and GPU — `FR-CP`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-CP-1` | Training runs as a containerised job submitted to a queue, with a declared resource request and a hard maximum runtime | `C3` `C5` | A job exceeding max runtime is terminated with a recorded reason |
| `FR-CP-2` | GPU nodes are created per job and destroyed on completion; the pool scales to zero | `C3` `G3` | Zero GPU nodes exist when the queue is empty |
| `FR-CP-3` | Per-project GPU quotas (concurrent GPUs and monthly GPU-hours) are enforced at admission | `C3` | Submissions beyond quota are held, not queued indefinitely, and the owner is notified |
| `FR-CP-4` | Priority classes exist: interactive > CI/eval > batch. Higher priority preempts lower on contention | `C3` `G7` | Under contention an interactive request starts within SLO while a batch job is preempted |
| `FR-CP-5` | Batch jobs default to spot/preemptible capacity and **must** checkpoint to object storage at a configured interval | `C3` | A forced preemption resumes from the last checkpoint with no loss beyond the interval |
| `FR-CP-6` | Every job is tagged with project, owner, experiment ID and cost centre; usage is attributed per project | `G3` | Showback report attributes ≥ 99% of GPU spend to a project |
| `FR-CP-7` | Budget thresholds trigger alerting at 80% and block new GPU submissions at 100%, with a documented override | `C3` `G3` | At 100% of budget, new submissions are refused with an actionable message |
| `FR-CP-8` | Multi-GPU and multi-node distributed training is supported for jobs that declare it | `DG` | An 8-GPU job schedules with co-located placement and completes |
| `FR-CP-9` | Admission control rejects any job whose image is not an approved digest or whose lineage tuple is incomplete | `C4` `C5` | A job referencing a mutable tag is rejected before scheduling |

### 7.4 Experiments and reproducibility — `FR-EX`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-EX-1` | Every run records the lineage tuple: git SHA, image digest, dataset snapshot ID(s), resolved params, framework/library lockfile, random seeds, hardware profile | `C5` | Tracking record shows all seven fields; missing any field marks the run non-promotable |
| `FR-EX-2` | Metrics, parameters, artefacts and logs are captured automatically by the platform SDK, not by hand | `C5` `G7` | A run instrumented only with the standard entrypoint appears complete in tracking |
| `FR-EX-3` | Runs are grouped into experiments and comparable side by side, filterable by any lineage field | `DG` | Two runs differing only by learning rate can be diffed in one view |
| `FR-EX-4` | Tracking data is retained for the model's regulatory lifetime and is exportable | `C5` | Export produces a self-contained record for a given model version |
| `FR-EX-5` | A recorded run can be re-executed from its lineage tuple by a different user with no code changes | `C5` `G2` | Re-run reproduces the headline metric within a documented tolerance |

### 7.5 Model registry — `FR-MR`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-MR-1` | Models are registered as immutable, content-addressed versions. Overwriting a version is impossible | `C4` | A second push to an existing version is rejected |
| `FR-MR-2` | Each version carries: lineage tuple, eval metrics incl. per-slice, dataset card, model card, scan results, approvals, signature | `C4` `C6` | Version view shows all fields; incomplete versions cannot enter the promotion pipeline |
| `FR-MR-3` | Artefacts are signed at build time and signature is verified at deploy time | `C4` `C6` | An artefact tampered with after registration fails deployment verification |
| `FR-MR-4` | Version lifecycle stages are explicit: `candidate` → `staging` → `production` → `archived`/`quarantined`. Transitions are recorded events | `C6` | Stage history is queryable; an unauthorised transition is denied |
| `FR-MR-5` | Externally sourced model weights are ingested into the registry through the same scan, licence-check and provenance-recording path as internally trained models | `C2` `C4` | An external checkpoint cannot be loaded by a job unless it has a registry entry |
| `FR-MR-6` | Model weights are classified at the classification of their training data and stored accordingly | `CB` | Registry storage for models trained on customer data enforces the same residency and key policy as the data |

### 7.6 Promotion and CI/CD — `FR-PR`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-PR-1` | Two pipelines exist: **code CI** (test, build, push image by digest) and **model CD** (train, evaluate, register, gate, deploy) | `C6` | Both pipelines are defined as code in git and run without console interaction |
| `FR-PR-2` | Promotion gates are enforced in order: lineage complete → eval thresholds incl. slice metrics → bias and robustness checks → PII scan of artefact → image CVE scan → model card complete → signature valid | `C6` | Failing any gate stops promotion and records which gate failed |
| `FR-PR-3` | Production promotion requires two distinct approvers, one of whom is not the model author | `C6` | Self-approval is refused |
| `FR-PR-4` | Deployment proceeds shadow → canary → progressive rollout, with automated rollback on SLO breach | `C6` | An injected latency/error regression triggers rollback without human action |
| `FR-PR-5` | Production environments deny manual mutation; changes arrive only via pipeline identity | `C6` | A human attempting a direct production change is denied by policy, and the attempt is logged |
| `FR-PR-6` | Retraining can be triggered by merge, schedule or drift alert, and always produces a *candidate* requiring the same gates | `C6` | A drift-triggered retrain cannot reach production without approval |
| `FR-PR-7` | Rollback to any previous production version is a single operation completing within SLO | `C6` | Rollback to `n-1` completes within the stated RTO |

### 7.7 Inference — `FR-IN`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-IN-1` | Batch scoring is the default pattern; online endpoints require a documented latency SLO and an owner | `G3` | A new online endpoint request without a latency SLO is refused at design review |
| `FR-IN-2` | Online endpoints are private, authenticated, rate-limited and mTLS-protected behind an internal gateway | `C1` `C2` | No endpoint is reachable from the internet; unauthenticated calls are refused |
| `FR-IN-3` | Inference requests/responses are sampled to a logging store with PII scrubbed, for drift detection and incident triage | `C1` | Logged samples contain no raw PII; drift monitor consumes the same feed |
| `FR-IN-4` | Endpoints report the serving model version in the response metadata | `C4` | Response includes registry version; a prediction can be traced to its training data |
| `FR-IN-5` | Serving is multi-AZ with ≥ 2 replicas and defined autoscaling bounds | `NFR-AVAIL` | Loss of one AZ does not fail the endpoint SLO |
| `FR-IN-6` | GPU inference requires justification; CPU/quantised serving is the default | `C3` `G3` | Endpoint provisioning defaults to CPU; GPU requires an approved exception |
| `FR-IN-7` | Feature computation at serving time uses the same transformation code as training | `C5` | A training/serving skew test passes in the eval suite |

### 7.8 Identity, secrets, supply chain — `FR-SE`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-SE-1` | No long-lived cloud credentials are issued to humans or workloads. All access uses federated workload identity with short-lived tokens | `C7` | No static access key exists in the account; token TTL is within policy |
| `FR-SE-2` | Application secrets live in a central secret manager, are fetched at runtime by identity, and are never materialised into images, notebooks or environment files committed to git | `C7` | A grep of the image and repo finds no secret material; runtime fetch works without a bootstrap secret |
| `FR-SE-3` | Secret scanning runs pre-commit and server-side; detection blocks the push | `C7` | A test secret is blocked at push time |
| `FR-SE-4` | All internal traffic is TLS; data at rest is encrypted with customer-managed keys whose policy denies use outside the permitted region | `C1` `CB` | Key policy denies a cross-region decrypt attempt |
| `FR-SE-5` | Packages and base images come only from the internal mirror/registry, which syncs upstream on a schedule with vulnerability and licence scanning | `C2` | Direct install from a public index fails; mirror install succeeds and records the resolved versions |
| `FR-SE-6` | Break-glass access to data or production requires time-boxed elevation with recorded justification and a second approver | `C1` `C6` | Elevation expires automatically; the session is recorded |

### 7.9 Observability and operations — `FR-OB` / `FR-OP`

| ID | Requirement | Constraint | Acceptance |
| --- | --- | --- | --- |
| `FR-OB-1` | Platform metrics, logs and traces land in an in-region observability stack with PII scrubbing at the collector | `CB` `C1` | No telemetry destination outside the boundary; sample scan finds no PII |
| `FR-OB-2` | Audit logs are written to an append-only, separately-governed archive with a retention lock | `C1` | Platform admin cannot delete or alter audit records |
| `FR-OB-3` | Model quality, data drift and prediction distribution are monitored per production model, with alerting to the model owner | `C6` | A synthetic drift injection raises an alert within the detection window |
| `FR-OB-4` | A residency conformance dashboard continuously reports any resource holding classified artefacts outside the permitted region | `CB` | Dashboard is clean; a deliberately misplaced test resource is flagged and auto-remediated or blocked |
| `FR-OP-1` | Project onboarding is self-service against a template: identity, quota, storage, workspace, repo, pipeline scaffold | `G7` | A new project is usable within one working day with no bespoke platform work |
| `FR-OP-2` | Cost showback per project is published at least weekly, split by interactive, training and serving | `G3` | Report reconciles to the provider bill within tolerance |
| `FR-OP-3` | Runbooks exist for: queue saturation, GPU capacity shortfall, endpoint SLO breach, drift alert, credential compromise, residency violation, data-access incident | `NFR-OPS` | Each runbook has been exercised in a game day |

---

## 8. Non-functional requirements

| ID | Category | Requirement |
| --- | --- | --- |
| `NFR-RES-1` | **Residency** | All storage, compute, keys, backups, telemetry and CI execution that touch customer data or model weights are pinned to the permitted UK region(s), enforced by organisation-level policy that individual teams cannot override |
| `NFR-RES-2` | Residency | Every managed service used must have a documented data-residency position covering customer data, metadata and support access. Services that cannot honour it are not adopted |
| `NFR-RES-3` | Residency | Model weights inherit the classification of their training data and are subject to the same residency controls |
| `NFR-SEC-1` | **Security** | Least privilege and default-deny throughout; no standing access to production or to raw data |
| `NFR-SEC-2` | Security | Defence in depth on egress: no route, plus policy denial, plus DLP inspection on the single approved path |
| `NFR-SEC-3` | Security | Full audit of data access, model promotion, elevation and configuration change, retained per policy and tamper-evident |
| `NFR-SEC-4` | Security | Supply chain: signed images, pinned digests, SBOM per image, CVE gate on promotion |
| `NFR-AVAIL-1` | **Availability** | Serving (tier 1): 99.95% monthly. Serving (tier 2): 99.9%. Platform control plane (tracking, registry, catalog): 99.9% during working hours |
| `NFR-AVAIL-2` | Availability | Training is *restartable*, not highly available. Interruption is expected and must be survivable via checkpointing |
| `NFR-PERF-1` | **Performance** | See SLOs, §10 |
| `NFR-SCALE-1` | **Scale** | Sized for 50 data scientists / ~30 concurrent interactive sessions / 12 concurrent GPU jobs, with headroom to 100 users without re-architecture |
| `NFR-COST-1` | **Cost** | GPU spend is attributable per project, capped by budget, and dominated by spot capacity for interruption-tolerant work |
| `NFR-COST-2` | Cost | No standing GPU capacity beyond an explicitly justified interactive warm pool |
| `NFR-OPS-1` | **Operability** | Everything as code: network, policy, images, pipelines, quotas. Console access to production is read-only |
| `NFR-OPS-2` | Operability | Platform team of ~3 can run the service; anything requiring more is a design smell |
| `NFR-COMP-1` | **Compliance** | Evidence for data access, model approval and residency is exportable on demand for audit without bespoke engineering |
| `NFR-PORT-1` | **Portability** | Coupling to provider-specific services is confined to named seams (§16). Training code, images, artefacts and data formats stay portable: OCI images, open table/columnar formats, an MLflow-compatible tracking API |

---

## 9. Sizing assumptions

**These are planning assumptions, not measurements.** They must be validated against real telemetry
and the provider's UK rate card before any capacity commitment. Recorded here so the architecture's
sizing decisions are inspectable.

| ID | Assumption | Value | Sensitivity if wrong |
| --- | --- | --- | --- |
| `A1` | Active data scientists | 50 | Linear on interactive cost |
| `A2` | Peak concurrent interactive sessions | ~30 (60% of users) | Drives warm pool size and workspace CPU quota |
| `A3` | Default interactive profile | 4 vCPU / 32 GiB, no GPU | Under-sizing pushes users to demand GPU for RAM, inflating cost |
| `A4` | Peak concurrent GPU jobs | 8–12 | Drives quota design and capacity reservation |
| `A5` | GPU job mix | ~70% single-GPU, ~25% 2–4 GPU, ~5% 8-GPU multi-node | Multi-node share drives interconnect/placement requirements and cost per hour disproportionately |
| `A6` | Interruption-tolerant share of GPU-hours | ≥ 70% (checkpointed batch) | The single biggest cost lever. If low, spot savings evaporate |
| `A7` | Curated data volume | 50–200 TB, growing ~10 TB/month | Drives storage tiering and snapshot retention policy |
| `A8` | Models promoted to production | 10–30 per year; 1–4 retrains/month per active model | Drives pipeline throughput, not capacity |
| `A9` | Online endpoints | 5–15, p95 < 200 ms, CPU-servable | If models need GPU serving, steady-state cost changes materially |
| `A10` | GPU capacity is constrained in the UK region relative to primary US/EU regions | Assumed true; must be confirmed with the provider | If true, capacity reservations and a fair-share queue become mandatory, not optional |

---

## 10. Service level objectives

| SLI | Objective | Why this number |
| --- | --- | --- |
| Notebook session start (warm pool hit) | p95 < 3 min | Above this, users keep sessions running all day, defeating auto-stop |
| Notebook session start (cold) | p95 < 8 min | Bounded by image pull and volume attach |
| Interactive GPU allocation wait | p95 < 5 min | Interactive debugging is unusable beyond this |
| Batch GPU queue wait (standard priority) | p95 < 30 min, p99 < 2 h | Acceptable for planned training; drives quota and reservation sizing |
| Dataset access request → decision | p95 < 1 business day | The most common cause of "the platform is slow" complaints |
| Training job success rate (excluding user code errors) | ≥ 99% | Infrastructure flakiness must not be a factor in experiment design |
| Spot preemption recovery | resume within 10 min, lose ≤ 1 checkpoint interval | Makes `A6` viable |
| Promotion pipeline: approval → production | p95 < 4 h | Prevents the gate becoming the excuse for shadow deployments |
| Rollback to previous version | < 5 min | Bounds incident impact |
| Online inference availability / latency | Per §8 `NFR-AVAIL-1`, latency per model contract | — |
| Residency conformance | 100%, checked continuously; violation blocked or remediated < 15 min | `CB` is non-negotiable |

---

## 11. Acceptance criteria (demonstrable)

The platform is accepted when all of the following can be shown end to end:

1. A new data scientist is onboarded and reads a masked curated dataset from a notebook **without ever holding a credential**.
2. From that notebook, `curl https://example.com` fails while `pip install <approved-package>` succeeds from the mirror.
3. A training job submitted with a mutable image tag is **rejected**; the same job with a pinned digest is admitted, runs on a GPU node that did not exist before submission, and the node is gone afterwards.
4. A spot GPU job is forcibly preempted and resumes from checkpoint.
5. Two runs against the same dataset snapshot ID produce identical inputs; a third party re-runs a recorded experiment from its lineage tuple and reproduces the headline metric within tolerance.
6. A model version with an incomplete model card cannot be promoted; the failing gate is named.
7. The model author's own approval is refused; a second approver's is accepted; the deployment record shows both.
8. A canary with injected latency regression is rolled back automatically, and the endpoint continues serving version `n-1`.
9. A prediction from production is traced back through endpoint → registry version → run → dataset snapshot → source tables.
10. An attempt to create storage or run a job outside the permitted UK region is **denied by policy**, and the attempt appears in the audit log.
11. An attempt to write data to an external destination fails; the approved export workflow produces a two-person-approved, DLP-scanned audit record.
12. A test secret committed to a branch is blocked at push.
13. The showback report attributes GPU spend to projects, and simulating a budget breach blocks new GPU submissions.
14. Deleting an audit record is denied.

---

## 12. Risks

| ID | Risk | Impact | Mitigation |
| --- | --- | --- | --- |
| `R1` | **Users route around the platform** because it is slower than a laptop | Total loss of the security posture | Treat developer experience as a requirement (`G7`, SLOs in §10). Fund the package mirror and warm pools properly. Measure adoption, not just controls |
| `R2` | **UK GPU capacity shortfall** (`A10`) | Training queues blow through SLO; teams demand exceptions | Capacity reservations for the interactive baseline; fair-share queue; support older GPU generations; publish queue transparency so demand self-manages |
| `R3` | **Single UK region for AWS/GCP means no in-country cross-region DR** | Regional outage = platform outage; RTO measured in days | Multi-AZ + immutable in-region backups + tested rebuild-from-code. Formal business acceptance of the RTO, or escalate to Azure UK South/UK West ([ADR-001](03-decisions.md#adr-001--cloud-provider-and-region)) |
| `R4` | **"Global" managed services leak metadata or support access outside the UK** | Silent residency breach | Per-service residency attestation before adoption (`NFR-RES-2`); prefer regional endpoints; contractually restrict vendor support access |
| `R5` | **Model weights memorise training data** | A model export is a data export | Classify weights as data (`FR-MR-6`); DLP on model file types; no public hub pushes; membership-inference testing on high-risk models |
| `R6` | **Promotion gates become a rubber stamp** | Governance theatre; no real assurance | Gates are automated and fail closed; approver cannot be the author; sample-audit approvals; measure gate failure rate — a rate of zero means the gates are too weak |
| `R7` | **Spot preemption breaks long jobs** because checkpointing is not adopted | Cost model collapses back to on-demand | Checkpointing built into the platform SDK and template jobs, not left to users; spot is the default so the incentive aligns |
| `R8` | **Cost surprise from idle interactive sessions** | Budget overrun | Idle auto-stop (`FR-WS-4`), CPU default (`FR-WS-2`), showback visibility (`FR-CP-6`) |
| `R9` | **Central platform team becomes a ticket queue** | `G7` fails; shadow IT returns | Self-service templates (`FR-OP-1`); platform owns paved roads, not per-project work |
| `R10` | **Over-restriction of egress blocks legitimate research** (new model architectures, new libraries) | Slow science; credibility loss | Fast-path request process for mirror additions with a stated SLA; external model ingestion path (`FR-MR-5`) |

---

## 13. Open questions

| ID | Question | Blocks | Default if unanswered |
| --- | --- | --- | --- |
| `Q1` | Which cloud provider, and is a second UK region a hard requirement? | Landing zone (M0), DR design | AWS `eu-west-2`, single region, documented RTO acceptance ([ADR-001](03-decisions.md#adr-001--cloud-provider-and-region)) |
| `Q2` | Does an enterprise Kubernetes platform already exist with a team funding it? | Compute model ([ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes)) | No → managed batch + managed endpoints |
| `Q3` | What is the regulatory regime beyond UK GDPR (FCA, PRA, sector-specific)? | Retention, model risk governance depth, evidence format | UK GDPR + internal model risk policy |
| `Q4` | Is there an existing governed data platform (warehouse/lakehouse) to consume rather than replace? | Data zone design; catalog choice | Consume existing lake; platform adds snapshotting + policy brokering |
| `Q5` | Which IdP, and is device posture signal available? | `FR-WS-1` | Existing corporate IdP; posture via managed-device certificate |
| `Q6` | Is generative AI / LLM fine-tuning in scope for v1? | GPU sizing (`A4`, `A5`), external model ingestion, residency of any hosted model API | No — classical ML and small-model fine-tuning only |
| `Q7` | What is the annual budget envelope for GPU and platform? | Reservation vs spot mix; quota defaults | Set quotas from `A4`–`A6`, revisit after one quarter of showback data |
| `Q8` | Who are the named model risk approvers, and what is their SLA? | `FR-PR-3`, promotion SLO | Two named approvers, 1 business day SLA |
| `Q9` | Retention period for datasets, snapshots, runs and model versions? | Storage cost (`A7`), audit evidence | 7 years for anything supporting a production model; 90 days for sandbox |
| `Q10` | Is on-prem or UK-sovereign GPU burst capacity permitted as overflow? | `R2` mitigation | No — in-cloud UK region only |
| `Q11` | Do named data owners exist per domain, with authority to approve access requests? | The whole access model in `FR-DA-2`; without them there is no decision-maker | Assume the stewardship function must be created as an M1 prerequisite |
| `Q12` | Where does customer data live *today* — laptops, personal storage, shadow databases? | Whether M1 is a platform build or also a data amnesty and migration programme | Assume uncontrolled copies exist; scope an amnesty alongside M1 |
| `Q13` | Are the models customer-facing or internal decision support? | Depth of promotion gates, bias/explainability requirements, evidence format | Internal decision support; risk-tiered gates for anything customer-facing |
| `Q14` | Retraining cadence per production model, and expected candidate volume per year? | Approval throughput — see `GAP-1` in [`06-questions.md`](06-questions.md#4-the-five-questions-we-cannot-answer-well-yet) | `A8` (1–4 retrains/month per active model), which strains two named approvers |
| `Q15` | Does "never leave the UK" include provider control-plane metadata? | Which managed services are adoptable at all (`NFR-RES-2`) | Strict reading for data and models; document and get sign-off on where metadata goes |
| `Q16` | Can the platform team genuinely be denied data access, given they must debug data pipelines? | Whether the persona separation in §4 holds | Yes, with a synthetic-data reproduction path plus recorded break-glass (`FR-SE-6`) |

---

## 14. Traceability matrix

Constraint → requirements → architecture component → decision record. No requirement should be
orphaned, and no component should exist without a requirement.

| Constraint | Requirements | Architecture component | Decision |
| --- | --- | --- | --- |
| `C1` Sensitive data | `FR-DA-1..9`, `FR-WS-1`, `FR-WS-6`, `FR-WS-7`, `FR-SE-4`, `FR-SE-6`, `FR-OB-1..2` | Governed data zone; catalog + policy engine; identity broker; audit archive; export workflow | [ADR-002](03-decisions.md#adr-002--isolation-boundaries), [ADR-005](03-decisions.md#adr-005--data-access-boundary) |
| `C2` Restricted internet | `FR-WS-3`, `FR-WS-5`, `FR-SE-5`, `FR-MR-5`, `FR-IN-2` | No-egress VPC; private endpoints; inspected egress proxy; internal package mirror; image factory | [ADR-003](03-decisions.md#adr-003--network-topology), [ADR-006](03-decisions.md#adr-006--restricted-egress-with-an-internal-supply-chain) |
| `C3` GPU only when needed | `FR-WS-2`, `FR-WS-4`, `FR-CP-1..9`, `FR-IN-6`, `NFR-COST-1..2` | Job queue; admission control; ephemeral GPU pools; quota service; spot + checkpointing; showback | [ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes), [ADR-008](03-decisions.md#adr-008--gpu-scheduling-and-cost-control) |
| `C4` Versioned models | `FR-MR-1..6`, `FR-IN-4`, `FR-CP-9` | Model registry; artefact signing; content-addressed storage | [ADR-010](03-decisions.md#adr-010--model-registry-as-the-promotion-boundary) |
| `C5` Reproducible experiments | `FR-DA-5`, `FR-EX-1..5`, `FR-CP-1`, `FR-CP-9`, `FR-IN-7` | Dataset snapshots; tracking service; lineage admission control; platform SDK | [ADR-007](03-decisions.md#adr-007--reproducibility-contract), [ADR-009](03-decisions.md#adr-009--experiment-tracking) |
| `C6` Approved promotion | `FR-PR-1..7`, `FR-MR-2..4`, `FR-OB-3`, `FR-SE-6` | Code CI + model CD pipelines; eval harness; gate engine; approval service; canary controller | [ADR-011](03-decisions.md#adr-011--gated-promotion-pipeline) |
| `C7` No secrets in code | `FR-SE-1..3`, `FR-DA-6`, `FR-WS-7` | Workload identity federation; secret manager; secret scanning; output stripping | [ADR-012](03-decisions.md#adr-012--identity-and-secrets) |
| `DG` 50 DS, self-service | `FR-WS-1..7`, `FR-EX-3`, `FR-CP-8`, `FR-OP-1..2`, `NFR-SCALE-1` | Workspace service; per-project templates; onboarding automation | [ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes) |
| `CB` UK residency | `FR-DA-8`, `FR-MR-6`, `FR-SE-4`, `FR-OB-1`, `FR-OB-4`, `NFR-RES-1..3` | Region-locked org policy; in-region CI runners; in-region telemetry; CMK with regional key policy; conformance dashboard | [ADR-001](03-decisions.md#adr-001--cloud-provider-and-region), [ADR-014](03-decisions.md#adr-014--uk-data-residency-enforcement) |
| Inference need | `FR-IN-1..7` | Batch scoring; stream scoring; private online endpoints; feature store | [ADR-013](03-decisions.md#adr-013--inference-pattern-selection) |
| Resilience | `FR-IN-5`, `FR-PR-7`, `NFR-AVAIL-1..2` | Multi-AZ serving; in-region immutable backups; rebuild-from-code; degradation ladder | [ADR-015](03-decisions.md#adr-015--resilience-without-leaving-the-uk) |
| Defence in depth on egress | `NFR-SEC-2`, `FR-DA-8`, `FR-WS-3` | Four-layer egress denial: no route, no IAM write, storage policy, DLP inspection | [ADR-003](03-decisions.md#adr-003--network-topology), [ADR-005](03-decisions.md#adr-005--data-access-boundary) |
| Audit integrity | `NFR-SEC-3`, `FR-DA-7`, `FR-OB-2` | Separately governed append-only archive with retention lock | [ADR-002](03-decisions.md#adr-002--isolation-boundaries) |
| Developer experience | `NFR-PERF-1`, SLOs §10, `FR-OP-1`, `G7` | Warm pools; queue transparency; package mirror fast path; self-service onboarding | [ADR-006](03-decisions.md#adr-006--restricted-egress-with-an-internal-supply-chain), [ADR-008](03-decisions.md#adr-008--gpu-scheduling-and-cost-control) |
| Audit evidence on demand | `NFR-COMP-1`, `FR-OB-4`, `FR-MR-2` | Residency conformance dashboard; data access log; approval and export registers | [ADR-014](03-decisions.md#adr-014--uk-data-residency-enforcement) |
| Portability | `NFR-PORT-1` | OCI images; MLflow-compatible tracking API; open table formats; detached artefact signatures | [ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes), [ADR-009](03-decisions.md#adr-009--experiment-tracking) |
