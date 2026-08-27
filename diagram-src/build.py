#!/usr/bin/env python3
"""Architecture diagrams for the Secure AI/ML Development Platform.

Rendered with mingrammer/diagrams (https://diagrams.mingrammer.com/) over Graphviz.
Diagram source lives here so every diagram in docs/ is reviewable, diffable and
regenerable rather than hand-drawn.

    pip install -r requirements.txt      # needs graphviz on PATH
    python diagram-src/build.py          # writes docs/img/*.png and *.svg

Product names are AWS because AWS eu-west-2 is the reference implementation
(ADR-001). The architecture itself is capability-first; docs/04-cloud-mapping.md
gives the Azure and GCP equivalents for every node used here.

Note: Edge objects are produced by factory functions, never shared as module
constants. mingrammer merges attributes into the Edge instance during `>>`
chaining, so a shared instance leaks its label into every later diagram.
"""

from pathlib import Path

from diagrams import Cluster, Diagram, Edge
from diagrams.aws.analytics import GlueDataCatalog, Kinesis, LakeFormation
from diagrams.aws.compute import Batch, ECR, EC2ImageBuilder, EC2SpotInstance, Lambda
from diagrams.aws.cost import Budgets, CostExplorer
from diagrams.aws.database import RDSPostgresqlInstance
from diagrams.aws.devtools import Codeartifact, Codebuild, Codepipeline
from diagrams.aws.general import InternetAlt1, Users
from diagrams.aws.integration import Eventbridge, SQS
from diagrams.aws.management import (
    Cloudtrail,
    Cloudwatch,
    Config,
    ControlTower,
    OrganizationsAccount,
)
from diagrams.aws.ml import Sagemaker, SagemakerModel, SagemakerNotebook, SagemakerTrainingJob
from diagrams.aws.network import (
    ALB,
    APIGateway,
    ClientVpn,
    Endpoint,
    NetworkFirewall,
    Privatelink,
    Route53,
)
from diagrams.aws.security import IAM, IAMAWSSts, IAMRole, KMS, Macie, SecretsManager
from diagrams.aws.storage import Backup, S3, S3Glacier
from diagrams.onprem.ci import GithubActions
from diagrams.onprem.client import User
from diagrams.onprem.mlops import Mlflow
from diagrams.onprem.monitoring import Grafana
from diagrams.onprem.vcs import Github

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
FORMATS = ["png", "svg"]

GRAPH = {
    "fontname": "Helvetica",
    "fontsize": "22",
    "bgcolor": "white",
    "pad": "0.6",
    "nodesep": "0.45",
    "ranksep": "1.0",
    "labelloc": "t",
}
NODE = {"fontname": "Helvetica", "fontsize": "12"}
EDGE = {"fontname": "Helvetica", "fontsize": "11"}

# Trust-zone fills. Warmer = more privileged data.
Z_ACCESS = {"bgcolor": "#eef2ff", "pencolor": "#4f46e5", "style": "rounded"}
Z_ANALYSIS = {"bgcolor": "#eff6ff", "pencolor": "#2563eb", "style": "rounded"}
Z_DATA = {"bgcolor": "#fef2f2", "pencolor": "#dc2626", "style": "rounded"}
Z_TRAIN = {"bgcolor": "#f5f3ff", "pencolor": "#7c3aed", "style": "rounded"}
Z_PLATFORM = {"bgcolor": "#f8fafc", "pencolor": "#475569", "style": "rounded"}
Z_SERVE = {"bgcolor": "#ecfdf5", "pencolor": "#059669", "style": "rounded"}
Z_SUPPLY = {"bgcolor": "#fffbeb", "pencolor": "#d97706", "style": "rounded"}
Z_DENY = {"bgcolor": "#fff1f2", "pencolor": "#be123c", "style": "rounded,dashed"}
Z_UK = {"bgcolor": "#f0fdf4", "pencolor": "#15803d", "style": "rounded,bold"}


