# Architecture — Secure AI / ML Development Platform

Companion to [`01-prd.md`](01-prd.md). Rationale for each choice is in
[`03-decisions.md`](03-decisions.md); provider mapping in
[`04-cloud-mapping.md`](04-cloud-mapping.md); residency deltas in
[`05-uk-residency.md`](05-uk-residency.md).

---

## 1. Principles

These are the tie-breakers. When two designs both satisfy the requirements, these decide.

1. **Boundaries before products.** Draw the trust boundary first; pick the service that fits inside it second. A product name is never a design.
2. **The job is the unit of work.** Interactive sessions are for thinking. Anything whose result matters runs as a job with declared inputs.
3. **Immutability over process.** Snapshots, digests, content-addressed artefacts. Prefer a control that *cannot* be violated over one that is *not supposed to* be.
4. **Make the safe path the fast path.** A package mirror that resolves in seconds beats a policy telling people not to use PyPI.
5. **Ephemeral by default.** Compute that exists only while work exists cannot be idle, stale or forgotten.
6. **Identity, never credentials.** If there is no secret, there is nothing to leak.
7. **Governance as artefacts.** Approvals, evaluations and lineage are machine-readable records, not human memory.
8. **Portable at the seams.** Accept provider coupling in the middle; keep the edges standard — OCI images, open table formats, an MLflow-compatible tracking API, object storage.

---

## 2. Logical architecture

Six zones with distinct trust levels. Arrows are the only permitted paths; anything not drawn is
denied by network policy, IAM policy, or both.

```mermaid
flowchart LR
  subgraph ACC["Access"]
    IDP["Corporate IdP: SSO, MFA, device posture"]
    ZT["Private access proxy"]
  end

  subgraph ANA["Analysis zone - no egress, CPU default"]
    NB["Managed notebooks"]
    IDE["Remote IDE sessions"]
  end

  subgraph TRN["Training zone - ephemeral GPU"]
    QUE["Queue: admission, quota, priority"]
    JOB["Containerised training jobs"]
    CKPT["Checkpoint store"]
  end

  subgraph DAT["Governed data zone"]
    CAT["Catalog and policy engine"]
    RAWZ["Raw - no human access"]
    CURZ["Curated - masked and tokenised"]
    SNAP["Immutable dataset snapshots"]
  end

  subgraph PLT["Platform control plane"]
    IMG["Image factory and package mirror"]
    TRK["Experiment tracking"]
    REG["Model registry - signed, immutable"]
    CICD["Code CI and model CD pipelines"]
    SEC["Secret manager and identity broker"]
    OBS["Observability and audit archive"]
  end

  subgraph SRV["Serving zone - production"]
    ONL["Online endpoints"]
    BAT["Batch scoring"]
    STR["Stream scoring"]
    GW["Private API gateway"]
  end

  IDP --> ZT
  ZT --> NB
  ZT --> IDE
  NB -->|"sampled, masked reads"| CAT
  CAT --> CURZ
  CURZ --> SNAP
  RAWZ -->|"ingest and curate jobs only"| CURZ
  NB -->|"submit job"| QUE
  QUE --> JOB
  SNAP -->|"read-only, short-lived token"| JOB
  IMG --> NB
  IMG --> JOB
  JOB --> CKPT
  JOB -->|"metrics, params, lineage"| TRK
  JOB -->|"candidate artefact"| REG
  REG -->|"gated promotion"| CICD
  CICD --> ONL
  CICD --> BAT
  CICD --> STR
  SEC --> JOB
  SEC --> ONL
  ONL --> GW
  BAT --> CURZ
  ONL --> OBS
  JOB --> OBS
  NB --> OBS
```

### Why each zone exists

| Zone | Reason it is separate | What it would break if merged |
| --- | --- | --- |
| **Access** | Authentication and device trust must be evaluated before any network path to data exists | Merging into the analysis zone means a compromised laptop reaches data directly |
| **Analysis** | Humans need interactivity; interactivity means arbitrary code, so it gets the least privilege and no egress | If notebooks could egress, every other data control is decorative |
| **Training** | Bulk data reads and expensive accelerators need different lifecycle and cost controls from interactive work | Merging means GPUs live as long as people's sessions — the exact failure `C3` prohibits |
| **Governed data** | Policy must be enforced at the data, once, for all consumers | Per-consumer enforcement guarantees drift and inconsistency |
| **Control plane** | Registry, tracking and pipelines must be trusted by, and survive, every workload environment; the platform team operates here without data entitlement | Merging into workload accounts means a compromised project can rewrite its own model lineage |
| **Serving** | Production blast radius must be independent of experimentation | A runaway notebook could take down a customer-facing endpoint |

