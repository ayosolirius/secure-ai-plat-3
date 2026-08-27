# Team 3 — Secure AI / ML Development Platform

Design response for the 45-minute architecture workshop.

**Design goal:** 50 data scientists need notebooks, controlled dataset access, GPU training and
approved model deployment.

**Curveball:** customer data and trained models must never leave the UK.

The brief says *"every component needs a reason"* — so this pack is capability-first. Every box in
the architecture traces back to a numbered requirement, and every requirement traces to a decision
record that states the options considered and what we gave up.

## Documents

| Doc | Purpose |
| --- | --- |
| [`docs/01-prd.md`](docs/01-prd.md) | Product requirements: personas, scope, FR/NFR register, SLOs, sizing, traceability matrix |
| [`docs/02-architecture.md`](docs/02-architecture.md) | Architecture, diagrams, data flows, security model, resilience, operations, trade-offs |
| [`docs/03-decisions.md`](docs/03-decisions.md) | ADR log — the "reason" for each component |
| [`docs/04-cloud-mapping.md`](docs/04-cloud-mapping.md) | Capability → AWS / Azure / GCP mapping, and which provider wins under UK-only |
| [`docs/05-uk-residency.md`](docs/05-uk-residency.md) | Curveball analysis: leakage paths, architectural deltas, residual risk |
| [`docs/06-questions.md`](docs/06-questions.md) | Questions about the choices: decision inputs, challenge questions with honest weak spots, adoption due diligence, known gaps |
| [`diagram-src/build.py`](diagram-src/build.py) | Diagram source — every architecture diagram is generated, not drawn |

## Diagrams