def flow(label=None, **kw):
    """Normal request or data path."""
    return Edge(label=label, **kw)


def governed(label=None):
    """A path carrying classified data. Red."""
    return Edge(label=label, color="#dc2626", fontcolor="#b91c1c")


def control(label=None):
    """Policy, identity, telemetry or cost signal rather than payload. Grey dotted."""
    return Edge(label=label, color="#475569", style="dotted", fontcolor="#475569")


def deny(label=None):
    """A path that is prevented, not merely discouraged. Crimson dashed."""
    return Edge(label=label, color="#be123c", style="dashed", fontcolor="#be123c")


def approved(label=None):
    """A path that only an approved artefact may take. Green."""
    return Edge(label=label, color="#059669", fontcolor="#047857")


def diagram(name: str, filename: str, direction: str = "LR", **kw):
    attrs = dict(GRAPH)
    attrs.update(kw.pop("graph_attr", {}))
    return Diagram(
        name,
        filename=str(OUT / filename),
        show=False,
        direction=direction,
        outformat=FORMATS,
        graph_attr=attrs,
        node_attr=NODE,
        edge_attr=EDGE,
        **kw,
    )


# ---------------------------------------------------------------- 01 logical
def logical_platform():
    with diagram("Secure AI/ML Platform - logical zones", "01-logical-platform", "LR"):
        with Cluster("Access", graph_attr=Z_ACCESS):
            people = Users("50 data scientists")
            sso = IAM("IAM Identity Center\nSSO + MFA + posture")
            entry = ClientVpn("Private access only\nno public endpoint")

        with Cluster("Analysis zone - no egress, CPU default", graph_attr=Z_ANALYSIS):
            notebook = SagemakerNotebook("Notebooks / remote IDE\nCPU default, idle auto-stop")

        with Cluster("Governed data zone", graph_attr=Z_DATA):
            catalog = GlueDataCatalog("Catalog\nowner + classification")
            policy = LakeFormation("Policy engine\ncolumn + row masking")
            raw = S3("Raw\nno human access")
            curated = S3("Curated\ntokenised by default")
            snapshots = S3("Dataset snapshots\nimmutable, versioned")

        with Cluster("Training zone - ephemeral GPU", graph_attr=Z_TRAIN):
            queue = SQS("Queue\nadmission, quota, priority")
            job = SagemakerTrainingJob("Container jobs\nscale-to-zero GPU")
            ckpt = S3("Checkpoints")

        with Cluster("Internal supply chain", graph_attr=Z_SUPPLY):
            images = ECR("Image factory\ndigest-pinned")
            mirror = Codeartifact("Package mirror")

        with Cluster("Control plane", graph_attr=Z_PLATFORM):
            tracking = Mlflow("Experiment tracking")
            registry = SagemakerModel("Model registry\nimmutable + signed")
            pipeline = Codepipeline("Model CD\ngated promotion")
            secrets = SecretsManager("Secrets +\nworkload identity")

        with Cluster("Serving zone - production", graph_attr=Z_SERVE):
            online = Sagemaker("Online endpoints")
            batch = Batch("Batch scoring\n(default pattern)")
            stream = Kinesis("Stream scoring")
            gateway = APIGateway("Private gateway\nmTLS + authz")

        audit = Cloudtrail("Audit archive\nappend-only, separate account")

        people >> flow() >> sso >> flow() >> entry >> flow() >> notebook
        notebook >> governed("masked sample") >> catalog
        catalog >> flow() >> policy >> flow() >> curated
        raw >> flow("curate jobs only") >> curated
        curated >> flow() >> snapshots
        notebook >> flow("submit job", color="#7c3aed") >> queue
        queue >> flow() >> job
        snapshots >> governed("scoped read token") >> job
        images >> control() >> notebook
        [images, mirror] >> control() >> job
        job >> flow() >> ckpt
        job >> flow("metrics + lineage") >> tracking
        job >> flow("candidate") >> registry
        registry >> approved("approved only") >> pipeline
        pipeline >> flow() >> [online, batch, stream]
        secrets >> control() >> job
        secrets >> control() >> online
        online >> flow() >> gateway
        batch >> flow("predictions") >> curated
        [notebook, job, online] >> control() >> audit