---

## 3. Environment and account topology

Isolation is enforced at the account/subscription/project level, because that is the only boundary
the provider enforces for you. Everything below is region-locked to the UK by organisation policy
([ADR-014](03-decisions.md#adr-014--uk-data-residency-enforcement)).

```mermaid
flowchart TB
  subgraph ORG["Cloud organisation - UK region policy applied at root"]
    subgraph SH["Shared services"]
      NETH["Network hub: DNS, egress proxy, private endpoints"]
      PLATA["Platform: registry, tracking, catalog, secrets, CI"]
      LOGA["Log and audit archive - retention locked"]
    end
    subgraph DA["Data accounts"]
      RAWA["Raw zone - ingestion only"]
      CURA["Curated zone - policy enforced"]
      SNAPA["Snapshot store"]
    end
    subgraph WL["Workload accounts"]
      SBX["Sandbox - synthetic data only"]
      RES["Restricted dev - real data, no egress"]
      PPR["Pre-prod - shadow traffic"]
      PRD["Production - pipeline identity only"]
    end
  end

  NETH --- SBX
  NETH --- RES
  NETH --- PPR
  NETH --- PRD
  PLATA --> RES
  PLATA --> PPR
  PLATA --> PRD
  CURA --> SNAPA
  RAWA --> CURA
  SNAPA -->|"read-only cross-account role"| RES
  SNAPA -->|"read-only cross-account role"| PPR
  RES -->|"candidate models only"| PLATA
  PLATA -->|"approved versions only"| PRD
  SBX -->|"no data path"| CURA
  RES --> LOGA
  PRD --> LOGA
```

| Account | Who has access | Data | Notes |
| --- | --- | --- | --- |
| Shared services | Platform team (infra roles, no data roles) | Metadata, artefacts, logs | Holds the registry — the promotion boundary. Platform team can operate it without reading customer data |
| Log/audit archive | Security only; write-only from everywhere else | Audit records | Separate governance so platform admins cannot erase their own tracks (`FR-OB-2`) |
| Raw zone | Ingestion pipelines only | Highest classification, unmasked | No interactive human principal is ever granted access (`FR-DA-4`) |
| Curated zone | Policy engine mediates all reads | Masked/tokenised by default | Single point of policy enforcement |
| Sandbox | All data scientists, freely | Synthetic only | Where people learn the platform and break things safely |
| Restricted dev | Project members, per project | Real data, masked per entitlement | The real working environment. No egress |
| Pre-prod | Pipeline identity + ML engineers | Real data, shadow traffic | Where deployment behaviour is proven before customers see it |
| Production | Pipeline identity only; humans read-only | Live features and predictions | Manual mutation denied (`FR-PR-5`) |

**The `SBX -->|"no data path"| CURA` edge is drawn deliberately as a non-path.** Sandbox exists so
that "I just want to try something" never becomes a reason to request real data.

---

## 4. Network and connectivity

```mermaid
flowchart LR
  U["Data scientist device - managed, posture checked"]
  U -->|"SSO plus mTLS"| ZTP["Private access proxy"]

  subgraph VNET["Restricted network - no internet gateway, no default NAT"]
    ZTP --> PEW["Private endpoint: workspace"]
    PEW --> NBK["Notebook or IDE session"]
    NBK --> PEP["Private endpoints: object store, registry, tracking, secrets, catalog"]
    NBK --> PXY["Forward proxy - allowlist, TLS inspection, DLP"]
    JOBN["Training job node"] --> PEP
    JOBN --> PXY
  end

  PXY --> MIR["Internal package mirror and OCI registry"]
  MIR -.->|"scheduled sync, CVE and licence scan, human approval for new upstreams"| NET["Public upstreams"]
  PXY -.->|"deny by default"| NET
```

Design points:

- **No internet gateway or NAT in the restricted subnets.** Absence of a route is a stronger control than a firewall rule, because it cannot be misconfigured open by a team-level change.
- **Every cloud service is reached over a private endpoint.** This matters more than it looks: a public service endpoint means data leaves the VPC over the provider backbone and, critically, means a stolen credential is usable from the internet. Private-only means a credential is worthless without network position.
- **One inspected egress path**, through a forward proxy with an explicit allowlist, TLS inspection and DLP. Used by the mirror sync and the approved export workflow — not by user code.
- **Access to workspaces is private-only.** No public notebook URL exists, so there is no login page to brute force and no zero-day in a public UI to exploit.
- **DNS is centralised** in the hub, so private endpoint resolution cannot be bypassed by a team pointing at a public name.

---

## 5. Data access boundary

The single most important control surface. Three zones, one policy engine, immutable snapshots.

| Zone | Contents | Human access | Writers | Retention |
| --- | --- | --- | --- | --- |
| **Raw** | Source-system fidelity, unmasked, including PII | **None** | Ingestion jobs only | Per source contract |
| **Curated** | Conformed, quality-checked tables. PII tokenised or column-withheld by default | Via policy engine only | Curation jobs only | Long-lived |
| **Snapshots** | Immutable point-in-time materialisations of a curated query, addressed by snapshot ID | Read-only, via short-lived scoped token | Snapshot service only | Tied to the lifetime of models trained on them (`Q9`) |
| **Project workspace** | Derived features, intermediate artefacts, scratch | Project members | Project identities | Lifecycle-expired |

### 5.1 Read path

```mermaid
sequenceDiagram
  actor DS as Data scientist
  participant NB as Notebook
  participant CAT as Catalog and policy engine
  participant BRK as Identity broker
  participant SNP as Snapshot store
  participant AUD as Audit archive

  DS->>NB: read dataset customers, version 7
  NB->>CAT: resolve name plus version, assert purpose and project
  CAT->>CAT: evaluate attributes - project, classification, purpose, training status, approvals
  alt not entitled
    CAT-->>NB: deny with reason and request link
    CAT->>AUD: record denial
  else entitled
    CAT-->>NB: allow columns, row filter, masking plan
    NB->>BRK: request scoped credential for snapshot 7
    BRK-->>NB: read-only token, prefix scoped, 60 minute TTL
    NB->>SNP: read projection
    SNP-->>NB: masked rows
    CAT->>AUD: record principal, purpose, columns, snapshot id, row count
  end
```

Three things this buys:

1. **Policy is evaluated once, centrally.** Notebook code cannot bypass masking, because masking happens before the bytes are handed over.
2. **Purpose binding.** The same person is entitled differently depending on which project they are acting for. This is what makes "least privilege" real for people who work across projects.
3. **Attribution.** Every read has a principal, a purpose, a column list and a snapshot ID in a log the platform team cannot alter. When someone asks "who has seen this customer's data?", there is an answer.

### 5.2 Why snapshots, not live tables

Live tables and reproducibility are mutually exclusive — a table changes under you. A snapshot ID
converts "I trained on the customer table" into "I trained on exactly these bytes", which is the
difference between a claim and a fact. It also makes GDPR erasure tractable: you know precisely
which snapshots, and therefore which models, are affected by a deletion request.

Cost of this: storage amplification and snapshot lifecycle management. Mitigated by using
copy-on-write open table formats (Iceberg/Delta-style) so a snapshot is metadata plus deltas, not a
full copy.

### 5.3 Egress control for data

Deny by default at four layers, because a single layer is a single mistake away from failing:

| Layer | Control |
| --- | --- |
| Network | No route to the internet from analysis or training subnets |
| Identity | Job and session identities have no write permission to any destination outside their project prefix; cross-account write is explicitly denied |
| Storage policy | Bucket/container policies deny principals outside the organisation and deny cross-region replication |
| Inspection | The one approved export path enforces two-person approval, DLP content scan, and an immutable audit record (`FR-DA-8`) |

---

## 6. Compute model

### 6.1 Notebooks vs containers vs Kubernetes

The question the brief asks. The answer is that these are not alternatives — they are different
layers, and the mistake is using one for another's job.

| Concern | Right tool | Reason |
| --- | --- | --- |
| Interactive exploration, plotting, small-sample analysis | **Notebook / remote IDE** | Humans need a REPL. Sample data, CPU, cheap, disposable |
| Anything whose result is recorded, compared or promoted | **Container job** | Declared inputs, pinned image, reproducible, schedulable, auto-terminating |
| Multi-tenant scheduling substrate for those jobs | **Managed batch service** — Kubernetes **only** if already owned | 50 data scientists does not fund a GPU Kubernetes platform team |
| Long-lived production serving | Managed endpoints, or Kubernetes if it is the org standard | Serving needs autoscaling and rollout control, which both provide |

Decision: **managed batch for training; managed endpoints for serving; adopt Kubernetes only if the
organisation already runs it with a funded platform team** ([ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes), open question `Q2`).

The trade-off is explicit: managed batch costs scheduling sophistication (gang scheduling, topology
awareness, GPU sharing via MIG/time-slicing, custom fair-share) and adds provider coupling. It buys
back per-job isolation, automatic teardown, no control-plane operations, and no cluster upgrade
treadmill. At `A4` scale (8–12 concurrent GPU jobs) the sophistication is not yet worth a team. At
50+ concurrent GPU jobs it is, and the escape hatch is that jobs are already OCI containers, so
moving to Kubernetes with Kueue or Volcano is a scheduler swap rather than a rewrite.

### 6.2 The notebook is a thin client

Concretely, what "thin client" means:

- Default profile: CPU, no accelerator (`FR-WS-2`). Users who need GPU for a quick interactive debug get a **time-boxed** attachment against quota.
- Notebooks read **sampled and masked** data by default. Full-dataset reads happen in jobs.
- The primary notebook action is **"submit this as a job"** — a first-class button/CLI that packages the current code SHA, resolves the image digest, binds the dataset snapshot and submits to the queue.
- Home volumes persist; compute does not (`FR-WS-4`).

This one decision resolves four constraints at once: GPU only when needed (`C3`), reproducibility
(`C5`), no secrets (`C7`, because the job gets its own identity), and sensitive data handling (`C1`,
because bulk reads happen in a controlled context rather than an interactive one).

### 6.3 Training job anatomy

```mermaid
flowchart TB
  SUBM["Submit: code SHA, image digest, dataset snapshot ids, params, resources, priority"] --> ADM{"Admission control"}
  ADM -->|"mutable tag, unapproved image, or incomplete lineage"| REJ["Reject with named reason"]
  ADM -->|"valid"| QTA{"Project quota available?"}
  QTA -->|"no"| HELD["Held - notify owner, show queue position"]
  QTA -->|"yes"| PRI{"Priority class"}
  PRI -->|"interactive"| RSV["Reserved or on-demand GPU"]
  PRI -->|"CI and eval"| ODM["On-demand GPU"]
  PRI -->|"batch, checkpointed"| SPT["Spot or preemptible GPU"]
  RSV --> RUN["Ephemeral GPU node - scoped identity, no egress"]
  ODM --> RUN
  SPT --> RUN
  RUN -->|"every N steps"| CKP["Checkpoint to object store"]
  CKP -->|"on preemption"| RUN
  RUN --> TRKW["Write metrics, params, lineage to tracking"]
  RUN --> ART["Write candidate artefact"]
  RUN -->|"completion, idle, or max runtime"| TERM["Terminate node, release quota"]
  RUN --> TAG["Tagged usage record"]
  TAG --> SHOW["Per-project showback"]
```

### 6.4 Supply chain: the image factory and package mirror

"Restricted internet access" is where secure ML platforms usually fail — not because the control is
wrong, but because nobody replaces what was removed. Data scientists legitimately need packages and
pretrained weights.

| Need | Provision | Control |
| --- | --- | --- |
| Python/R/system packages | Internal mirror proxying upstream indexes | Scheduled sync, CVE + licence scan, resolved-version pinning, fast-path request for new packages with a published SLA (`R10`) |
| Base images | Image factory: a small set of curated, versioned base images (CPU, CUDA, distributed-training) | Rebuilt on schedule, CVE scanned, signed, digest-pinned, SBOM published |
| Pretrained model weights | External model ingestion path into the registry | Downloaded once in a quarantined enclave, malware + pickle-deserialisation scan, licence check, provenance record, then digest-addressed in the registry (`FR-MR-5`) |
| Documentation and reference | Internal docs mirror; allowlisted read-only domains via the inspected proxy | No credentialed egress; no upload capability |

The pickle scan is not paranoia: loading an untrusted checkpoint is arbitrary code execution inside
your data boundary. Any platform that lets users `from_pretrained()` straight off the internet has a
remote code execution path into the restricted zone.

---

## 7. GPU scheduling and cost control

`C3` is an economics problem with an engineering solution. Five levers, in order of impact:

| Lever | Mechanism | Effect |
| --- | --- | --- |
| **1. Never allocate GPU to a session** | CPU-default workspaces; GPU only via jobs or time-boxed attachment | Removes the largest source of idle accelerator time |
| **2. Ephemeral, scale-to-zero pools** | Node created per job, destroyed on completion; hard max runtime and idle kill | Utilisation while allocated approaches the job's own utilisation |
| **3. Spot by default for checkpointed batch** | Platform SDK implements checkpoint/resume; spot is the default class | The single biggest unit-cost reduction, contingent on assumption `A6` |
| **4. Quotas and priority classes** | Per-project concurrent-GPU and monthly GPU-hour budgets; interactive preempts batch | Converts contention from a queue-jumping argument into a policy |
| **5. Showback and budget enforcement** | Mandatory tagging; weekly per-project report; alert at 80%, block new submissions at 100% | Makes cost visible to the person who can change it |

Right-sizing sits underneath all five: publish a small set of GPU profiles with guidance, and put the
observed utilisation of previous runs next to the request form. A data scientist who can see that
their last three jobs used 20% of an 8-GPU node will ask for one GPU.

**Capacity reservations** cover only the interactive baseline and any latency-sensitive serving.
Everything else bursts. Under assumption `A10` (constrained UK GPU supply), reservations become
mandatory rather than an optimisation — see `R2`.

---

## 8. Reproducibility contract

A run is promotable only if it records all seven fields. Admission control rejects submissions that
cannot produce them, so the contract is enforced at the point of work rather than audited later.

| Field | Source | Why it is required |
| --- | --- | --- |
| Git commit SHA | CI or notebook submit action | The code that ran |
| Container image digest | Image factory, digest not tag | The environment that ran it — libraries, CUDA, drivers |
| Dataset snapshot ID(s) | Snapshot service | The exact bytes consumed |
| Resolved parameters | Config resolution at submit time | Defaults and overrides collapsed to actual values |
| Dependency lockfile | Captured from the running environment | Catches anything the image digest does not pin |
| Random seeds | Set and captured by the platform SDK | Bounds run-to-run variance |
| Hardware profile | Scheduler | GPU model and count materially affect numerics and throughput |

**Bit-exact reproducibility is not promised.** Non-deterministic GPU kernels, atomics and
mixed-precision arithmetic make it unattainable without a large performance cost. What is promised is
**metric reproducibility within a documented tolerance** (`FR-EX-5`) — enough to defend a model to a
regulator and to debug a regression. Bit-exact mode is available as an opt-in flag for the rare model
that requires it, at a documented throughput penalty.

`latest` and other mutable tags are prohibited platform-wide (`FR-CP-9`). A mutable tag is a
reproducibility failure waiting for a rebuild.

---

## 9. Experiment tracking and model registry

Two services, deliberately separate, with different lifecycles:

| | Tracking | Registry |
| --- | --- | --- |
| Contains | Every run, including failures | Only curated candidates and above |
| Volume | High, noisy | Low, valuable |
| Mutability | Append-only run records | Immutable versions, mutable stage pointer |
| Audience | Data scientists comparing ideas | Governance, deployment, audit |
| Retention | Per policy, prunable for abandoned work | Regulatory lifetime of the model |

Keeping them separate stops the registry filling with noise and stops governance controls being
applied to exploratory work, which would kill velocity for no assurance gain.

Registry contents per version (`FR-MR-2`): artefact digest and signature, lineage tuple, eval metrics
including per-slice, dataset card, model card, dependency SBOM, scan results, approval records, stage
history.

**Model weights are classified at the classification of their training data** (`FR-MR-6`). This is
the non-obvious call, and it drives the curveball analysis: a model trained on UK customer data is,
for residency purposes, UK customer data. Justification is memorisation — models demonstrably leak
training examples under membership-inference and extraction attacks, so treating weights as
derivative-but-unclassified is not defensible.

---

## 10. CI/CD and the promotion boundary

Two pipelines. Only the second one can reach production, and it cannot be bypassed.

```mermaid
flowchart LR
  MRG["Merge to main"] --> BLD["Code CI: lint, unit tests, build image, push by digest"]
  BLD --> TRN["Model CD: training job in restricted env"]
  SCH["Schedule or drift alert"] --> TRN
  TRN --> LOG["Run recorded in tracking with lineage tuple"]
  LOG --> EVA["Automated evaluation suite"]
  EVA --> G1{"Headline and per-slice thresholds met?"}
  G1 -->|"no"| FAIL["Stop - artefact retained for triage, gate named"]
  G1 -->|"yes"| RG["Register immutable signed version - stage candidate"]
  RG --> G2{"Bias, robustness, PII scan, CVE scan, model card complete?"}
  G2 -->|"no"| FAIL
  G2 -->|"yes"| G3{"Two-person approval - author excluded"}
  G3 -->|"rejected"| FAIL
  G3 -->|"approved"| PP["Deploy to pre-prod - shadow live traffic"]
  PP --> G4{"Shadow parity and latency within SLO?"}
  G4 -->|"no"| FAIL
  G4 -->|"yes"| CAN["Production canary at 5 percent"]
  CAN --> G5{"Latency, error rate, drift, business metric within SLO?"}
  G5 -->|"no"| RBK["Automatic rollback to previous version"]
  G5 -->|"yes"| ROLL["Progressive rollout to 100 percent"]
  ROLL --> REC["Immutable deployment record: version, approvers, gate results"]
```

### Gate table

| # | Gate | Fails closed on | Automated |
| --- | --- | --- | --- |
| 1 | Lineage complete | Any of the seven reproducibility fields missing | Yes |
| 2 | Eval thresholds | Headline metric below threshold, or any protected slice regressing beyond tolerance | Yes |
| 3 | Bias and fairness | Disparity metrics outside agreed bounds | Yes |
| 4 | Robustness | Failure on adversarial/perturbation suite; training-serving skew test | Yes |
| 5 | Artefact PII scan | Detectable training data embedded in the artefact | Yes |
| 6 | Image CVE scan | Critical/high vulnerability in the serving image | Yes |
| 7 | Model card complete | Missing intended use, limitations, training data description, owner | Yes (completeness), No (quality) |
| 8 | Signature valid | Artefact digest does not match registration | Yes |
| 9 | Two-person approval | Fewer than two distinct approvers, or author is an approver | Recorded, human decision |

**Per-slice metrics matter more than the headline.** A model that improves aggregate accuracy while
regressing on a minority segment is the standard failure mode, and an aggregate-only gate passes it.

A gate failure rate of exactly zero over time is itself a finding — it means the thresholds are set
below what the models actually do, and the gates are decorative (`R6`).

---

## 11. Inference patterns

Not one pattern. Selection is driven by the latency requirement and feature availability, and the
default is the cheapest.

```mermaid
flowchart TB
  Q1{"Consumer latency requirement"}
  Q1 -->|"hours to next day"| BAT["Batch scoring job"]
  Q1 -->|"seconds, event driven"| STR["Stream scoring consumer"]
  Q1 -->|"sub-second, request driven"| Q2{"Features available at request time?"}
  Q2 -->|"precomputed only"| ONLP["Online endpoint with precomputed feature lookup"]
  Q2 -->|"computed from request"| ONLC["Online endpoint with in-request transform"]
  BAT --> PRD1["Predictions table in curated zone"]
  STR --> PRD2["Output topic plus lake sink"]
  ONLP --> GWY["Private gateway - mTLS, authz, rate limit"]
  ONLC --> GWY
  GWY --> APP["Consuming application"]
  ONLP --> FSO["Online feature store"]
  BAT --> FSF["Offline feature store"]
  STR --> FSO
  GWY --> SAMP["Sampled request and response log - PII scrubbed"]
  SAMP --> DRF["Drift and quality monitoring"]
  DRF -->|"drift alert"| RETR["Retrain trigger - produces candidate only"]
```

| Pattern | When | Cost profile | Notes |
| --- | --- | --- | --- |
| **Batch** | Latency tolerance ≥ minutes. The default | Cheapest — compute only while scoring | Most internal ML use cases genuinely fit here. Ask for the latency SLO before assuming otherwise |
| **Stream** | Event-driven, seconds | Moderate, scales with event rate | Needs an online feature store if features are stateful |
| **Online** | Request-driven, sub-second, with a documented SLO and owner | Most expensive — always-on capacity | Requires `FR-IN-1` justification. CPU/quantised by default; GPU by exception (`FR-IN-6`) |

Training/serving skew is the dominant correctness risk in online serving, which is why the same
transformation code must run in both paths (`FR-IN-7`) and a skew test is a promotion gate.

---

## 12. Identity and secrets

The requirement is "no secrets in code/notebooks". The only reliable way to satisfy it is for there
to be no secret to put there.

| Actor | How it authenticates | Credential lifetime |
| --- | --- | --- |
| Data scientist | Corporate IdP → SSO → federated role, MFA + device posture | Session, short |
| Notebook session | Session-scoped workload identity issued by the platform | Session, auto-refreshed |
| Training job | Job-scoped workload identity, bound to project and snapshot entitlements | Job duration |
| CI/CD pipeline | Federated OIDC identity from the CI system to the cloud role — **no stored cloud keys** | Per run, minutes |
| Serving workload | Attached workload identity | Continuous, auto-rotated |
| Third-party system | Secret in the central secret manager, fetched at runtime by identity, rotated automatically | Rotation window |

Supporting controls:

- Secret scanning pre-commit and server-side; push blocked on detection (`FR-SE-3`).
- Notebook output stripping on commit, so sampled data and tokens never enter git (`FR-WS-7`).
- Customer-managed encryption keys with a key policy that denies use from outside the permitted region — this makes residency enforceable at the cryptographic layer, not just the storage layer (`FR-SE-4`).
- Break-glass elevation is time-boxed, justified, second-approved and session-recorded (`FR-SE-6`).

---

## 13. Observability and audit

Three separate streams, because they have different consumers, retention and integrity requirements:

| Stream | Contents | Destination | Integrity |
| --- | --- | --- | --- |
| **Platform telemetry** | Metrics, logs, traces for workspaces, queue, jobs, endpoints | In-region observability stack, PII scrubbed at the collector | Standard |
| **ML observability** | Run metrics, eval results, prediction distributions, drift and quality signals | Tracking + monitoring stores | Standard |
| **Audit** | Data access, policy decisions, promotions, approvals, elevations, config changes, region violations | Separately governed append-only archive with retention lock | Tamper-evident; platform admins have no delete path |

Audit being separately governed is the point. If the people who operate the platform can edit the
audit log, there is no audit log.

---

## 14. Resilience

```mermaid
flowchart TB
  subgraph UKR["UK region"]
    subgraph AZ1["Availability zone A"]
      S1["Serving replicas"]
      P1["Platform services"]
    end
    subgraph AZ2["Availability zone B"]
      S2["Serving replicas"]
      P2["Platform services"]
    end
    subgraph AZ3["Availability zone C"]
      S3["Serving replicas"]
      GPU["GPU capacity - single AZ per job"]
    end
    OBJ["Zone-redundant object storage: snapshots, artefacts, checkpoints"]
    BKP["Immutable in-region backups with object lock"]
  end
  IAC["Git: infrastructure, pipelines, configuration"]
  S1 --- S2
  S2 --- S3
  P1 --- P2
  OBJ --- S1
  OBJ --- GPU
  OBJ --> BKP
  IAC -->|"rebuild from code"| UKR
```

### Failure modes and responses

| Failure | Impact | Response | Objective |
| --- | --- | --- | --- |
| Single AZ loss | Serving replicas reduced; in-flight training jobs in that AZ lost | Serving continues on remaining AZs; jobs resume from checkpoint in another AZ | No SLO breach for serving; ≤ 1 checkpoint interval lost for training |
| Spot preemption | Job interrupted | Automatic resume from checkpoint | Resume < 10 min |
| GPU capacity shortfall | Queue wait grows | Reservations protect interactive; fair-share degrades batch first; queue transparency published | Interactive SLO held; batch SLO relaxed with notification |
| Model quality regression in production | Bad predictions | Canary/drift monitors trigger; automatic rollback to `n-1` | Rollback < 5 min |
| Registry or tracking outage | Cannot promote or record runs; **serving unaffected** | Serving reads no runtime dependency on the registry — artefacts are baked into the deployment | Serving SLO unaffected |
| Catalog/policy engine outage | New dataset reads fail closed | Fail closed by design; existing scoped tokens continue until TTL | Availability traded for safety, deliberately |
| Corruption or accidental deletion of data/artefacts | Loss of lineage or inputs | Restore from immutable in-region backup with object lock | RPO ≤ 24 h for lake, ≤ 1 h for registry metadata |
| **Whole-region loss** | Platform unavailable | **No cross-region failover — the residency constraint forbids it.** Rebuild from code plus in-region backups when the region returns | RTO measured in days. Requires explicit business acceptance — see `R3` and [`05-uk-residency.md`](05-uk-residency.md) |

### Degradation ladder for serving

1. Serve current production version, all replicas.
2. Reduced replica count — autoscaler at floor, latency degraded but within SLO.
3. Roll back to previous model version.
4. Serve a deterministic baseline model or business-rule heuristic.
5. Return an explicit "no prediction available" with a documented consumer behaviour.

Step 5 is a product decision, not a platform one, and it must be agreed per consumer **before**
launch. A consumer that cannot handle "no prediction" has an availability requirement the platform
must be told about.

---

## 15. Deployment and operations

| Area | Approach |
| --- | --- |
| **Everything as code** | Network, org policy, images, quotas, pipelines, endpoint configuration. Production console access is read-only (`NFR-OPS-1`) |
| **Environment promotion** | Same artefact, different config. Sandbox → restricted dev → pre-prod → production. No environment-specific builds |
| **Project onboarding** | Self-service template creating identity, quotas, storage prefixes, workspace profile, repo, pipeline scaffold. Target: usable within one working day (`FR-OP-1`) |
| **Quota administration** | Defaults from `A4`–`A6`; increases require a stated justification and are time-boxed, so temporary needs do not become permanent floors |
| **Access administration** | Dataset access requests routed to the data owner with a decision SLA (§10). Approvals expire and require re-attestation |
| **Image lifecycle** | Base images rebuilt on schedule; users notified of deprecation with a migration window; expired images blocked at admission |
| **Cost operations** | Weekly showback by project split interactive/training/serving; monthly review with FinOps; commitment purchases only against demonstrated steady-state |
| **Model operations** | Each production model has a named owner, a monitoring dashboard, drift alerting, a retraining cadence and a documented decommission path |
| **On-call** | Platform team owns platform availability. Model owners own model quality. This split must be explicit or model quality alerts land on people who cannot act on them |
| **Runbooks** | Queue saturation · GPU shortfall · endpoint SLO breach · drift alert · credential compromise · residency violation · data-access incident. Each exercised in a game day (`FR-OP-3`) |
| **Change management** | Platform changes go through the same CI, canary and rollback discipline as models |

---

## 16. Key trade-offs

### 16.1 The headline trade-off: managed velocity vs portability and control

| | Managed-first (chosen) | Self-hosted on Kubernetes |
| --- | --- | --- |
| Time to M3 | Months | Quarters |
| Platform team needed | ~3 | ~6–8 with GPU/K8s depth |
| GPU scheduling sophistication | Provider's; limited gang scheduling and sharing | Full control — Kueue/Volcano, MIG, time-slicing, topology-aware placement |
| Provider coupling | Significant, at the job and endpoint APIs | Low |
| Utilisation ceiling | Lower — coarse allocation | Higher — sharing and bin-packing |
| Residency control | Depends on per-service attestation (`NFR-RES-2`) | Fully in your hands |

**Chosen: managed-first, with portability confined to named seams.** At 50 data scientists the
scheduling sophistication is not worth a platform team, and the residency constraint is better served
by fewer moving parts. The seams that stay portable:

- Training and serving units are **OCI images** — runnable on any scheduler.
- Tracking uses an **MLflow-compatible API** — self-hostable if the managed option is dropped.
- Data lives in **open table and columnar formats** on object storage — not a proprietary warehouse.
- Artefacts are **content-addressed with detached signatures** — not registry-native metadata.
- Pipelines are **declarative and provider-agnostic where possible**, with provider-specific steps isolated behind a thin adapter.

Revisit trigger: sustained > 40 concurrent GPU jobs, or a provider capability gap that blocks a
required workload. At that point the migration is a scheduler swap, not a rewrite — which is the whole
point of paying the seam tax now.

### 16.2 Other trade-offs made explicitly

| Trade-off | Chosen | Given up | Why |
| --- | --- | --- | --- |
| Notebooks as compute homes vs job submission | Job submission | Convenience of "just run it here" | Reproducibility and GPU cost are both unachievable otherwise |
| Spot vs on-demand for batch | Spot default | Predictable wall-clock time | Largest cost lever; checkpointing in the SDK removes most of the pain |
| Live tables vs immutable snapshots | Snapshots | Storage efficiency, freshness | Reproducibility and GDPR erasure traceability are impossible on live tables |
| Fail-open vs fail-closed policy engine | Fail closed | Availability during policy-engine outage | A data platform that fails open is worse than one that is briefly unavailable |
| Strict promotion gates vs velocity | Strict, automated | Fast path for low-risk models | Automation keeps the cost low; a risk-tiered gate set is the follow-up if velocity suffers |
| Central platform vs per-team autonomy | Central paved roads, self-service consumption | Team-specific tooling | A team of 3 cannot support bespoke stacks; deviation is allowed only outside the data boundary |
| Multi-region DR vs residency | Residency | Regional-outage RTO | Non-negotiable constraint (`CB`); the cost is a days-long RTO that the business must accept |
| Bit-exact vs metric reproducibility | Metric, within tolerance | Bit-exactness by default | GPU determinism costs significant throughput; opt-in flag covers the rare case that needs it |