Architecture diagrams are generated from [`diagram-src/build.py`](diagram-src/build.py) with
[mingrammer/diagrams](https://diagrams.mingrammer.com/) over Graphviz, so they are version
controlled, diffable and regenerable rather than hand-drawn screenshots that rot.

```sh
brew install graphviz
make diagrams          # writes docs/img/*.png and *.svg
```

| Diagram | Shows | Used in |
| --- | --- | --- |
| [`01-logical-platform`](docs/img/01-logical-platform.png) | Six trust zones and every permitted path between them | Arch §2 |
| [`02-account-topology`](docs/img/02-account-topology.png) | Account isolation and the promotion boundary | Arch §3 |
| [`03-network`](docs/img/03-network.png) | Private-only connectivity, no egress route, internal supply chain | Arch §4 |
| [`04-data-access-flow`](docs/img/04-data-access-flow.png) | Numbered dataset read: purpose binding, masking, scoped token, audit | Arch §5.1 |
| [`05-training-flow`](docs/img/05-training-flow.png) | Reproducibility contract, ephemeral GPU, spot + checkpoints, budget enforcement | Arch §6.3 |
| [`06a-promotion-gates`](docs/img/06a-promotion-gates.png) | Candidate → approved version, gates failing closed | Arch §10 |
| [`06b-rollout`](docs/img/06b-rollout.png) | Approved version → traffic, canary and auto-rollback | Arch §10 |
| [`07-inference`](docs/img/07-inference.png) | Batch, stream and online lanes with drift feedback | Arch §11 |
| [`08-resilience`](docs/img/08-resilience.png) | Multi-AZ inside one UK region, rebuild-from-code | Arch §14 |
| [`09-uk-residency`](docs/img/09-uk-residency.png) | Enforced leak paths across the UK boundary | Curveball §2 |

Edge colour is meaningful in all of them: **red** carries classified data, **green** carries an
approved artefact, **grey dotted** is a policy/identity/telemetry/cost signal rather than a payload,
**crimson dashed** is a path that is *prevented*, not discouraged.

Two diagrams remain Mermaid, deliberately: the GPU admission tree (Arch §6.3) and the inference
selection rule (Arch §11) are branching decision logic with predicates, which `diagrams` has no
notation for. Topology is drawn with `diagrams`; decision logic is drawn with Mermaid.

## The ten decisions that define this platform

| # | Decision | One-line reason | ADR |
| --- | --- | --- | --- |
| 1 | **Notebooks are thin clients, not compute homes** | Interactive exploration on cheap CPU; all real training goes to containerised jobs, so GPU spend is bounded and runs are reproducible | [ADR-004](docs/03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes) |
| 2 | **The training job — not the notebook — is the unit of work** | A job carries code SHA + image digest + dataset snapshot + params, which is exactly the reproducibility contract | [ADR-007](docs/03-decisions.md#adr-007--reproducibility-contract) |
| 3 | **Managed batch for training, managed endpoints for serving; Kubernetes only if already owned** | 50 data scientists does not fund a GPU Kubernetes platform team | [ADR-004](docs/03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes) |
| 4 | **Datasets are immutable versioned snapshots behind a catalog and policy engine** | Row/column policy is enforced once, centrally, and every read is attributable to a snapshot ID | [ADR-005](docs/03-decisions.md#adr-005--data-access-boundary) |
| 5 | **Zero direct internet egress; packages and base images come from an internal mirror** | "Restricted internet" fails in practice unless you replace the internet with something usable | [ADR-006](docs/03-decisions.md#adr-006--restricted-egress-with-an-internal-supply-chain) |
| 6 | **GPUs are ephemeral, queued, quota'd and auto-terminated; spot by default for checkpointed jobs** | "GPU only when needed" is a scheduler and budget problem, not a policy document | [ADR-008](docs/03-decisions.md#adr-008--gpu-scheduling-and-cost-control) |
| 7 | **The model registry is the promotion boundary** | Nothing reaches production that is not a signed registry version with lineage and approvals attached | [ADR-010](docs/03-decisions.md#adr-010--model-registry-as-the-promotion-boundary) |
| 8 | **Promotion is a gated pipeline with two-person approval and auto-rollback** | Approval must be an artefact you can audit, not a Slack message | [ADR-011](docs/03-decisions.md#adr-011--gated-promotion-pipeline) |
| 9 | **No long-lived credentials anywhere; workload identity federation only** | The only reliable way to guarantee "no secrets in code/notebooks" is for there to be no secret to paste | [ADR-012](docs/03-decisions.md#adr-012--identity-and-secrets) |
| 10 | **Batch scoring is the default inference pattern; online endpoints require a stated latency SLO** | Most models do not need a 24/7 GPU endpoint, and the ones that do should have to justify it | [ADR-013](docs/03-decisions.md#adr-013--inference-pattern-selection) |

Provider decision: **AWS `eu-west-2` (London)** as the reference implementation, with a documented
escalation to **Azure UK South + UK West** if the business rejects a single-UK-region RTO
([ADR-001](docs/03-decisions.md#adr-001--cloud-provider-and-region)). The architecture is written
against capabilities, so the pivot is a mapping exercise, not a redesign.

## 45-minute playback running order

| Time | Segment | Lead artefact |
| --- | --- | --- |
| 0–4 min | **Framing** — who the users are, the seven constraints, what "done" means | [PRD §2, §6](docs/01-prd.md) |
| 4–14 min | **Architecture** — planes and trust boundaries, then the compute model | [Arch §2–§6](docs/02-architecture.md) |
| 14–22 min | **Request / data flow** — dataset read, training run, promotion, inference | [Arch §5, §10, §11](docs/02-architecture.md) |
| 22–30 min | **Security** — data boundaries, egress, identity and secrets, supply chain | [Arch §5, §6.4, §12](docs/02-architecture.md) |
| 30–34 min | **Resilience** — failure modes, RPO/RTO, degradation ladder | [Arch §14](docs/02-architecture.md) |
| 34–38 min | **Deployment / operations** — environments, quotas, onboarding, on-call | [Arch §15](docs/02-architecture.md) |
| 38–42 min | **Curveball** — UK-only for data *and* model weights | [`05-uk-residency.md`](docs/05-uk-residency.md) |
| 42–45 min | **Key trade-off** — managed velocity vs portability and control | [Arch §16](docs/02-architecture.md) |
| Q&A | **Challenge questions** — the interrogation set, and the five gaps we name before they are found | [`06-questions.md`](docs/06-questions.md) |

## Status

Planning artefact. Sizing figures are labelled assumptions (`A1`–`A10` in the PRD) and must be
validated against real workload telemetry and the provider's UK region rate card before any
capacity commitment is made. No infrastructure code in this repo yet.