# ------------------------------------------------------------- 02 topology
def account_topology():
    with diagram(
        "Account topology - isolation and promotion boundary",
        "02-account-topology",
        "TB",
        graph_attr={"ranksep": "1.2"},
    ):
        with Cluster("AWS Organization - SCP pins every account to eu-west-2", graph_attr=Z_UK):
            guard = ControlTower("Landing zone\nregion + guardrail SCPs")

            with Cluster("Shared services", graph_attr=Z_PLATFORM):
                net = OrganizationsAccount("Network hub")
                plat = OrganizationsAccount("Platform\nregistry, tracking, CI")
                log = OrganizationsAccount("Audit archive\nretention locked")

            with Cluster("Data accounts", graph_attr=Z_DATA):
                raw = OrganizationsAccount("Raw\ningest only")
                cur = OrganizationsAccount("Curated\npolicy enforced")
                snap = OrganizationsAccount("Snapshots")

            with Cluster("Workload accounts", graph_attr=Z_ANALYSIS):
                sbx = OrganizationsAccount("Sandbox\nsynthetic only")
                res = OrganizationsAccount("Restricted dev\nreal data, no egress")
                ppr = OrganizationsAccount("Pre-prod\nshadow traffic")
                prd = OrganizationsAccount("Production\npipeline identity only")

        guard >> control("region + guardrail policy") >> [net, plat, log]
        raw >> flow() >> cur >> flow() >> snap
        snap >> governed("read-only cross-account role") >> res
        snap >> governed("read-only cross-account role") >> ppr
        res >> flow("candidate models only", color="#7c3aed") >> plat
        plat >> approved("approved versions only") >> prd
        plat >> flow() >> ppr
        net >> control("private connectivity") >> [sbx, res, ppr, prd]
        sbx >> deny("no data path") >> cur
        [res, ppr, prd] >> control("write-only") >> log


# -------------------------------------------------------------- 03 network
def network():
    with diagram("Network - private only, no egress route", "03-network", "TB"):
        person = User("Data scientist\nmanaged device")
        dns = Route53("Private hosted zones\ncentral resolver")

        with Cluster("Restricted VPC - no internet gateway, no NAT", graph_attr=Z_ANALYSIS):
            entry = Privatelink("Private endpoint\nworkspace")
            with Cluster("Private subnets, 3 AZ", graph_attr={"style": "rounded", "bgcolor": "#ffffff"}):
                nb = SagemakerNotebook("Notebook / IDE")
                jb = SagemakerTrainingJob("Training job node")
            svc = Endpoint("Private endpoints\nS3, ECR, registry,\ntracking, secrets, catalog")
            proxy = NetworkFirewall("Egress proxy\nallowlist + TLS inspect + DLP")

        with Cluster("Internal supply chain", graph_attr=Z_SUPPLY):
            mirror = Codeartifact("Package mirror")
            reg = ECR("Base images\nscanned + signed")
            factory = EC2ImageBuilder("Image factory")

        outside = InternetAlt1("Public upstreams")

        person >> flow("SSO + mTLS") >> entry >> flow() >> nb
        dns >> control("private resolution only") >> svc
        [nb, jb] >> flow() >> svc
        [nb, jb] >> flow("packages, images") >> proxy
        proxy >> flow() >> [mirror, reg]
        factory >> flow() >> reg
        [mirror, reg] >> control("scheduled sync,\nCVE + licence scan") >> outside
        proxy >> deny("deny by default") >> outside


