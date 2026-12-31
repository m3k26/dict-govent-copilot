from dataclasses import dataclass, field


@dataclass
class TreeSectionNode:
    node_id: str
    title: str
    page_index: int
    text: str
    breadcrumb: str
    package_scope: str
    nodes: list[dict] = field(default_factory=list)


@dataclass
class Threshold:
    metric: str
    operator: str
    value: float
    unit: str


@dataclass
class TenderClause:
    doc_id: str
    node_id: str
    text: str
    page_index: int
    breadcrumb: str
    package_scope: str
    priority: str
    category: str
    thresholds: list[Threshold]
    required_tags: list[str]

    @property
    def citation(self):
        return f"[DOC:{self.doc_id} | NODE:{self.node_id} | {self.breadcrumb} | P.{self.page_index}]"


@dataclass
class GovDocument:
    doc_id: str
    title: str
    tree: list[dict]
    clauses: list[TenderClause]
    chunks: list[str]


@dataclass
class ProductCapability:
    name: str
    tags: set[str]
    metrics: dict[str, tuple[float, str]] = field(default_factory=dict)


@dataclass
class DeviationItem:
    clause: TenderClause
    product: str
    deviation: str
    label: str
    disqualification_risk: bool
    evidence: list[str]
    remediation: str


@dataclass
class BidAuditReport:
    doc_id: str
    items: list[DeviationItem]

    @property
    def risks(self):
        return [item for item in self.items if item.disqualification_risk]


@dataclass
class SLAContractSpec:
    tier: str
    availability: float
    response_deadline_minutes: int
    recovery_rto_minutes: int
    penalty_clause_ref: str
    penalty_terms: tuple[str, ...] = ()


@dataclass
class WorkOrderDispatch:
    severity: str
    response_deadline_minutes: int
    recovery_rto_minutes: int
    breach_risk_level: str
    penalty_clause_ref: str
    primary_department: str
    collaborating_departments: list[str]
    customer_reply_template: str
    tier: str = ""
    availability: float = 0
    redacted_ticket: str = ""
    response_remaining_minutes: int = 0
    recovery_remaining_minutes: int = 0
    penalty_exposure: str = ""
    estimated_penalty_yuan: str | None = None


@dataclass
class RedactionVault:
    replacements: dict[str, str] = field(default_factory=dict, repr=False)
