# Capability → provider mapping

The brief says *"focus on architecture decisions, not memorising product names."* So this document
exists to be the **only** place product names appear. Everything else in the pack is written against
capabilities, which is what makes the provider a substitution rather than a redesign.

Read the left column as the requirement. Read the right three as implementation options.

---

## 1. Landing zone and governance

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Multi-account/subscription isolation | [ADR-002](03-decisions.md#adr-002--isolation-boundaries) | Organizations + Control Tower | Management Groups + subscriptions + Landing Zones | Organization + folders + projects |
| Preventive policy that teams cannot override | `NFR-RES-1`, [ADR-014](03-decisions.md#adr-014--uk-data-residency-enforcement) | Service Control Policies (deny) | Azure Policy (deny effect) | Organization Policy constraints |
| Region restriction | `CB` | SCP on `aws:RequestedRegion` | Policy: allowed locations | Org policy: resource locations |
| Config/compliance reporting | `FR-OB-4` | Config + Security Hub | Defender for Cloud + Policy compliance | Security Command Centre + Asset Inventory |
| Append-only audit archive | `FR-OB-2` | CloudTrail → S3 with Object Lock, separate account | Activity Log → immutable storage with legal hold | Cloud Audit Logs → bucket with retention lock |
| Infrastructure as code | `NFR-OPS-1` | Terraform / CDK | Terraform / Bicep | Terraform |

## 2. Networking

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Hub-and-spoke | [ADR-003](03-decisions.md#adr-003--network-topology) | Transit Gateway + VPCs | Virtual WAN / hub VNet + peering | Shared VPC + VPC peering |
| Private access to cloud services | `C2` | VPC endpoints (Interface/Gateway) | Private Endpoints + Private Link | Private Service Connect / Private Google Access |
| No egress route | `FR-WS-3` | Subnets with no IGW/NAT route | Subnets with no public IP, UDR to firewall only | Subnets with `private_ip_google_access`, no Cloud NAT |
| Inspected egress for platform supply chain | [ADR-006](03-decisions.md#adr-006--restricted-egress-with-an-internal-supply-chain) | Network Firewall / Squid on NAT path | Azure Firewall Premium (TLS inspection) | Secure Web Proxy / Cloud NGFW |
| Private user access to workspaces | `FR-WS-1` | Verified Access / Client VPN / Direct Connect | Private Link + Entra app proxy / ExpressRoute | BeyondCorp / Cloud VPN / Interconnect |
| Centralised DNS | `FR-WS-3` | Route 53 Resolver + private hosted zones | Private DNS zones + resolver | Cloud DNS private zones |
| Private ingress for endpoints | `FR-IN-2` | Internal ALB + API Gateway (private) | Internal App Gateway + APIM (internal) | Internal LB + Apigee/API Gateway |

## 3. Data zone

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Object storage for lake | [ADR-005](03-decisions.md#adr-005--data-access-boundary) | S3 | ADLS Gen2 | Cloud Storage |
| Open table format with snapshots | `FR-DA-5` | Iceberg on S3 (Glue catalog) | Delta Lake on ADLS | Iceberg / BigLake |
| Catalog with classification | `FR-DA-1` | Glue Data Catalog + DataZone | Purview | Dataplex / Data Catalog |
| Column/row-level policy engine | `FR-DA-2`, `FR-DA-3` | Lake Formation | Purview + Fabric/Synapse policies; Unity Catalog if Databricks | BigQuery policy tags + Dataplex; column-level ACLs |
| Tokenisation / masking | `FR-DA-3` | Lake Formation cell filters + Macie for discovery | Dynamic data masking + Purview classification | BigQuery dynamic masking + DLP API |
| Short-lived scoped data credentials | `FR-DA-6` | STS AssumeRole with session policy / S3 Access Grants | Entra managed identity + user-delegation SAS | STS token / signed URL with IAM Conditions |
| PII discovery | `FR-DA-3`, gate 5 | Macie | Purview + Defender for Storage | Sensitive Data Protection (DLP) |

**Note on the policy engine row:** this is the least interchangeable capability in the table. If the
organisation already runs Databricks or Snowflake, its native governance layer (Unity Catalog,
Snowflake masking policies) is likely the right answer on *any* provider, and open question `Q4`
becomes the deciding input for this row.

## 4. Workspaces

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Managed notebooks, private, no egress | `FR-WS-1`, `FR-WS-3` | SageMaker Studio in VPC-only mode | Azure ML compute instances, no public IP | Vertex AI Workbench, private, no external IP |
| CPU-default profiles | `FR-WS-2` | Studio instance-type allowlist via IAM | Azure ML compute policy | Workbench machine-type constraint |
| Idle auto-stop | `FR-WS-4` | Studio idle shutdown lifecycle config | Compute instance idle shutdown schedule | Workbench idle shutdown |
| Persistent home | `FR-WS-4` | EFS per user profile | Attached disk / file share | Persistent disk |
| Remote IDE | `FR-WS-1` | Studio Code Editor / SSH tunnel | VS Code remote to compute instance | Workbench VS Code |
| Per-project isolation | `FR-WS-6` | Studio domain/space per project + IAM | Azure ML workspace per project | Vertex workbench per project |

## 5. Training

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Containerised job submission | [ADR-004](03-decisions.md#adr-004--notebooks-vs-containers-vs-kubernetes) | SageMaker Training Jobs; AWS Batch for generic | Azure ML jobs / command jobs | Vertex AI Custom Jobs |
| Ephemeral scale-to-zero GPU | `FR-CP-2` | Managed training instances (per-job lifecycle) | Azure ML compute cluster, min nodes 0 | Vertex custom job / GKE node auto-provisioning |
| Spot / preemptible GPU | `FR-CP-5` | SageMaker managed spot training | Low-priority VMs / spot | Spot VMs / Vertex with spot |
| Queue, quota, priority | `FR-CP-3`, `FR-CP-4` | Service quotas + Batch job queues with priority; SageMaker training plans | Azure ML workspace quotas + job priority | Vertex custom job quotas; Kueue on GKE for fine control |
| Multi-node distributed | `FR-CP-8` | SageMaker distributed / EFA-enabled instances | Azure ML MPI/PyTorch distributed, InfiniBand SKUs | Vertex reduction server / GKE with GPUDirect |
| Kubernetes fallback | [ADR-004a](03-decisions.md#adr-004a--kubernetes-adoption-trigger) | EKS + Karpenter + Kueue | AKS + Kueue | GKE + Kueue / Dynamic Workload Scheduler |
| Capacity reservation | `R2` | Capacity Reservations / ML capacity blocks | Reserved capacity / capacity reservations | Committed use + future reservations |

## 6. Supply chain

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Internal OCI registry | `FR-WS-5` | ECR | Azure Container Registry | Artifact Registry |
| Package mirror / proxy | `FR-SE-5` | CodeArtifact | Azure Artifacts | Artifact Registry remote repos |
| Image build pipeline | `FR-WS-5` | CodeBuild / EC2 Image Builder | ACR Tasks / Azure Pipelines | Cloud Build |
| Vulnerability scanning | `NFR-SEC-4` | ECR scanning / Inspector | Defender for Containers | Artifact Analysis |
| Artefact signing | `FR-MR-3` | Sigstore/cosign; ECR + Notation | ACR + Notation | Artifact Registry + cosign / Binary Authorization |
| Deploy-time signature enforcement | `FR-MR-3` | Admission policy in pipeline / EKS policy controller | AKS policy / Notation verification | Binary Authorization |

## 7. Experiments and registry

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Experiment tracking (chosen: MLflow-compatible, self-hosted) | [ADR-009](03-decisions.md#adr-009--experiment-tracking) | MLflow on ECS/EKS + RDS + S3 (native: SageMaker Experiments) | Azure ML is MLflow-compatible natively | MLflow on GKE/Cloud Run + Cloud SQL + GCS (native: Vertex Experiments) |
| Model registry | [ADR-010](03-decisions.md#adr-010--model-registry-as-the-promotion-boundary) | SageMaker Model Registry / MLflow registry | Azure ML model registry | Vertex Model Registry / MLflow registry |
| Immutable artefact storage | `FR-MR-1` | S3 with versioning + Object Lock | Blob with immutability policy | GCS with retention lock |
| Metadata / lineage store | `FR-EX-1` | SageMaker ML Lineage / Glue | Azure ML lineage + Purview | Vertex ML Metadata + Dataplex lineage |

Azure is the least work for this row: its ML service speaks MLflow natively, so
[ADR-009](03-decisions.md#adr-009--experiment-tracking)'s portability requirement is satisfied
without self-hosting.

## 8. CI/CD and promotion

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Pipeline orchestration | `FR-PR-1` | CodePipeline / Step Functions; GitHub Actions with self-hosted runners | Azure Pipelines / GitHub Actions, self-hosted agents | Cloud Build / Cloud Deploy; GitHub Actions self-hosted |
| **In-region runners** | `CB`, `NFR-RES-1` | Self-hosted runners on EC2/ECS in `eu-west-2` | Self-hosted agents in `uksouth` | Self-hosted runners in `europe-west2` |
| Keyless CI → cloud auth | `FR-SE-1` | OIDC federation to IAM role | Workload identity federation to Entra | Workload Identity Federation |
| ML pipeline orchestration | `FR-PR-1` | SageMaker Pipelines / Step Functions | Azure ML pipelines | Vertex AI Pipelines (Kubeflow) |
| Approval gates | `FR-PR-3` | CodePipeline manual approval + custom gate lambda | Azure Pipelines environment approvals | Cloud Deploy approvals |
| Progressive rollout + rollback | `FR-PR-4`, `FR-PR-7` | SageMaker endpoint blue/green + canary; ALB weighted | Azure ML online endpoint traffic split | Vertex endpoint traffic split; Cloud Deploy canary |

**SaaS-hosted CI runners are excluded** by `CB` — hosted runners execute outside the UK. This is one
of the most commonly missed residency leaks; see [`05-uk-residency.md`](05-uk-residency.md).

## 9. Serving

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Online endpoints, private | `FR-IN-2` | SageMaker real-time endpoints in VPC | Azure ML managed online endpoints, private | Vertex AI endpoints, Private Service Connect |
| Batch scoring | `FR-IN-1` | SageMaker Batch Transform / Glue / EMR | Azure ML batch endpoints / Synapse | Vertex batch prediction / Dataflow |
| Stream scoring | `FR-IN-1` | Kinesis / MSK + Lambda or Flink | Event Hubs + Stream Analytics / Functions | Pub/Sub + Dataflow / Cloud Run |
| Feature store | `FR-IN-7` | SageMaker Feature Store | Azure ML managed feature store | Vertex AI Feature Store |
| Multi-AZ serving | `FR-IN-5` | Multi-AZ endpoint / ALB across AZs | Zone-redundant endpoints | Regional endpoints across zones |
| Model quality / drift monitoring | `FR-OB-3` | SageMaker Model Monitor / Clarify | Azure ML data drift monitors | Vertex Model Monitoring |

## 10. Identity, secrets, observability

| Capability | Why needed | AWS | Azure | GCP |
| --- | --- | --- | --- | --- |
| Human SSO federation | `FR-SE-1` | IAM Identity Center ← corporate IdP | Entra ID | Cloud Identity / Workforce Identity Federation |
| Workload identity | `FR-SE-1` | IAM roles for service accounts / task roles | Managed identities | Workload Identity |
| Secret manager | `FR-SE-2` | Secrets Manager | Key Vault | Secret Manager |
| Customer-managed keys with regional policy | `FR-SE-4` | KMS with key policy condition on region | Key Vault / Managed HSM with RBAC + policy | Cloud KMS with location constraint |
| Secret scanning | `FR-SE-3` | CodeGuru / third-party pre-commit + server hook | GitHub Advanced Security / Defender | Secret Manager + third-party hooks |
| Just-in-time elevation | `FR-SE-6` | IAM Identity Center temporary elevated access | Entra PIM | Privileged Access Manager |
| In-region observability | `FR-OB-1` | CloudWatch + OpenSearch in `eu-west-2` | Monitor + Log Analytics in `uksouth` | Cloud Logging/Monitoring in `europe-west2` |
| Cost attribution | `FR-CP-6`, `FR-OP-2` | Cost Allocation Tags + CUR + Budgets | Tags + Cost Management + Budgets | Labels + Billing export + Budgets |

---

## 11. Which provider wins under the UK-only constraint?

The capability tables are close to interchangeable. Three things are not.

| Discriminator | AWS | Azure | GCP |
| --- | --- | --- | --- |
| **UK regions** | 1 (London) | **2 (London, Cardiff — paired)** | 1 (London) |
| **In-country cross-region DR possible** | **No** | **Yes** | **No** |
| Preventive policy strength | SCPs deny by default, strongest of the three | Azure Policy deny effect, good | Org policy constraints, good but narrower coverage |
| ML service maturity and breadth | Broadest | Native MLflow compatibility is a real advantage for `NFR-PORT-1` | Strongest data platform lineage; narrowest UK GPU selection |
| UK GPU selection breadth | Broadest in London | Good in `uksouth`; **thin in `ukwest`** | Narrowest |

### Recommendation

- **If a days-long RTO for a regional outage is acceptable → AWS `eu-west-2`.** Best service breadth, strongest preventive guardrails, widest UK GPU selection. This is the reference implementation ([ADR-001](03-decisions.md#adr-001--cloud-provider-and-region)).
- **If it is not acceptable → Azure `uksouth` + `ukwest`.** It is the *only* one of the three that can deliver cross-region recovery without breaching `CB`. Note that `ukwest` is a thinner region — treat it as a DR target with reduced capability, not a second active region, and validate GPU availability there before promising anything about recovered training capacity.
- **GCP is not eliminated**, but it offers neither AWS's breadth nor Azure's second UK region, so under this specific constraint it has no discriminating advantage. If the organisation is already GCP-centric with an existing BigQuery/Dataplex governance estate, that existing investment outweighs everything in this table.

### The point worth making in the playback

The residency curveball does not change the *architecture* — every zone, boundary and flow in
[`02-architecture.md`](02-architecture.md) is unchanged. It changes the **provider selection
criterion**, because the design's resilience story depends on a fact about UK region topology rather
than on any ML capability. That is a good illustration of why the design is written against
capabilities: the curveball moves the provider decision without moving a single box on the diagram.
