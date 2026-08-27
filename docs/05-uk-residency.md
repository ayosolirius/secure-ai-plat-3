# Curveball — customer data and trained models must never leave the UK

> *"Security says customer data and trained models must never leave the UK. What changes?"*

**Short answer:** the architecture does not change. Not one zone, boundary or flow in
[`02-architecture.md`](02-architecture.md) moves. What changes is (a) how residency is *enforced* —
prevention rather than convention, (b) which **provider** is correct, because the resilience story
now depends on UK region topology, and (c) a long list of unglamorous leak paths that are easy to
miss and are where real breaches happen.

The clause that does the most work is **"and trained models"**. That single phrase promotes model
weights from build output to regulated artefact, and it is the part most designs get wrong.

---

## 1. What the constraint actually means

Decompose it before designing to it. These are three different obligations with three different
control sets.

| Obligation | Interpretation | Where enforced |
| --- | --- | --- |
| **Data at rest in the UK** | Every store holding customer data — lake, snapshots, feature store, prediction tables, caches, message queues, **backups**, **logs** — resides in a permitted UK region | Preventive region policy + regional key policy |
| **Data in use in the UK** | Every compute that processes it — notebooks, training jobs, scoring, **CI runners**, **observability collectors** — executes in a permitted UK region | Preventive region policy + no cross-region service calls |
| **Models in the UK** | Trained weights, checkpoints, and any artefact derived from customer data are treated as customer data | Classification decision ([ADR-010](03-decisions.md#adr-010--model-registry-as-the-promotion-boundary)) + registry residency + DLP |

### 1.1 Why model weights count as data

This is the load-bearing decision, so it needs a defence rather than an assertion.

Neural networks memorise training examples. Membership-inference attacks determine whether a
specific record was in the training set; extraction attacks recover verbatim training data from model
outputs; in large models, rare and high-entropy sequences — exactly the shape of account numbers,
addresses and names — are the most reliably extractable. The tighter the model fits its data, the
more it memorises.

Therefore: *"the weights are just numbers, they are not the data"* is not a position that survives
regulatory scrutiny. Treating weights as classified at the level of their training data is the
conservative, defensible reading, and it is what security has effectively asked for by naming models
explicitly.

Consequences that follow immediately:

- A model export is a **data export**, so it goes through the approved export workflow (`FR-DA-8`), not `scp`.
- No pushing fine-tuned weights to a public model hub. Ever. This is a data breach with a friendly UI.
- Model artefacts get the same encryption keys, region policy and DLP treatment as the lake.
- High-risk models get membership-inference testing as part of the robustness gate (`R5`).

### 1.2 The definitional question to send back

*"Never leave the UK"* needs one clarification, and it changes the cost of compliance materially:

| Reading | Implication |
| --- | --- |
| **Strict** — no bytes of customer data or model weights, and no compute over them, outside the UK | The design in this document |
| **Strictest** — additionally, no *metadata* (table names, column names, job names, user identities, resource IDs) outside the UK | Excludes several managed services whose control planes are global. Needs per-service attestation and may force self-hosted alternatives for catalog and CI |
| **Pragmatic** — customer data and models in the UK; provider control-plane metadata may transit as documented | Achievable with the mainstream managed service set |

Recommendation: design for **strict**, document precisely where control-plane metadata goes, and get
that documented position signed off rather than discovered in an audit. Assuming strictest without
being told is how platforms end up self-hosting everything for no stated requirement.

---

## 2. Leakage path enumeration

The value of this section is that it is boring and long. Region-pinning your buckets is the easy 20%;
the paths below are where residency actually fails, and most of them are invisible on an architecture
diagram.

```mermaid
flowchart LR
  subgraph IN["UK boundary - permitted regions only"]
    LAKE["Lake, snapshots, feature store"]
    MODW["Model weights and checkpoints"]
    TELE["Telemetry, logs, traces"]
    BKUP["Backups"]
    RUNR["CI and CD runners"]
    KEYS["CMK and HSM keys"]
    OBSV["Observability stack"]
  end

  subgraph OUT["Outside UK - must be prevented, not merely discouraged"]
    GLOB["Global service endpoints and control planes"]
    SAAS["SaaS CI runners and SaaS observability"]
    HUBS["Public model hubs"]
    SUPP["Vendor support and screen-share access"]
    REPL["Cross-region replication and geo-redundant backup"]
    OFFS["Offshore operators and contractors"]
    LLMA["Third-party hosted model APIs"]
    TICK["Ticketing systems and email"]
  end

  IN -.->|"denied: org policy, key policy, DLP, contract"| OUT
```

| # | Leak path | Why it is easy to miss | Control |
| --- | --- | --- | --- |
| 1 | Object storage **cross-region replication** | A one-line convenience setting; often enabled by a "durability" best-practice template | Preventive policy denies replication configuration; bucket policy denies out-of-org principals |
| 2 | **Geo-redundant backup** defaults | Some backup and storage tiers default to paired-region redundancy that may sit outside the UK | Explicitly select zone-redundant or locally-redundant in-region; assert in policy; verify in the conformance report |
| 3 | **SaaS-hosted CI runners** | Hosted runners execute wherever the vendor runs them. If a pipeline step touches data or weights, that data has left | Self-hosted runners inside the UK network ([`04-cloud-mapping.md` §8](04-cloud-mapping.md#8-cicd-and-promotion)) |
| 4 | **SaaS observability and APM** | Logs and traces routinely carry sample payloads, feature values and identifiers | In-region telemetry stack; PII scrubbing at the collector (`FR-OB-1`) |
| 5 | **Global service control planes** | Some services expose global endpoints or store metadata regionally-but-not-where-you-think | Per-service residency attestation before adoption (`NFR-RES-2`); prefer regional endpoints |
| 6 | **Vendor support access** | A support engineer in another timezone reading logs or joining a screen share is a transfer | Contractual UK-only support tier where available; approval-gated, session-recorded, time-boxed access; no data in tickets |
| 7 | **Ticketing, email, chat** | The most common real-world path: a stack trace with customer rows pasted into a ticket in a US-hosted SaaS | DLP on outbound integrations; incident process forbids data in tickets; templates provide IDs, not payloads |
| 8 | **Public model hubs** | `push_to_hub()` is one line, and the artefact is classified data (§1.1) | No egress route; registry is the only artefact sink; DLP on model file types and sizes |
| 9 | **Third-party hosted model APIs** | Sending prompts containing customer data to an API hosted outside the UK is a transfer, even if nothing is stored | Excluded from v1 (`Q6`); if required, UK-hosted inference only, self-hosted in region |
| 10 | **Developer laptops** | `pandas.to_csv()` then a personal cloud sync client | No egress from workspaces; laptops never hold data because they never have a path to it; workspace is the only interface |
| 11 | **Encryption key location** | Data in the UK, key in a global or out-of-region key store | CMK in region with key policy denying out-of-region use (`FR-SE-4`) |
| 12 | **DNS and CDN logs** | Query logs and edge logs can carry identifiers and land in aggregated global stores | In-region logging destinations; no CDN in front of anything carrying customer data |
| 13 | **Offshore operators** | Follow-the-sun SRE or offshore contractors administering the platform | Platform roles carry no data entitlement by design ([ADR-002](03-decisions.md#adr-002--isolation-boundaries)); data-touching roles restricted to UK-resident, UK-located personnel |
| 14 | **Model telemetry and feedback loops** | Prediction logs shipped to a vendor for monitoring or evaluation | Drift monitoring runs in region on in-region samples (`FR-IN-3`) |
| 15 | **Disaster recovery** | The single largest one: standard DR means a second region, and the nearest one is not in the UK | See §4 |

Paths 6, 7 and 13 are *people* problems with contractual and process controls. They are listed here
because a residency programme that only addresses technology will fail an audit on exactly these
three.

---

## 3. Architectural deltas

| Area | Without the constraint | With UK-only | Cost of the delta |
| --- | --- | --- | --- |
| **Region strategy** | Multi-region for resilience and latency | Single UK region (AWS/GCP) or UK-pair (Azure) | Loss of cross-region failover — the dominant cost |
| **Enforcement** | Region chosen per resource by convention | Preventive org-level policy at the root, no team override, plus regional key policy | Small build cost, high assurance |
| **DR** | Cross-region replication and failover | Multi-AZ + immutable in-region backup + rebuild-from-code, **or** Azure `uksouth`→`ukwest` | Regional RTO in days, or a provider change ([ADR-015](03-decisions.md#adr-015--resilience-without-leaving-the-uk)) |
| **Provider choice** | Any; decided on ML capability | Decided partly on UK region topology | Azure becomes materially more attractive ([§4](#4-the-dr-problem-and-the-provider-consequence)) |
| **Model registry** | Any convenient registry, possibly vendor-hosted | In-region storage, same key policy and DLP as the lake, weights classified as data | Excludes vendor-hosted registries outside the UK |
| **CI/CD** | SaaS-hosted runners | Self-hosted runners inside the UK network | Runner fleet to operate and patch |
| **Observability** | SaaS APM | In-region stack, scrubbing at the collector | Loss of best-in-class SaaS tooling; more operational surface |
| **External models** | `from_pretrained()` from a public hub | Quarantined ingestion, scan, licence check, registry entry, then digest-addressed | Latency on new model adoption; a fast path is required (`R10`) |
| **Foundation-model APIs** | Call a hosted API | Excluded unless UK-hosted; self-host in region if needed | Materially constrains any GenAI roadmap (`Q6`) |
| **GPU capacity** | Choose the region with capacity | Take what the UK region has | Reservations become mandatory; older GPU generations must be supported (`R2`, `A10`) |
| **Support model** | Standard vendor support | UK-only support access where available; approval-gated, recorded sessions | Possible support-tier cost; slower escalation |
| **Service adoption** | Adopt on capability | Adopt on capability **and** a documented residency position | Standing gate on the platform roadmap |
| **Evidence** | Periodic attestation | Continuous conformance reporting, exportable (`FR-OB-4`) | Ongoing engineering, but it also removes audit-prep effort |

### What does *not* change

Worth saying out loud in the playback, because it is the sign the design was right to begin with:

- The six zones and their trust boundaries.
- The data access boundary — catalog, policy engine, snapshots, scoped credentials.
- The compute model — thin notebooks, containerised jobs, ephemeral GPU.
- The reproducibility contract.
- The promotion pipeline and its gates.
- The inference pattern selection rule.
- The identity model.

A well-drawn boundary is indifferent to where the boundary is. Residency tightened *where* the
boundary sits and *how hard* it is enforced, not *what* it separates. If the curveball had forced a
redesign, that would have been evidence the original boundaries were drawn around products rather
than around trust.

---

## 4. The DR problem, and the provider consequence

This is the one place the curveball has a genuinely expensive consequence.

Standard resilience practice for a platform of this criticality is cross-region replication with
failover. `CB` forbids it for anything holding customer data or model weights. And:

| Provider | UK regions | Cross-region DR inside the UK |
| --- | --- | --- |
| AWS | `eu-west-2` only | **Not possible** |
| Azure | `uksouth` + `ukwest` (paired) | **Possible** |
| GCP | `europe-west2` only | **Not possible** |

So the residency constraint turns "which cloud has the best ML services?" into "which cloud can
recover from a regional outage without breaking the law?" — and that has a different answer.

### Options

| Option | RTO for regional loss | Cost | Verdict |
| --- | --- | --- | --- |
| Multi-AZ + immutable in-region backup + rebuild-from-code (AWS/GCP single region) | **Days** | Low | Viable **only** with explicit, documented business acceptance |
| Azure `uksouth` primary, `ukwest` DR | Hours | Medium; provider change; `ukwest` is a thinner region with less GPU capacity | The only in-country cross-region option |
| Cross-provider DR within the UK | Hours | ~2× platform cost, two operational models | Disproportionate at 50 users |
| Accept EU failover, seek a derogation | Hours | Low technically | **Do not.** Requires overturning the stated security requirement; not the platform's call to assume |

### Recommendation

Present the trade-off, do not silently pick. The honest framing for the business is:

> A regional outage means the ML platform is unavailable for days, and training and deployment stop.
> Serving of already-deployed models also stops. If that is unacceptable, the answer is Azure with
> `ukwest` as a recovery target, and the cost is a provider change plus a thinner secondary region
> with less GPU capacity — meaning recovered capability will be degraded, not equivalent.

Two details that are usually glossed over and should not be:

1. **`ukwest` is not a peer of `uksouth`.** It has a narrower service catalogue and materially less GPU capacity. Recovery there restores serving and governance, and probably not full training throughput. Validate this with the provider before promising it.
2. **An untested restore is not a backup.** Rebuild-from-code must be exercised on a schedule, or the days-long RTO is a guess rather than an objective.

---

## 5. Residual risks under residency

| Risk | Why it persists | Position |
| --- | --- | --- |
| Provider control-plane metadata may transit outside the UK | Inherent to managed services | Document the position per service; get it signed off (§1.2). Self-hosting the affected components is the alternative, at real cost |
| GPU capacity in the UK is thinner than primary regions | Provider capacity allocation is not ours to change | Reservations for baseline, fair-share queue, support older GPU generations, publish queue transparency (`R2`) |
| Regional-outage RTO measured in days (if AWS/GCP) | No lawful in-country failover target | Explicit business risk acceptance, recorded, reviewed annually |
| Vendor support may require out-of-UK access during a severe incident | Follow-the-sun support models | Pre-agreed break-glass with named UK approvers, session recording, and a data-minimised diagnostic bundle prepared in advance |
| Model extraction from a deployed endpoint | Inference APIs leak information about training data | Rate limiting, output granularity limits, monitoring for extraction patterns, membership-inference testing on high-risk models |
| GenAI capability gap | UK-hosted frontier model options are limited | Explicitly out of scope for v1 (`Q6`). Revisit with a self-hosted in-region option if the requirement becomes real |

---

## 6. Evidence and audit

Residency is a claim that must be provable on demand, not a configuration that was correct once.

| Evidence | Produced by | Cadence |
| --- | --- | --- |
| Region conformance report — every resource holding classified artefacts, with its region | Continuous conformance check (`FR-OB-4`) | Continuous; exportable snapshot |
| Denied out-of-region attempts | Org policy denial logs → audit archive | Continuous |
| Per-service residency attestation register | Platform team, at service adoption | On adoption; reviewed annually |
| Data access log per dataset — principal, purpose, columns, snapshot | Policy engine → audit archive (`FR-DA-7`) | Continuous |
| Model lineage and approvals per production version | Registry (`FR-MR-2`) | Per version |
| Export register — every approved data or model export with approvers and DLP result | Export workflow (`FR-DA-8`) | Per export |
| Key policy review — CMK regional restrictions | Security | Quarterly |
| Restore test result | Platform team | Per schedule (§4) |
| Privileged and break-glass access sessions | Elevation service (`FR-SE-6`) | Continuous |

The acceptance criterion that proves the whole thing works is
[PRD §11.10](01-prd.md#11-acceptance-criteria-demonstrable): an attempt to create storage or run a
job outside the permitted UK region is **denied by policy**, and the denial appears in the audit log.
Not detected. Not alerted. **Denied.** For residency, a detective control is an incident report, and
by the time it fires the data has already left.

---

## 7. Two-minute playback script

1. **The architecture does not change.** Same six zones, same boundaries, same flows. That is the point — the boundaries were drawn around trust, not around products.
2. **Enforcement changes from convention to prevention.** Org-level policy denies out-of-region creation, with no team override, layered with regional key policy so an escaped copy is unreadable ciphertext.
3. **"And trained models" is the interesting clause.** Weights memorise training data, so they are classified as data. A model export is a data export. No public hub pushes. Same keys, same DLP, same region.
4. **The leak paths that matter are the unglamorous ones:** cross-region replication defaults, geo-redundant backups, SaaS CI runners, SaaS observability, vendor support access, and a stack trace pasted into a ticket.
5. **The expensive consequence is DR.** No lawful cross-region failover. AWS and GCP have one UK region each; Azure has two. So the residency constraint changes the *provider* decision, not the design — and the business has to accept either a days-long regional RTO or a move to Azure with a thinner secondary region.
6. **Prove it continuously.** A residency dashboard plus denial logs, exportable as audit evidence. Detection alone is not a control here.
