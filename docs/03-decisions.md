# Decision log

The brief says *"every component needs a reason."* This is the reasons.

Each record states the options that were genuinely considered, what was chosen, what was given up,
and how expensive it would be to change course. Requirement IDs refer to
[`01-prd.md`](01-prd.md).

| ADR | Decision | Reversibility |
| --- | --- | --- |
| [001](#adr-001--cloud-provider-and-region) | AWS `eu-west-2` reference; Azure UK South + UK West if in-country DR is mandatory | Hard |
| [002](#adr-002--isolation-boundaries) | Isolate at account/subscription level, per environment and per data zone | Hard |
| [003](#adr-003--network-topology) | Hub-and-spoke, private endpoints only, no egress route from workload subnets | Medium |
| [004](#adr-004--notebooks-vs-containers-vs-kubernetes) | Notebooks as thin clients; managed batch for training; Kubernetes only if already owned | Medium |
| [005](#adr-005--data-access-boundary) | Central catalog + policy engine; three data zones; immutable snapshots | Hard |
| [006](#adr-006--restricted-egress-with-an-internal-supply-chain) | Internal package mirror + image factory + quarantined external model ingestion | Easy |
| [007](#adr-007--reproducibility-contract) | Seven-field lineage tuple enforced at admission; metric-level reproducibility | Easy |
| [008](#adr-008--gpu-scheduling-and-cost-control) | Ephemeral scale-to-zero GPU, queue with quotas and priority, spot default for batch | Medium |
| [009](#adr-009--experiment-tracking) | MLflow-compatible tracking, self-hosted in region, separate from registry | Easy |
| [010](#adr-010--model-registry-as-the-promotion-boundary) | Registry is the single promotion boundary; immutable signed versions | Hard |
| [011](#adr-011--gated-promotion-pipeline) | Automated gates + two-person approval + canary with auto-rollback | Easy |
| [012](#adr-012--identity-and-secrets) | Workload identity federation only; no long-lived credentials | Medium |
| [013](#adr-013--inference-pattern-selection) | Batch by default; online endpoints require a stated latency SLO | Easy |
| [014](#adr-014--uk-data-residency-enforcement) | Region lock by org policy; model weights classified as their training data | Hard |
| [015](#adr-015--resilience-without-leaving-the-uk) | Multi-AZ + immutable in-region backup + rebuild-from-code; accept regional RTO | Medium |

---

## ADR-001 — Cloud provider and region

**Status:** Proposed. Depends on open question `Q1`.
**Serves:** `CB`, `NFR-RES-1`, `R3`.

### Context

The workshop brief allows any of AWS, Azure or GCP. The residency curveball makes this a real
architectural decision rather than a preference, because UK region topology differs materially
between providers:

| Provider | UK regions | Consequence |
| --- | --- | --- |
| AWS | `eu-west-2` (London) only | No in-country cross-region DR |
| Azure | `uksouth` (London) **and** `ukwest` (Cardiff) — a paired region | In-country cross-region DR is possible |
| GCP | `europe-west2` (London) only | No in-country cross-region DR |

Everything else — GPU instance families, ML platform services, private networking, policy
guardrails, secret management — is close enough between the three that it does not decide the
question. UK region topology does.

### Options

1. **AWS `eu-west-2`** — most mature managed ML service surface, strongest preventive org-level guardrails (SCPs deny actions rather than merely reporting), widest GPU instance selection. Single UK region.
2. **Azure `uksouth` + `ukwest`** — the only provider offering two UK regions, so DR without leaving the UK. Strong UK public-sector and regulated-industry footprint. `ukwest` is a thinner region: fewer services and materially less GPU capacity than `uksouth`, so it is a DR target, not a second active region.
3. **GCP `europe-west2`** — strong data platform and Kubernetes lineage. Single UK region; the narrowest UK GPU selection of the three.

### Decision

**Reference implementation on AWS `eu-west-2`.** The design is written against capabilities
([`04-cloud-mapping.md`](04-cloud-mapping.md)) so the provider is a substitution, not a redesign.

**Escalation path, pre-agreed:** if the business rejects a days-long RTO for a regional outage
(`R3`), switch to **Azure `uksouth` primary with `ukwest` as DR target**. That is the only option
among the three that delivers cross-region recovery without breaching `CB`.

This must be an explicit business decision, not a platform assumption. The platform's job is to make
the trade-off legible: *single-region simplicity and service maturity, or two-region recovery at the
cost of a thinner secondary region and a different service surface.*

### Consequences

- Single UK region means regional-outage recovery is *rebuild*, not *failover* — see [ADR-015](#adr-015--resilience-without-leaving-the-uk).
- GPU capacity in any UK region is thinner than the providers' primary US/EU regions (assumption `A10`). Capacity reservations for the interactive baseline become mandatory, and the queue must degrade batch work gracefully (`R2`).
- Every managed service adopted requires a documented residency position covering customer data, metadata *and* vendor support access (`NFR-RES-2`) before adoption. This is a standing gate on the platform roadmap, not a one-off review.

### Reversibility

**Hard.** Provider migration is a multi-quarter programme. This is why the portability seams in
[Architecture §16.1](02-architecture.md#161-the-headline-trade-off-managed-velocity-vs-portability-and-control)
are paid for up front: OCI images, MLflow-compatible tracking, open table formats, content-addressed
signed artefacts. Those bound the cost of being wrong.

---

## ADR-002 — Isolation boundaries

**Status:** Accepted.
**Serves:** `C1`, `C6`, `FR-WS-6`, `FR-PR-5`, `NFR-SEC-1`.

### Context

Fifty data scientists across multiple projects, working on data of differing sensitivity, plus
production workloads serving customers. Something must contain a mistake or a compromise.

### Options

1. **One account, separated by IAM and tags.** Cheapest to build, weakest boundary — a single policy error grants broad access, and blast radius is the whole platform.
2. **One account per environment.** Standard practice; separates dev from production.
3. **Account per environment *and* per data zone, with a separate platform account and a separately governed audit account.** Most accounts to manage; strongest containment.

### Decision

**Option 3.** Accounts for: shared services/network, platform control plane, audit archive, raw data
zone, curated data zone, sandbox, restricted dev, pre-prod, production.

The two non-obvious splits carry most of the value:

- **Audit archive is separately governed.** Platform administrators can write to it and cannot alter or delete from it. If the operators of a system can edit its audit log, the system has no audit log (`FR-OB-2`).
- **Platform control plane is separate from every workload account.** The registry is the promotion boundary; a compromised project must not be able to rewrite its own model lineage or approval records.

### Consequences

- More accounts to bootstrap and govern, which is only tolerable with landing-zone automation. Accepted: automation is required anyway by `NFR-OPS-1`.
- Cross-account access becomes explicit and reviewable — a benefit, not just a cost. Every data path is a named role assumption that appears in the audit log.
- The platform team can operate the platform without entitlement to customer data, which is what makes the persona separation in [PRD §4](01-prd.md#4-personas) real.

### Reversibility

**Hard.** Retrofitting account boundaries after workloads land is a migration. Get it right at M0.

---

## ADR-003 — Network topology

**Status:** Accepted.
**Serves:** `C2`, `FR-WS-1`, `FR-WS-3`, `FR-SE-5`, `FR-IN-2`.

### Context

`C2` requires restricted internet access. Data scientists nevertheless need packages, base images and
occasionally pretrained weights.

### Options

1. **Internet access with an egress firewall allowlist.** Simplest for users; the control is a rule set, and rule sets drift open.
2. **No egress route at all.** Strongest, but breaks package installation entirely unless replaced.
3. **No egress route from workload subnets, private endpoints for all cloud services, plus a single inspected proxy path used by the platform's own supply chain and the approved export workflow.**

### Decision

**Option 3.** Hub-and-spoke with centralised DNS; no internet gateway or NAT in analysis or training
subnets; private endpoints for every cloud service; one forward proxy with allowlist, TLS inspection
and DLP, not reachable by user code for general browsing.

Two points worth stating plainly:

- **Absence of a route beats a firewall rule.** A missing route cannot be misconfigured open by a team-level change; an allowlist can.
- **Private endpoints are an identity control, not just a network one.** With public service endpoints, a stolen credential works from anywhere on the internet. With private-only endpoints, the credential is useless without network position inside the boundary.

### Consequences

- Private endpoint sprawl and cost; every new service needs an endpoint and a DNS entry. Absorbed by landing-zone automation.
- Users cannot reach the internet, so the internal supply chain ([ADR-006](#adr-006--restricted-egress-with-an-internal-supply-chain)) becomes load-bearing. If it is slow or incomplete, the whole platform is judged unusable (`R1`, `R10`).
- Workspaces have no public URL, which removes an entire class of external attack surface.

### Reversibility

**Medium.** Topology changes are disruptive but bounded, and mostly expressible as
infrastructure-as-code changes.

---

## ADR-004 — Notebooks vs containers vs Kubernetes

**Status:** Accepted, with [ADR-004a](#adr-004a--kubernetes-adoption-trigger) as the review trigger.
**Serves:** `DG`, `C3`, `C5`, `FR-WS-2`, `FR-CP-1`, `FR-CP-2`, `NFR-OPS-2`.

### Context

The brief lists this as a thing to think about. It is usually posed as a choice between three
options, which is the wrong framing — they are three layers, and the failure mode is using one for
another's job.

### Options

1. **Notebooks as the compute home** — attach GPU to long-lived notebook servers. Familiar to data scientists, and the source of every "GPU idle at 4% utilisation for three weeks" story. Reproducibility is impossible because there is no declared input set.
2. **Managed batch for training, notebooks as thin clients** — jobs are containers with declared inputs, submitted to a queue, running on ephemeral capacity.
3. **Self-managed Kubernetes with a GPU scheduler** (Kueue/Volcano), running notebooks, jobs and serving. Maximum control over scheduling, sharing and placement; needs a funded platform team.

### Decision

**Option 2.** Notebooks are thin clients on CPU by default; the containerised job is the unit of
work; managed batch schedules it; managed endpoints serve. Kubernetes is adopted **only** if the
organisation already runs it with a funded platform team (`Q2`).

The reasoning is a staffing argument as much as a technical one. `NFR-OPS-2` targets a platform team
of about three. A GPU Kubernetes platform — node lifecycle, driver and CUDA compatibility, cluster
upgrades, gang scheduling, MIG/time-slicing configuration, multi-tenancy hardening — is a full-time
job for more people than that. Spending the team's capacity on a scheduler, rather than on the
package mirror and paved-road templates that determine whether data scientists actually adopt the
platform, is the wrong allocation at this scale.

### Consequences

- **Given up:** gang scheduling guarantees, topology-aware placement, GPU sharing via MIG or time-slicing, and custom fair-share algorithms. At `A4` (8–12 concurrent GPU jobs) this costs some utilisation; it does not block any stated requirement.
- **Given up:** some provider independence at the job-submission and endpoint APIs.
- **Gained:** per-job isolation and automatic teardown for free — which is most of `C3` — plus no cluster operations and no upgrade treadmill.
- **Gained:** a clean migration path, because jobs are already OCI containers with declared inputs.

### Reversibility

**Medium.** Moving to Kubernetes later is a scheduler swap, not a rewrite of training code, precisely
because the unit of work is an OCI image with externalised inputs.

---

## ADR-004a — Kubernetes adoption trigger

**Status:** Accepted as a standing review condition.

Re-open [ADR-004](#adr-004--notebooks-vs-containers-vs-kubernetes) when **any** of the following
holds:

- Sustained demand exceeds ~40 concurrent GPU jobs, where bin-packing and sharing gains outweigh a platform team's cost.
- Multi-node distributed training becomes routine rather than the `A5` tail, requiring gang scheduling and topology awareness the managed service cannot express.
- The organisation adopts Kubernetes as a funded platform standard, changing the marginal cost from "a new team" to "a new namespace".
- A required workload cannot be expressed in the managed batch API.

Recording the trigger now prevents the decision being re-litigated on vibes every quarter, and
prevents it being defended past its expiry date.

---

## ADR-005 — Data access boundary

**Status:** Accepted.
**Serves:** `C1`, `C5`, `FR-DA-1`–`FR-DA-9`.

### Context

`C1` is the constraint the platform will be judged on. Fifty people need real data; the organisation
needs to know, always, who read what and why.

### Options

1. **Bucket/container ACLs per project.** Simple, and unmanageable at 50 users across many projects. No column-level control, no purpose binding, and audit is a reconstruction exercise.
2. **Copy-on-request:** a governed extract is copied into each project's space on approval. Easy to reason about, and it creates exactly the data sprawl `C1` forbids — every approval permanently multiplies the number of places the data exists.
3. **Central catalog plus policy engine, three zones, immutable versioned snapshots, short-lived scoped credentials per read.**

### Decision

**Option 3.**

- Three zones: raw (no human access), curated (masked/tokenised by default), snapshots (immutable, addressed by ID).
- One policy engine evaluating attributes — project, purpose, data classification, user training status, approval state — and returning a column list, a row filter and a masking plan.
- Reads authorised by short-lived, prefix-scoped, read-only credentials.
- Every decision, allow or deny, written to the append-only audit archive with the purpose asserted.

**Purpose binding is the part usually omitted, and it is what makes least privilege real.** A person
who works on fraud and on marketing is entitled differently in each role. Without purpose in the
policy input, they get the union of their entitlements permanently, which is neither least privilege
nor defensible to a regulator.

**Snapshots are what make `C5` achievable.** A live table changes under you; "I trained on the
customer table" is a claim, "I trained on snapshot `7f3a…`" is a fact. Snapshots also make erasure
requests tractable — you can enumerate exactly which snapshots, and therefore which models, are
affected by a deletion.

### Consequences

- The policy engine is on the critical path for all data access and **fails closed** (see [Architecture §14](02-architecture.md#14-resilience)). Deliberate: a data platform that fails open is worse than one briefly unavailable.
- Storage amplification from snapshots. Mitigated by copy-on-write open table formats, where a snapshot is metadata plus deltas rather than a full copy, plus a retention policy tied to model lifetime (`Q9`).
- Adds a request/approval step to accessing new data — the most common source of "the platform is slow" complaints, which is why it carries an explicit SLO (p95 < 1 business day).

### Reversibility

**Hard.** The zone model and snapshot semantics are foundational; retrofitting them means migrating
every dataset and every recorded lineage.

---

## ADR-006 — Restricted egress with an internal supply chain

**Status:** Accepted.
**Serves:** `C2`, `FR-WS-5`, `FR-SE-5`, `FR-MR-5`, `R10`.

### Context

Removing internet access without replacing what it provided guarantees the platform is bypassed. Data
scientists need packages, base images and pretrained weights, and they will find a way to get them.

### Options

1. **Allowlist PyPI, conda-forge and model hubs through a proxy.** Convenient; leaves an uninspected credentialed egress path to services that host user-uploadable content, which is both an exfiltration route and a supply-chain attack surface.
2. **Fully air-gapped with manual package review.** Maximum control; guarantees the platform is unusable for research and therefore bypassed.
3. **Internal mirror and image factory, synced on a schedule with scanning, plus a fast-path request process and a quarantined ingestion path for external model weights.**

### Decision

**Option 3.**

- **Package mirror** proxying upstream indexes, synced on schedule, with CVE and licence scanning and resolved-version pinning.
- **Image factory** producing a small curated set of base images (CPU, CUDA, distributed-training), rebuilt on schedule, scanned, signed, digest-pinned, with a published SBOM.
- **External model ingestion:** weights downloaded once into a quarantined enclave, scanned for malware **and unsafe deserialisation**, licence-checked, provenance-recorded, then digest-addressed in the registry.
- **Fast path** for new packages and upstreams with a published SLA, because the alternative to a fast path is a shadow path.

The deserialisation scan is not a formality. Loading an untrusted pickle-format checkpoint is
arbitrary code execution. A platform that lets users call `from_pretrained()` against the internet
has a remote code execution path directly into its most sensitive data zone — which defeats every
other control in this document.

### Consequences

- Real ongoing operational cost: mirror storage, sync monitoring, scan triage, request handling. This is the cost of `C2` being true rather than aspirational.
- New-package latency. Bounded by the fast-path SLA; measured, because `R10` is a genuine adoption risk.
- A curated image set means fewer environment permutations, which is a side benefit for reproducibility and support.

### Reversibility

**Easy.** Mirror scope, sync cadence and image contents are all configuration.

---

## ADR-007 — Reproducibility contract

**Status:** Accepted.
**Serves:** `C5`, `G2`, `FR-EX-1`–`FR-EX-5`, `FR-CP-9`.

### Context

`C5` requires reproducible experiments. "Reproducible" needs a definition precise enough to enforce
mechanically, and honest enough to be achievable on GPUs.

### Options

1. **Convention and documentation.** Ask people to record what they did. Fails silently and is discovered six months later when it matters.
2. **Capture at analysis time.** Audit runs after the fact and flag incomplete ones. Better, and still allows unreproducible work to reach the registry.
3. **Enforce at admission.** Jobs that cannot produce the lineage tuple are rejected before scheduling.

### Decision

**Option 3.** Seven mandatory fields: git SHA, image digest, dataset snapshot ID(s), resolved
parameters, dependency lockfile, random seeds, hardware profile. Enforced by admission control;
captured automatically by the platform SDK so the cost to the user is approximately zero. Mutable
image tags are prohibited platform-wide.

**Bit-exact reproducibility is explicitly not promised.** Non-deterministic GPU kernels, atomic
reductions and mixed-precision arithmetic make it unattainable without a substantial throughput
penalty. What is promised is **metric reproducibility within a documented tolerance** — sufficient to
defend a model to a regulator and to debug a regression. A bit-exact mode exists as an opt-in flag,
with its throughput cost documented, for the rare model that genuinely needs it.

Being honest about this matters. A platform that claims bit-exactness and cannot deliver it teaches
users that its guarantees are decorative.

### Consequences

- Enforcement at admission means some early friction — jobs get rejected — but the friction lands at the moment it is cheap to fix, with a named reason.
- The lineage tuple becomes the join key across tracking, registry, deployment records and audit. A production prediction is traceable to its source tables through it.
- Requires the platform SDK to be the standard entrypoint. Users who bypass it get rejected jobs, which is the intended incentive.

### Reversibility

**Easy.** The field set is configuration; adding a field is a schema migration on tracking.

---

## ADR-008 — GPU scheduling and cost control

**Status:** Accepted.
**Serves:** `C3`, `G3`, `FR-CP-2`–`FR-CP-7`, `NFR-COST-1`, `NFR-COST-2`.

### Context

"GPU only when needed" is an economics requirement. The failure mode is well known: GPUs attached to
long-lived notebook servers, utilised in single digits, never released, because releasing them means
queuing again.

### Options

1. **Static per-team GPU pools.** Predictable and simple; guarantees idle capacity in one team while another queues.
2. **Fully on-demand, no quotas.** Maximum flexibility; unbounded spend and no contention policy, so contention is resolved by whoever escalates loudest.
3. **Ephemeral scale-to-zero pools behind a queue with quotas, priority classes, spot default for checkpointed batch, and budget enforcement.**

### Decision

**Option 3**, with five levers applied in order of impact:

1. GPU is never attached to a session by default — interactive GPU is time-boxed and quota-checked.
2. Nodes are created per job and destroyed on completion, with hard maximum runtime and idle kill.
3. Spot/preemptible is the default for batch jobs **whose expected runtime exceeds a duration threshold**, with checkpoint/resume implemented in the platform SDK rather than left to users. Below the threshold, on-demand is the default: for a short job, checkpoint overhead plus restart latency can exceed the spot saving. The threshold is set from measured preemption rate and checkpoint cost, not guessed — see `GAP-4` in [`06-questions.md`](06-questions.md#4-the-five-questions-we-cannot-answer-well-yet).
4. Per-project quotas (concurrent GPUs, monthly GPU-hours) and priority classes: interactive > CI/eval > batch, with preemption on contention.
5. Mandatory tagging, weekly showback, alert at 80% of budget, block new GPU submissions at 100% with a documented override.

Two implementation details carry disproportionate weight:

- **Checkpointing must be in the platform, not the guidance.** If checkpointing is a user responsibility, spot adoption fails, assumption `A6` collapses, and the cost model reverts to on-demand (`R7`).
- **Show previous-run utilisation next to the resource request form.** A data scientist who can see that their last three jobs used 20% of an 8-GPU node will ask for one GPU. This is cheaper and more effective than any approval process.

Capacity reservations cover the interactive baseline and latency-sensitive serving only. Under
assumption `A10` (constrained UK GPU supply) reservations are mandatory rather than optional (`R2`).

### Consequences

- Spot preemption makes wall-clock time less predictable. Mitigated by checkpointing and by routing genuinely deadline-bound work to on-demand at higher cost — an explicit, priced choice rather than a default.
- Quotas create queuing, so queue position and expected wait must be visible, or the platform feels arbitrary.
- Blocking submissions at 100% of budget will eventually block someone important. The override path must exist, be recorded, and require a budget owner — otherwise the block will simply be disabled.

### Reversibility

**Medium.** Quota and priority policy is configuration. Moving to a different scheduling substrate is
[ADR-004a](#adr-004a--kubernetes-adoption-trigger).

---

## ADR-009 — Experiment tracking

**Status:** Accepted.
**Serves:** `C5`, `FR-EX-1`–`FR-EX-4`, `NFR-PORT-1`.

### Context

Fifty data scientists producing runs that must be comparable, searchable and retainable for the
regulatory life of any model derived from them.

### Options

1. **Provider-native tracking.** Zero operational cost, tight integration; couples the historical record — the thing with the longest retention requirement in the platform — to one provider.
2. **Self-hosted MLflow-compatible service** on in-region managed Postgres plus object storage. Small operational cost; open API; portable data.
3. **Third-party SaaS tracking** (Weights & Biases and similar). Best user experience; needs a UK-hosted deployment to satisfy `CB`, and run metrics can contain data-derived values.

### Decision

**Option 2:** MLflow-compatible API, self-hosted in region, backed by managed Postgres and object
storage, deployed and operated as code.

Reasoning: tracking data has the *longest* retention requirement of anything in the platform
(`FR-EX-4`, `Q9`) and the *lowest* operational complexity. That combination argues for the portable
option — the cost of self-hosting is small and constant, while the cost of having a decade of
experiment history locked into a provider's schema is large and grows.

Option 3 is not rejected on quality; it is rejected because residency plus the fact that logged
metrics and artefacts can be data-derived makes a SaaS boundary an unnecessary risk for a service
this simple to run.

### Consequences

- One more service the platform team operates. Small: a stateless web tier plus a managed database.
- Loses some provider-native integration convenience; regained by the platform SDK wrapping submission and logging.
- Keeps a genuine portability seam (`NFR-PORT-1`) — the tracking API is the one most likely to be depended on by user code.

### Reversibility

**Easy.** The API is open and the data model is documented, so migration in either direction is
mechanical.

---

## ADR-010 — Model registry as the promotion boundary

**Status:** Accepted.
**Serves:** `C4`, `C6`, `FR-MR-1`–`FR-MR-6`.

### Context

`C6` requires approved production promotion. That requires a single, unavoidable place where "this
model is allowed in production" is recorded.

### Options

1. **Artefacts in object storage plus a naming convention.** Zero build cost; no immutability, no lineage, no approval record, and promotion is whoever has write access.
2. **Container registry only** — bake the model into the serving image. Immutable and simple, and it conflates model version with serving-code version, so you cannot roll back one without the other, and model metadata has nowhere to live.
3. **A dedicated model registry holding immutable, signed, content-addressed versions with lineage, metrics, cards, scans and approvals attached, as the sole gate to production.**

### Decision

**Option 3.** The registry is the promotion boundary. Specifically:

- Versions are immutable and content-addressed; a second push to an existing version is rejected.
- Artefacts are signed at build time and signatures verified at deploy time.
- Stages are explicit — `candidate` → `staging` → `production` → `archived`/`quarantined` — and transitions are recorded events, not attribute edits.
- Nothing reaches production except by a registry version that has passed the gates in [ADR-011](#adr-011--gated-promotion-pipeline).
- **Model weights are classified at the classification of their training data** (`FR-MR-6`).

That last point is the load-bearing, non-obvious call. It is justified by memorisation: models
demonstrably leak training examples under membership-inference and extraction attacks, so treating
weights as unclassified derivatives is not defensible to a regulator. It drives the whole curveball
analysis — a model export becomes a data export ([`05-uk-residency.md`](05-uk-residency.md)).

Serving deployments carry the artefact rather than fetching it from the registry at runtime, so a
registry outage cannot affect production serving (see [Architecture §14](02-architecture.md#14-resilience)).

### Consequences

- Model version and serving-code version are separate, so either can roll back independently. This is the main practical benefit over option 2 during an incident.
- The registry becomes a high-value target and a compliance artefact, which is why it lives in the separately governed platform account ([ADR-002](#adr-002--isolation-boundaries)).
- Classifying weights as data adds real cost: residency constraints, DLP on model file types, no public hub pushes, encryption with the same key policy as the data.

### Reversibility

**Hard.** The registry becomes the system of record for model provenance and approvals. Migrating it
means migrating audit history.

---

## ADR-011 — Gated promotion pipeline

**Status:** Accepted.
**Serves:** `C6`, `FR-PR-1`–`FR-PR-7`, `R6`.

### Context

`C6` requires approval. Approval is only meaningful if it is an artefact, cannot be skipped, and is
backed by checks that can actually fail.

### Options

1. **Human review of a document, then a manual deploy.** Familiar; unauditable in practice, slow, and the reviewer has no mechanical evidence to review.
2. **Automated tests only, auto-deploy on pass.** Fast; no accountability, and unacceptable for models affecting customers under any model-risk regime.
3. **Automated gates that fail closed, then a recorded two-person approval, then progressive rollout with automatic rollback.**

### Decision

**Option 3.** Nine gates in order — lineage completeness, eval thresholds including per-slice, bias
and fairness, robustness and training-serving skew, artefact PII scan, image CVE scan, model card
completeness, signature validity, two-person approval with the author excluded. Then shadow → canary
→ progressive rollout, with automatic rollback on latency, error, drift or business-metric breach.

Three points that matter more than the list:

- **Per-slice metrics, not just the headline.** A model that improves aggregate accuracy while regressing on a minority segment is *the* standard failure mode, and an aggregate-only gate passes it happily.
- **Automation keeps the gate cheap.** Nine manual gates would be abandoned within a quarter. Eight automated gates plus one human decision is sustainable.
- **A gate failure rate of zero is a finding.** It means thresholds are set below what the models actually do and the gates are decorative (`R6`). Gate failure rate is a monitored platform metric.

Retraining triggered by schedule or drift produces a **candidate only** (`FR-PR-6`). Automated
retraining with automated promotion is explicitly out of scope — it is the fastest route to silently
shipping a model trained on corrupted data.

### Consequences

- Adds latency between candidate and production, which is why approval-to-production carries an SLO (p95 < 4 h) and approvers have a named SLA (`Q8`).
- Requires an eval suite per model family, which is real work owned by ML engineers, not the platform team. The platform provides the harness; the model owner provides the thresholds.
- Production denies manual mutation (`FR-PR-5`), so break-glass must exist and be recorded ([ADR-012](#adr-012--identity-and-secrets)).

### Reversibility

**Easy.** Gate set and thresholds are configuration. A risk-tiered gate set (lighter gates for
low-impact internal models) is the obvious follow-up if velocity suffers.

---

## ADR-012 — Identity and secrets

**Status:** Accepted.
**Serves:** `C7`, `FR-SE-1`–`FR-SE-6`, `FR-DA-6`.

### Context

`C7` says no secrets in code or notebooks. Every organisation has this policy; most have secrets in
notebooks anyway.

### Options

1. **Policy plus secret scanning.** Detects the violation after it happens. Necessary, insufficient.
2. **Central secret manager, retrieved at runtime.** Much better; still leaves a bootstrap credential, which is the one that ends up pasted into a notebook.
3. **Workload identity federation end to end — no long-lived credential exists for any human or workload.**

### Decision

**Option 3**, with 1 and 2 retained as supporting controls.

- Humans: IdP → SSO → federated role, MFA and device posture. No cloud access keys issued to people, ever.
- Notebook sessions and training jobs: platform-issued, session- or job-scoped workload identity, bound to the project and the specific dataset entitlements.
- CI/CD: OIDC federation from the CI system to a cloud role. No stored cloud keys in CI.
- Third-party systems: secret in the central manager, fetched at runtime by identity, automatically rotated.
- Data reads: short-lived, prefix-scoped, read-only credentials per read ([ADR-005](#adr-005--data-access-boundary)).

Plus: secret scanning pre-commit and server-side with push blocked on detection; notebook output
stripping so sampled data and tokens never enter git; customer-managed keys whose policy denies use
outside the permitted region.

**The design principle is that the requirement is satisfied by making it vacuous.** There is no
secret to paste, so pasting a secret is not a thing that can happen. Scanning exists to catch the
edge cases and third-party credentials, not as the primary control.

Break-glass elevation is time-boxed, requires a written justification and a second approver, and the
session is recorded (`FR-SE-6`). An emergency path that does not exist gets built informally, and
informal ones are not recorded.

### Consequences

- Requires the IdP integration and federation to be right at M0/M1; it is a prerequisite for everything else.
- Some third-party tooling only accepts static credentials. Those live in the secret manager with automatic rotation, and each one is a recorded exception with an owner.
- Key policy denying out-of-region use makes residency enforceable cryptographically — a copy that escapes the region is unreadable. This is the strongest single residency control available.

### Reversibility

**Medium.** Federation is foundational, but it is configuration rather than data.

---

## ADR-013 — Inference pattern selection

**Status:** Accepted.
**Serves:** `FR-IN-1`–`FR-IN-7`, `G3`.

### Context

The brief asks for an inference pattern, singular. Committing to one pattern for all models is the
error — it either over-provisions cheap use cases or under-serves latency-critical ones.

### Options

1. **Online endpoints for everything.** Uniform and simple to explain; pays for always-on capacity for models whose consumers read the output once a day.
2. **Batch for everything.** Cheapest; cannot serve request-driven use cases at all.
3. **Selection rule with batch as the default, stream for event-driven, online where a latency SLO demands it.**

### Decision

**Option 3**, with the default biased towards cheap:

- **Batch scoring is the default.** Predictions written to a table in the curated zone.
- **Stream scoring** for event-driven, seconds-latency needs.
- **Online endpoints** only where a consumer has a documented sub-second latency SLO and a named owner (`FR-IN-1`). Private, mTLS, authenticated, rate-limited behind an internal gateway. CPU/quantised by default; GPU by explicit exception (`FR-IN-6`).

Making batch the default and requiring justification for online is the whole point of this ADR. In
practice most internal ML consumers do not need sub-second latency; they ask for an endpoint because
that is what they have seen before. Requiring a stated latency SLO turns that into a five-minute
conversation that usually ends in a nightly batch job.

Supporting requirements: endpoints report the serving model version in response metadata, so a
prediction traces to its training data (`FR-IN-4`); sampled requests and responses feed drift
monitoring with PII scrubbed (`FR-IN-3`); the same transformation code runs in training and serving,
with a skew test as a promotion gate (`FR-IN-7`).

### Consequences

- Three patterns to support instead of one — more platform surface, in exchange for order-of-magnitude cost differences on the majority of workloads.
- Requires the design-review conversation to happen. This is a process dependency, and it is the cheapest control in this document.
- Training-serving skew is the dominant correctness risk in online serving, which is why the shared-transformation requirement and the skew gate are non-optional.

### Reversibility

**Easy.** Per-model choice; a model can move between patterns as its consumers change.

---

## ADR-014 — UK data residency enforcement

**Status:** Accepted.
**Serves:** `CB`, `NFR-RES-1`–`NFR-RES-3`, `FR-OB-4`.

### Context

The curveball: customer data and trained models must never leave the UK. Detail in
[`05-uk-residency.md`](05-uk-residency.md); this records the enforcement decision.

### Options

1. **Configure resources in UK regions and document the intent.** Zero build cost, and it is a convention. Conventions are broken by the next engineer in a hurry.
2. **Detect and alert on violations.** Better; the data has already left by the time the alert fires. For residency, detection after the fact is not a control, it is an incident report.
3. **Preventive organisation-level policy that denies out-of-region resource creation, combined with regional key policy, combined with continuous conformance reporting.**

### Decision

**Option 3.** Three layers:

- **Prevent:** organisation-level policy at the root denying resource creation outside permitted UK regions, denying cross-region replication configuration, and applying to every account including the platform team's — no team-level override exists.
- **Cryptographic:** customer-managed keys held in region, with key policies denying use from outside it. A copy that escapes the region is ciphertext without a key.
- **Detect:** continuous conformance reporting on any resource holding classified artefacts outside the permitted region, with the report exportable as audit evidence (`FR-OB-4`).

The key-policy layer is what makes this robust rather than merely configured. Preventive policy stops
the resource being created; the key policy means that even if some path is missed, the escaped data is
unusable.

Scope explicitly includes the things usually forgotten: backups, telemetry and logs, CI runner
execution, and **model weights** (`NFR-RES-3`, via [ADR-010](#adr-010--model-registry-as-the-promotion-boundary)).

### Consequences

- No cross-region DR for AWS/GCP — see [ADR-015](#adr-015--resilience-without-leaving-the-uk) and `R3`.
- Every managed service requires a residency attestation covering customer data, metadata and vendor support access before adoption (`NFR-RES-2`). Some services will be unavailable as a result; that is the constraint working correctly.
- SaaS CI runners and SaaS observability are excluded unless UK-hosted; self-hosted in-region runners and an in-region telemetry stack are required.
- Third-party hosted model APIs outside the UK are excluded, which removes a capability data scientists will ask for (`Q6`).

### Reversibility

**Hard.** Region choice binds data location. Relaxing the constraint later is easy; tightening it
after data has spread is a data-deletion exercise across every system that ever touched it.

---

## ADR-015 — Resilience without leaving the UK

**Status:** Proposed. Requires business acceptance of the stated RTO.
**Serves:** `NFR-AVAIL-1`, `NFR-AVAIL-2`, `FR-IN-5`, `FR-PR-7`, `R3`.

### Context

Standard DR means replicating to a second region. `CB` forbids that for anything holding customer
data or model weights, and AWS and GCP each have exactly one UK region
([ADR-001](#adr-001--cloud-provider-and-region)).

### Options

1. **Cross-region DR to an EU region.** Standard, well-understood, and a direct breach of `CB`. Rejected.
2. **Multi-AZ within the single UK region, immutable in-region backups with object lock, and full rebuild-from-code.** Survives AZ loss transparently; regional loss means rebuild, with an RTO in days.
3. **Azure `uksouth` primary with `ukwest` as DR target.** The only in-country cross-region option among the three providers. Costs a change of provider and a thinner secondary region.
4. **Cross-provider DR within the UK.** Two platforms to build and operate, at roughly double the cost, for a scenario measured in single-digit hours per year. Rejected as disproportionate at this scale.

### Decision

**Option 2 for the AWS reference implementation**, with **option 3 as the pre-agreed escalation** if
the business rejects the RTO.

- Serving: multi-AZ, ≥ 2 replicas, defined autoscaling bounds. AZ loss causes no SLO breach.
- Training: restartable, not highly available. Checkpointing makes AZ loss and spot preemption equivalent events — both just resume.
- State: zone-redundant object storage for snapshots, artefacts and checkpoints; immutable in-region backups with object lock for the registry, tracking and catalog metadata.
- Recovery: infrastructure, pipelines and configuration in git, so the platform is rebuildable from code plus backups.
- Registry outage does not affect serving, because deployments carry their artefact rather than fetching it at runtime.
- Policy engine fails closed, trading availability for safety deliberately.
- Serving degradation ladder agreed per consumer **before** launch, down to and including "no prediction available" ([Architecture §14](02-architecture.md#14-resilience)).

### Consequences

- **Regional-outage RTO is measured in days, and this requires explicit, documented business acceptance.** Presenting it as a technical detail would be dishonest — it is a business risk acceptance, and the platform's obligation is to make it legible, not to hide it behind "multi-AZ".
- Backup restore must be tested on a schedule, not assumed. An untested restore is not a backup.
- The degradation ladder pushes work onto consuming teams, which is correct: a consumer that cannot handle a missing prediction has an availability requirement the platform must be told about before launch, not during an incident.

### Reversibility

**Medium.** Moving to option 3 is the provider migration in
[ADR-001](#adr-001--cloud-provider-and-region) — expensive but pre-analysed, which is the point of
recording it here rather than discovering it during an outage.