# --------------------------------------------------------- 04 data access
def data_access_flow():
    with diagram(
        "Dataset read - purpose-bound, masked, attributable",
        "04-data-access-flow",
        "LR",
    ):
        nb = SagemakerNotebook("Notebook\nor training job")

        with Cluster("Governed data zone", graph_attr=Z_DATA):
            catalog = GlueDataCatalog("Catalog\nresolve name + version")
            policy = LakeFormation("Policy engine\nABAC: project, purpose,\nclassification, approval")
            snap = S3("Snapshot\nimmutable bytes")
            scan = Macie("PII discovery\nclassification feed")

        sts = IAMAWSSts("Identity broker\n60 min, read-only,\nprefix-scoped")
        audit = Cloudtrail("Audit archive\nprincipal, purpose,\ncolumns, snapshot id")
        keys = KMS("CMK\nkey policy denies\nout-of-region use")

        nb >> flow("1. resolve dataset@v7\n+ assert purpose") >> catalog
        catalog >> flow("2. evaluate") >> policy
        scan >> control("classification") >> policy
        policy >> flow("3. allow columns,\nrow filter, masking plan") >> nb
        nb >> flow("4. request scoped credential") >> sts
        sts >> flow("5. short-lived token") >> nb
        nb >> governed("6. read projection") >> snap
        keys >> control("envelope encryption") >> snap
        snap >> governed("7. masked rows") >> nb
        policy >> control("8. allow AND deny logged") >> audit


# ------------------------------------------------------------ 05 training
def training_flow():
    with diagram(
        "Training run - reproducibility contract and cost controls",
        "05-training-flow",
        "LR",
    ):
        nb = SagemakerNotebook("Notebook\n'submit as job'")

        with Cluster("Declared inputs - rejected if incomplete", graph_attr=Z_PLATFORM):
            code = Github("Git commit SHA")
            img = ECR("Image digest\nno mutable tags")
            data = S3("Dataset snapshot id")

        with Cluster("Training zone", graph_attr=Z_TRAIN):
            adm = IAMRole("Admission control\nlineage + approved image")
            q = SQS("Queue\nquota + priority class")
            spot = EC2SpotInstance("Spot GPU\nbatch default")
            gpu = SagemakerTrainingJob("Ephemeral GPU node\nmax runtime + idle kill")
            ckpt = S3("Checkpoints\nresume on preemption")

        with Cluster("Control plane", graph_attr=Z_PLATFORM):
            track = Mlflow("Tracking\n7-field lineage tuple")
            db = RDSPostgresqlInstance("Tracking store\nin region")
            registry = SagemakerModel("Registry\ncandidate version")

        with Cluster("Cost controls", graph_attr=Z_SUPPLY):
            cost = CostExplorer("Tagged usage\nper project showback")
            budget = Budgets("80% alert\n100% blocks submission")

        nb >> flow("1. submit") >> adm
        [code, img, data] >> control("lineage tuple") >> adm
        adm >> flow("2. admitted") >> q
        q >> flow("3. schedule") >> gpu
        spot >> control("default capacity class") >> gpu
        gpu >> flow("4. checkpoint every N steps") >> ckpt
        ckpt >> flow("resume", style="dashed") >> gpu
        gpu >> flow("5. metrics + params + lineage") >> track
        track >> flow() >> db
        gpu >> flow("6. candidate artefact") >> registry
        gpu >> control("tagged usage") >> cost
        cost >> control() >> budget
        budget >> deny("block new GPU submissions") >> q


