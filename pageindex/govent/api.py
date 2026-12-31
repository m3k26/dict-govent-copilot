"""Shared offline operations and optional FastAPI adapter."""

from contextlib import asynccontextmanager
from dataclasses import asdict, is_dataclass
from threading import RLock

from .bid_auditor import PointToPointDeviationAuditor
from .pii_guard import GovEntPIIGuard
from .sla_dispatcher import WorkOrderDispatcher
from .tree_builder import GovDocumentTreeBuilder
from .tree_retriever import TreeGuidedHybridRetriever

# Required fields precede optional fields. Both transports enforce this schema.
OPERATIONS = {
    "ingest_document": (
        "/documents",
        "Index Markdown or plain text under doc_id.",
        ("doc_id", "text"),
        ("title",),
    ),
    "tree_retrieve": (
        "/retrieve",
        "Search document sections with citations.",
        ("doc_id", "query"),
        ("top_k", "package_scope", "mode"),
    ),
    "audit_bid_deviations": (
        "/bid-audit",
        "Audit tender clauses against the DICT catalog.",
        ("doc_id",),
        ("package_scope",),
    ),
    "dispatch_sla_ticket": (
        "/sla-dispatch",
        "Dispatch a ticket against signed contract doc_id.",
        ("doc_id", "ticket"),
        (
            "tier",
            "elapsed_minutes",
            "responded_after_minutes",
            "package_scope",
            "monthly_fee_yuan",
        ),
    ),
    "redact_sensitive_text": (
        "/pii-redact",
        "Mask sensitive identifiers locally.",
        ("text",),
        (),
    ),
}


def schema(operation):
    _, _, required, optional = OPERATIONS[operation]
    props = {}
    for key in required + optional:
        if key in (
            "elapsed_minutes",
            "responded_after_minutes",
            "top_k",
            "monthly_fee_yuan",
        ):
            props[key] = {"type": "integer", "minimum": 0}
        else:
            props[key] = {"type": "string", "minLength": 1}
    return {
        "type": "object",
        "properties": props,
        "required": list(required),
        "additionalProperties": False,
    }


class GovEntService:
    def __init__(self, builder):
        self.builder = builder
        self.lock = RLock()

    def call(self, operation, args):
        rules = schema(operation)
        if (
            not isinstance(args, dict)
            or not set(rules["required"]) <= args.keys() <= rules["properties"].keys()
        ):
            raise ValueError("Invalid fields")
        for key, value in args.items():
            if rules["properties"][key]["type"] == "integer":
                if type(value) is not int or value < 0:
                    raise ValueError("Expected nonnegative integer")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("Expected nonempty text")
        with self.lock:
            return self._execute(operation, args)

    def _execute(self, operation, args):
        if operation == "ingest_document":
            doc = self.builder.build_text(**args)
            return {
                "doc_id": doc.doc_id,
                "title": doc.title,
                "clause_count": len(doc.clauses),
            }
        if operation == "tree_retrieve":
            hits = TreeGuidedHybridRetriever(self.builder).retrieve(**args)
            for hit in hits:
                if is_dataclass(hit.get("clause")):
                    hit["clause"] = asdict(hit["clause"])
            return {"hits": hits}
        if operation == "audit_bid_deviations":
            report = PointToPointDeviationAuditor(self.builder).audit(**args)
            return dict(asdict(report), risk_count=len(report.risks))
        if operation == "dispatch_sla_ticket":
            return asdict(WorkOrderDispatcher(self.builder).dispatch(**args))
        text, vault = GovEntPIIGuard().redact(**args)
        return {"redacted_text": text, "unique_count": len(vault.replacements)}


def _fastapi():
    try:
        import fastapi
    except ImportError as exc:
        raise ImportError("Install fastapi to enable the GovEnt HTTP API") from exc
    return fastapi


def create_govent_router(db_path=":memory:"):
    web = _fastapi()
    service = GovEntService(GovDocumentTreeBuilder(db_path, check_same_thread=False))

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            service.builder.close()

    router = web.APIRouter(prefix="/api/govent", lifespan=lifespan)

    @router.get("/health")
    def health():
        return {"status": "ok"}

    @router.get("/stats")
    def stats():
        with service.lock:
            count = service.builder.db.execute(
                "SELECT count(*) FROM govent_docs"
            ).fetchone()[0]
        return {"documents": count}

    @router.get("/documents/{doc_id}/tree")
    def tree(doc_id: str):
        try:
            with service.lock:
                return {"doc_id": doc_id, "tree": service.builder.load(doc_id).tree}
        except KeyError:
            raise web.HTTPException(404, "Document not found") from None

    def bind(operation):
        def endpoint(payload: dict):
            try:
                return service.call(operation, payload)
            except KeyError:
                raise web.HTTPException(404, "Document not found") from None
            except ValueError:
                raise web.HTTPException(
                    422, "Invalid arguments or ambiguous contract terms"
                ) from None

        endpoint.__name__ = operation
        return endpoint

    for operation, (path, *_) in OPERATIONS.items():
        router.post(path)(bind(operation))
    return router


def create_govent_app(db_path=":memory:"):
    app = _fastapi().FastAPI(title="GovEnt DICT")
    app.include_router(create_govent_router(db_path))
    return app
