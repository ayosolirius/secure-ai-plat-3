# Questions about the choices

Three different question sets, for three different moments:

| Set | When | Purpose |
| --- | --- | --- |
| [§1 Decision inputs](#1-decision-inputs--ask-before-you-design) | Before design | Answers that **move boxes on the diagram**. Asking these late means rework |
| [§2 Challenge questions](#2-challenge-questions--what-a-reviewer-will-ask) | In the playback | What a reviewer will attack, our answer, and the honest weak spot |
| [§3 Adoption due diligence](#3-adoption-due-diligence--ask-before-using-any-service) | Per service | Gate every managed service and vendor must pass |

Plus [§4 the five questions we cannot currently answer well](#4-the-five-questions-we-cannot-answer-well-yet) — stated
up front, because a design review that discovers your soft spots for you goes worse than one where
you name them.

---

## 1. Decision inputs — ask before you design

Ranked by architectural leverage: how much of the design changes if the answer flips.

| ID | Question | If the answer is X, the design changes how | Leverage |
| --- | --- | --- | --- |
| `DI-1` | **Is there already a governed data platform** — Databricks, Snowflake, an existing lakehouse with a catalog? | Its native governance layer (Unity Catalog, Snowflake masking policies) replaces [ADR-005](03-decisions.md#adr-005--data-access-boundary)'s policy engine. Building a second one beside it is the worst outcome | **Highest** — rewrites the data zone |
| `DI-2` | **What regional RTO will the business sign for?** Days, or hours? | Days → AWS `eu-west-2`. Hours → Azure `uksouth`+`ukwest`, because it is the only in-UK cross-region option ([ADR-001](03-decisions.md#adr-001--cloud-provider-and-region)) | **Highest** — decides the provider |
| `DI-3` | **Does a funded Kubernetes platform team already exist?** | Yes → Kubernetes with Kueue for training and serving. No → managed batch ([ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes)) | High — decides the compute substrate |
| `DI-4` | **Do named data owners exist per domain, with authority to approve access?** | If no, the entire access model has no decision-maker and the platform stalls at first request. Creating the stewardship function becomes a prerequisite, not a nice-to-have | High — the design assumes this role exists |
| `DI-5` | **Are the models customer-facing, or internal decision support?** | Customer-facing → full model-risk governance, bias gates, explainability, regulatory evidence. Internal → risk-tiered gates, much lighter | High — sizes the promotion gates |
| `DI-6` | **Does "never leave the UK" include provider control-plane metadata?** | Strictest reading excludes several managed services and may force self-hosted catalog and CI ([residency §1.2](05-uk-residency.md#12-the-definitional-question-to-send-back)) | High — decides which services are adoptable |
| `DI-7` | **Where does customer data live *today*?** Laptops, personal cloud storage, shadow databases? | Determines whether M1 needs a data amnesty and migration programme alongside the platform. Building a clean platform beside an uncontrolled estate improves nothing | High — decides whether this is a platform or a remediation |
| `DI-8` | **Is GenAI / LLM fine-tuning in scope?** | Changes GPU sizing by an order of magnitude, adds external weight ingestion, and collides with residency for hosted model APIs | Medium-high — resizes capacity |
| `DI-9` | **What is the retraining cadence per production model?** | Drives approval throughput. See [`GAP-1`](#4-the-five-questions-we-cannot-answer-well-yet) — this is where the governance model strains | Medium-high — sizes the gate process |
| `DI-10` | **What regulatory regime applies** beyond UK GDPR — FCA, PRA, sector-specific? | Sets retention, evidence format, model risk documentation depth, and whether an independent validation function is required | Medium — sizes the compliance surface |
| `DI-11` | **What is the annual budget envelope?** | Decides reservation-vs-spot mix and default quotas. Without it, quotas are guesses (`A4`–`A6`) | Medium — sizes the cost controls |
| `DI-12` | **Is on-prem or UK-sovereign GPU burst permitted?** | Opens or closes the main mitigation for UK GPU scarcity (`R2`) | Medium — affects capacity strategy |
| `DI-13` | **Which IdP, and is device posture signal available?** | Without posture, `FR-WS-1` degrades to SSO + MFA only, and an unmanaged laptop can reach a workspace | Low-medium — affects one control |
| `DI-14` | **Can the platform team be denied data access in practice**, given they must debug data pipelines? | If not, the persona separation in [PRD §4](01-prd.md#4-personas) is fiction and needs a synthetic-reproduction path plus recorded break-glass | Low-medium — affects operating model |

**How to use this:** `DI-1`, `DI-2`, `DI-3` are answerable in one conversation each and between them
determine the data zone, the provider and the compute substrate. Ask those three first. Everything
else can proceed with a documented default.

---

## 2. Challenge questions — what a reviewer will ask

Each block: the question, the answer, and **the honest weak spot** — because every answer has one, and
pretending otherwise is what loses a review.

### On the compute model ([ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-1` | You have just told 50 data scientists their notebook cannot have a GPU. What happens on day one? | Interactive GPU exists but is time-boxed and quota-checked, and "submit as job" is one click that packages code SHA, image digest and snapshot automatically | **If submit-as-job takes more than ~2 minutes to first log line, people will demand notebook GPUs and win.** Job-start latency is a product requirement, not an implementation detail |
| `CQ-2` | Managed batch gives you no gang scheduling. What happens when someone needs 32 GPUs across 4 nodes? | [ADR-004a](03-decisions.md#adr-004a--kubernetes-adoption-trigger) names that as an explicit re-open trigger; jobs are already OCI containers so it is a scheduler swap | Multi-node is `A5`'s 5% tail — **an unvalidated estimate.** If it is really 25%, the decision was wrong on day one |
| `CQ-3` | What is your lock-in exposure, quantified? | Confined to job submission and endpoint APIs. OCI images, MLflow API, open table formats and detached signatures stay portable | We have not costed the migration. "Bounded" is asserted, not measured |
| `CQ-4` | Why not just give everyone a big EC2 box and get out of the way? | It fails `C3`, `C5` and `C1` simultaneously — idle GPUs, no declared inputs, uncontrolled bulk data reads | Honest answer: it would be faster to deliver and users would prefer it. We are trading their convenience for the constraints we were given |

### On the data boundary ([ADR-005](03-decisions.md#adr-005--data-access-boundary))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-5` | **Can anyone read the underlying files behind a governed table?** | No — raw object access is denied to human principals; reads go through the policy engine, which returns a masked projection | **This is the question that breaks most designs.** It is only true if *every* access path is mediated. If a user can point Spark at the Parquet prefix directly, masking is theatre. Must be proven per engine, not assumed |
| `CQ-6` | A customer exercises their right to erasure. What happens to the 12 models trained on their data? | Snapshots make the blast radius *knowable* — you can enumerate exactly which snapshots and models are affected | **We know which models are affected; we have no policy for what to do about them.** Retrain, quarantine, or accept? See [`GAP-2`](#4-the-five-questions-we-cannot-answer-well-yet) |
| `CQ-7` | Purpose binding sounds good. Who actually sets the purpose, and what stops a user asserting the wrong one? | Purpose is asserted at read time against the project the session is scoped to, and recorded in the audit log | A determined user can assert a plausible purpose. This is a **detective** control backed by audit, not a preventive one. We should say so rather than overclaim |
| `CQ-8` | Snapshot storage at 200 TB with a 7-year retention — what does that cost? | Copy-on-write table formats make a snapshot metadata plus deltas, not a full copy; retention is tied to model lifetime | Not modelled against a real rate card. `A7` is an assumption |
| `CQ-9` | Your policy engine fails closed. So a policy-engine outage stops all 50 data scientists working? | Yes, deliberately. Existing scoped tokens survive to TTL, so the blast radius is bounded to *new* reads | A real availability cost we chose. If the engine is not ≥99.9%, this is the wrong trade |

### On egress and the supply chain ([ADR-003](03-decisions.md#adr-003--network-topology), [ADR-006](03-decisions.md#adr-006--restricted-egress-with-an-internal-supply-chain))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-10` | It is 4pm before a deadline and the package a scientist needs is not in the mirror. What happens? | Fast-path request with a published SLA; the mirror proxies upstream so most packages resolve on first request | **If the fast path is a ticket queue, this control fails.** The SLA is the single most load-bearing operational commitment in the design (`R10`) |
| `CQ-11` | Your one egress path has TLS inspection. Who can decrypt it, and where do those logs go? | Platform supply chain and the approved export workflow only; logs to the in-region archive | TLS inspection is itself a data-access capability. It needs the same access controls as the data — we have not specified who holds that |
| `CQ-12` | Someone needs a model that only exists as a pickle on a public hub. Now what? | Quarantined ingestion enclave, malware and deserialisation scan, licence check, provenance record, then digest-addressed in the registry | Adds real latency to adopting new models. In a fast-moving field that is a genuine research cost |
| `CQ-13` | Absence of a route is stronger than a firewall rule. But how do you patch anything? | Patching flows through the image factory and mirror, which are the only things with sanctioned egress | A compromised image factory is a supply-chain compromise of everything. It is the highest-value target in the platform and needs commensurate controls |

### On reproducibility ([ADR-007](03-decisions.md#adr-007--reproducibility-contract))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-14` | You promise metric reproducibility "within tolerance". **What tolerance?** | Documented per model family, with a bit-exact opt-in flag for models that need it | **The tolerance is currently undefined.** See [`GAP-3`](#4-the-five-questions-we-cannot-answer-well-yet). An undefined tolerance is an unenforceable promise |
| `CQ-15` | Retention deletes a snapshot after 7 years but the model is still in production. Then what? | Snapshot retention is tied to the lifetime of models trained on it, not a fixed clock | Coupling retention to model lifecycle is stated but not designed. Q9 is open |
| `CQ-16` | Admission control rejects incomplete jobs. Does that not just teach people to fill fields with junk? | Fields are captured automatically by the SDK from the actual execution context, not typed by the user | If someone bypasses the SDK, they get rejected — but a determined user could stub it. The control assumes the SDK is the only sanctioned entrypoint |

### On cost and GPUs ([ADR-008](03-decisions.md#adr-008--gpu-scheduling-and-cost-control))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-17` | Spot by default. **What is the preemption rate in `eu-west-2` for the GPU families you need?** | Unknown — must be measured before committing to the cost model | `A6` (≥70% interruption-tolerant) and `A10` (UK GPU scarcity) are both **unvalidated assumptions that the cost case rests on** |
| `CQ-18` | For a 20-minute job, does checkpoint overhead plus restart cost more than just paying on-demand? | Probably yes. Spot should be the default *above* a duration threshold, not universally | **The ADR says "spot default for batch" without a duration threshold — that is too blunt.** Worth correcting |
| `CQ-19` | You block new GPU submissions at 100% of budget. Who overrides that, and what stops the override becoming routine? | Budget owner only, recorded, time-boxed | If overrides are frequent, the control is decorative. Override rate should be a monitored metric, and currently is not |
| `CQ-20` | GPU utilisation target of 60% — measured how, and what happens if a team consistently misses it? | Utilisation while allocated, surfaced next to the resource request form so the next request self-corrects | There is no consequence for chronic over-requesting beyond visibility. That may be enough; it may not |

### On promotion and governance ([ADR-010](03-decisions.md#adr-010--model-registry-as-the-promotion-boundary), [ADR-011](03-decisions.md#adr-011--gated-promotion-pipeline))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-21` | Two-person approval for 10–30 models a year is fine. But at 1–4 retrains per month per model that is **100+ approvals a year for two named people.** Do they read them? | Gates are automated; the human decision is on the gate evidence, not a re-derivation | **This is the sharpest criticism of the design.** The approval model does not obviously scale with retraining cadence. See [`GAP-1`](#4-the-five-questions-we-cannot-answer-well-yet) |
| `CQ-22` | What is your target gate failure rate? | Non-zero. A rate of zero means thresholds are set below what the models actually do and the gates are decorative (`R6`) | Good answer, but we have not set the target number or who reviews it |
| `CQ-23` | Who holds the artefact signing key, and could CI be coerced into signing a bad artefact? | Signing happens in the pipeline under a workload identity; verification at deploy | **A compromised pipeline can sign anything.** Signing proves provenance from CI, not correctness. We should say that plainly rather than imply signatures mean trustworthiness |
| `CQ-24` | You classify model weights as data. Does that mean a model can never be shared with a partner? | It goes through the approved export workflow — two-person approval, DLP, audit record | Correct but slow. If partner model sharing is a business requirement, this needs its own designed path, not an exception process |
| `CQ-25` | Auto-rollback on SLO breach. What if the *new* model is correct and the old one was wrong? | Rollback is a safety default; a deliberate re-promotion is a pipeline run | Rollback optimises for availability over model quality. For some models that is the wrong default and should be per-model configurable |

### On residency and resilience ([ADR-014](03-decisions.md#adr-014--uk-data-residency-enforcement), [ADR-015](03-decisions.md#adr-015--resilience-without-leaving-the-uk))

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-26` | **Has the business actually signed the days-long regional RTO?** | Not yet. It is recorded as `R3` requiring explicit acceptance, with a pre-analysed escalation to Azure | Until signed, this is the largest unresolved risk in the design and should be stated as such in every playback |
| `CQ-27` | When did you last test restore from the immutable backup? | Restore testing is on a schedule (`FR-OP-3` game days) | An untested restore is not a backup. Until the first test runs, the RTO is a guess |
| `CQ-28` | Your CI runners are in-region. Where does the source code live, and what is in the workflow logs? | Runners execute in-region; artefacts and data never transit the SaaS control plane | **Workflow logs are an under-examined leak path.** A stack trace with sample rows in a SaaS-hosted log is a transfer. Needs explicit log scrubbing at the runner |
| `CQ-29` | Why is treating model weights as classified data defensible rather than paranoid? | Membership-inference and extraction attacks recover training examples; high-entropy sequences — account numbers, addresses — are the most extractable | Defensible, and it materially constrains the GenAI roadmap. Worth being explicit that this is a cost we chose |
| `CQ-30` | Everything is in one region, one provider. What is your concentration risk position? | Accepted deliberately; cross-provider DR was rejected as disproportionate at 50 users | If the business classifies this platform as critical infrastructure, that rejection needs revisiting |

### Cross-cutting

| # | Question | Answer | Weak spot |
| --- | --- | --- | --- |
| `CQ-31` | **What is the single most likely reason this fails?** | Adoption (`R1`). If the platform is slower than a laptop, users route around it and every control becomes fiction | Correct diagnosis; the mitigations are mostly SLOs, which are commitments rather than mechanisms |
| `CQ-32` | Describe a data scientist's Monday morning on this platform. | SSO, session resumes with home volume intact, read a masked curated dataset with no credential, iterate on a sample, click submit-as-job, compare runs in tracking | The honest test. If any step in that sentence takes more than a few minutes, `CQ-31` happens |
| `CQ-33` | What did you deliberately **not** build? | Automated retrain-to-production, cross-region DR, hosted foundation-model access, on-prem burst, general-purpose PaaS ([PRD §3](01-prd.md#3-goals-and-non-goals)) | Good discipline. The GenAI exclusion is the one most likely to be overturned by the business within a year |
| `CQ-34` | Three platform engineers for all of this. Realistic? | Only because scheduling and serving are managed. It is the direct justification for [ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes) | Three is tight for the mirror, image factory, tracking service, quota service and on-call. Probably the most optimistic number in the pack |
| `CQ-35` | What does this cost per month, and what is the cost per model shipped? | Not modelled — cost drivers and levers are documented, absolute figures are not | A reviewer will ask. Better to arrive with a rate-card-based range than to be caught without one |

---

## 3. Adoption due diligence — ask before using any service

Every managed service and vendor passes this gate before adoption (`NFR-RES-2`). Standing checklist,
not a one-off review.

| # | Question | Fails if |
| --- | --- | --- |
| `AQ-1` | Where is **customer data** processed and stored for this service? | Anywhere outside the permitted UK region |
| `AQ-2` | Where is **metadata** stored — resource names, table and column names, job names, user identities? | Outside the UK, if the strict reading of `DI-6` applies |
| `AQ-3` | Can **vendor support** access data, logs or a screen share, and from where? | Support requires access from outside the UK with no approval gate |
| `AQ-4` | Does the service default to **paired-region or geo-redundant** storage, and can that be disabled? | Geo-redundancy cannot be turned off, or the paired region is outside the UK |
| `AQ-5` | Can the service be reached **only over a private endpoint**? | A public endpoint is mandatory |
| `AQ-6` | Does it support **customer-managed keys** with a key policy restricting region of use? | Provider-managed keys only |
| `AQ-7` | Does it authenticate with **federated workload identity**, or does it require a static credential? | Static credential only — becomes a recorded exception with an owner and rotation |
| `AQ-8` | Does it emit an **audit trail** of access, to a destination we control? | No audit, or audit only inside the vendor's own console |
| `AQ-9` | Are the artefacts it produces **content-addressed and portable**, or proprietary? | Proprietary format with no export path |
| `AQ-10` | What is the **exit cost** — how do we get our data and history out, and has anyone done it? | No documented export, or export loses history |

---

## 4. The five questions we cannot answer well yet

Naming these is the point. Each has an owner and a resolution path.

| ID | Gap | Why it matters | Resolution |
| --- | --- | --- | --- |
| `GAP-1` | **Approval throughput does not obviously scale with retraining cadence** (`CQ-21`). Two named approvers versus 100+ candidate versions a year | The gate either becomes a rubber stamp — which is worse than no gate, because it manufactures false assurance — or it becomes the bottleneck that drives shadow deployment | Design a **risk-tiered gate set**: full two-person approval for a new model or a changed data distribution; automated promotion for a retrain that passes identical gates with a statistically unchanged input distribution and no code change. Requires `DI-5` and `DI-9` answered first |
| `GAP-2` | **No policy for models trained on erased data** (`CQ-6`). We can identify them; we cannot say what to do about them | A regulator will ask. "We know but have no policy" is a worse answer than "we cannot tell" | Write an erasure-impact policy: thresholds for retrain versus quarantine versus documented risk acceptance, per model risk tier. Needs legal input, not just engineering |
| `GAP-3` | **Reproducibility tolerance is undefined** (`CQ-14`). "Within tolerance" with no number is unenforceable | It is a promotion gate. An unmeasurable gate cannot fail, which makes it decorative | Set per-model-family tolerance as part of the eval suite definition; the model owner proposes, governance signs off |
| `GAP-4` | **Spot-versus-on-demand has no duration threshold** (`CQ-18`), and preemption rates in `eu-west-2` are unmeasured (`CQ-17`) | The entire GPU cost case rests on assumption `A6`. If preemption is frequent or jobs are short, spot is net-negative | Measure preemption rate and checkpoint overhead over one month of real jobs, then set a duration threshold in the default policy. Until then, treat cost projections as unvalidated |
| `GAP-5` | **The days-long regional RTO is not signed** (`CQ-26`), and restore has never been tested (`CQ-27`) | It is the largest single risk in the design, and it is a business decision the platform cannot make | Put the trade-off to the business with both options priced ([ADR-001](03-decisions.md#adr-001--cloud-provider-and-region)); schedule the first restore test in M0 rather than M4 |

Two of these — `GAP-1` and `GAP-5` — should be raised in the first five minutes of any stakeholder
conversation, because both need a decision from someone who is not on the platform team.