# ------------------------------------------------- 06a candidate to approved
def promotion_gates():
    with diagram(
        "Candidate to approved version - gates fail closed",
        "06a-promotion-gates",
        "LR",
        graph_attr={"ranksep": "0.75"},
    ):
        repo = Github("Repo\npipelines as code")
        drift = Eventbridge("Schedule or\ndrift alert")

        with Cluster("Code CI - in-region runners only", graph_attr=Z_PLATFORM):
            ci = GithubActions("Self-hosted runner\ntest, build, push digest")
            img = ECR("Image\nSBOM + CVE scan")

        with Cluster("Model CD", graph_attr=Z_TRAIN):
            train = SagemakerTrainingJob("Train in\nrestricted account")
            evals = Codebuild("Eval suite\nheadline + per-slice,\nbias, robustness, skew")

        with Cluster("Promotion boundary", graph_attr=Z_DATA):
            registry = SagemakerModel("Registry version\nimmutable + signed")
            gates = Config("8 automated gates\nlineage, PII, CVE,\ncard, signature")
            approve = IAM("Two-person approval\nauthor excluded")

        fail = Backup("Stop - artefact kept,\nfailing gate named")
        record = S3Glacier("Approval record\nimmutable")

        repo >> flow() >> ci >> flow() >> img >> flow() >> train
        drift >> control("candidate only, never auto-promote") >> train
        train >> flow() >> evals
        evals >> flow("1. register") >> registry
        registry >> flow("2. evaluate gates") >> gates
        gates >> approved("3. all pass") >> approve
        gates >> deny("any gate fails") >> fail
        approve >> deny("rejected") >> fail
        approve >> control("4. who approved what") >> record


# ---------------------------------------------------------------- 06b rollout
def rollout():
    with diagram(
        "Approved version to traffic - canary and auto-rollback",
        "06b-rollout",
        "LR",
        graph_attr={"ranksep": "0.9"},
    ):
        approved_version = SagemakerModel("Approved\nregistry version")

        with Cluster("Pre-prod", graph_attr=Z_ANALYSIS):
            pre = Sagemaker("Shadow traffic\nparity + latency check")

        with Cluster("Production", graph_attr=Z_SERVE):
            canary = ALB("Canary 5%")
            prod = Sagemaker("Progressive rollout\nto 100%")
            prev = Sagemaker("Version n-1\nstays deployable")

        watch = Cloudwatch("SLO watch\nlatency, errors,\ndrift, business metric")
        rollback = Lambda("Auto rollback\n< 5 min")
        record = S3Glacier("Deployment record\nversion, approvers, gates")

        approved_version >> approved("1. deploy") >> pre
        pre >> flow("2. parity OK") >> canary
        canary >> flow("3. SLOs held") >> prod
        [canary, prod] >> control("continuous") >> watch
        watch >> deny("4. SLO breach") >> rollback
        rollback >> deny("serve n-1") >> prev
        prod >> control("immutable record") >> record


# ----------------------------------------------------------- 07 inference
def inference():
    with diagram("Inference patterns - batch is the default", "07-inference", "LR"):
        registry = SagemakerModel("Registry\napproved version")

        with Cluster("Batch - latency tolerance >= minutes", graph_attr=Z_SERVE):
            bjob = Batch("Scheduled scoring job")
            btable = S3("Predictions table\nin curated zone")
            offline = S3("Offline features")

        with Cluster("Stream - event driven, seconds", graph_attr=Z_SERVE):
            topic = Kinesis("Event stream")
            sjob = Lambda("Stream consumer")

        with Cluster("Online - sub-second, needs a stated SLO", graph_attr=Z_SERVE):
            ep = Sagemaker("Endpoint\nCPU default,\nGPU by exception")
            fs = S3("Online feature store")
            gw = APIGateway("Private gateway\nmTLS, authz, rate limit")

        app = Users("Consuming application")
        logs = S3("Sampled requests\nPII scrubbed")
        monitor = Grafana("Drift + quality\nmonitoring")
        retrain = Eventbridge("Retrain trigger")

        registry >> approved("deploy") >> [bjob, sjob, ep]
        offline >> flow() >> bjob
        bjob >> flow() >> btable
        topic >> flow() >> sjob
        sjob >> flow() >> btable
        fs >> flow() >> ep
        ep >> flow() >> gw >> flow() >> app
        btable >> flow("read") >> app
        [bjob, sjob, gw] >> control("sampled") >> logs
        logs >> control() >> monitor
        monitor >> deny("drift detected") >> retrain
        retrain >> control("candidate only") >> registry


# ---------------------------------------------------------- 08 resilience
def resilience():
    with diagram(
        "Resilience - multi-AZ inside one UK region, no cross-region failover",
        "08-resilience",
        "TB",
    ):
        iac = Github("Git\ninfra + pipelines + config")

        with Cluster("eu-west-2 London - only permitted region", graph_attr=Z_UK):
            lb = ALB("Zone-redundant\nload balancer")
            with Cluster("AZ a", graph_attr=Z_SERVE):
                s1 = Sagemaker("Serving replica")
                p1 = Mlflow("Platform services")
            with Cluster("AZ b", graph_attr=Z_SERVE):
                s2 = Sagemaker("Serving replica")
                p2 = Mlflow("Platform services")
            with Cluster("AZ c", graph_attr=Z_TRAIN):
                s3 = Sagemaker("Serving replica")
                g1 = SagemakerTrainingJob("GPU capacity\nsingle AZ per job")

            obj = S3("Zone-redundant object store\nsnapshots, artefacts, checkpoints")
            bkp = Backup("Immutable backups\nobject lock, in region")

        out = InternetAlt1("Any non-UK region")

        lb >> flow() >> [s1, s2, s3]
        obj >> flow() >> [s1, s2, s3, g1]
        [p1, p2] >> flow() >> obj
        obj >> flow() >> bkp
        iac >> flow("rebuild from code\nRTO measured in days", color="#d97706") >> lb
        bkp >> deny("cross-region replication denied") >> out


# --------------------------------------------------------- 09 uk boundary
def uk_boundary():
    with diagram(
        "UK residency - leak paths prevented, not merely detected",
        "09-uk-residency",
        "TB",
        graph_attr={"ranksep": "1.3", "nodesep": "0.7"},
    ):
        scp = ControlTower("Org policy\ndeny non-UK regions")
        conform = Config("Continuous conformance\nexportable evidence")

        with Cluster("UK boundary - eu-west-2 only, SCP enforced", graph_attr=Z_UK):
            data = S3("Customer data\nlake + snapshots")
            model = SagemakerModel("Model weights\nclassified AS the data")
            keys = KMS("CMK in region\nkey policy denies\nout-of-region use")
            runners = GithubActions("Self-hosted CI runners")
            obs = Cloudwatch("In-region telemetry\nPII scrubbed")
            bkp = Backup("In-region immutable backup")
            export = Macie("Approved export path\ntwo-person + DLP + audit")

        with Cluster("Denied destinations", graph_attr=Z_DENY):
            repl = S3("Cross-region replication,\ngeo-redundant backup")
            saas = Grafana("SaaS CI runners,\nSaaS observability")
            hubs = InternetAlt1("Public model hubs")
            api = Lambda("Non-UK hosted\nmodel APIs")
            support = Users("Vendor support,\noffshore operators")
            tickets = Eventbridge("Tickets, email, chat")

        conform >> control("drift detection") >> scp
        scp >> control("preventive deny") >> [data, model, keys, runners, obs, bkp]
        data >> deny("replication config denied") >> repl
        bkp >> deny("geo-redundancy denied") >> repl
        model >> deny("no push_to_hub") >> hubs
        model >> deny("weights are data") >> api
        obs >> deny("no SaaS telemetry") >> saas
        runners >> deny("no hosted runners") >> saas
        data >> deny("UK-resident operators only") >> support
        obs >> deny("no payloads in tickets") >> tickets
        data >> flow("only sanctioned egress", color="#d97706") >> export


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (
        logical_platform,
        account_topology,
        network,
        data_access_flow,
        training_flow,
        promotion_gates,
        rollout,
        inference,
        resilience,
        uk_boundary,
    ):
        fn()
        print(f"rendered {fn.__name__}")
