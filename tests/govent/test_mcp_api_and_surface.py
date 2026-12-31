import ast
import asyncio
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pageindex.govent import GovDocumentTreeBuilder
from pageindex.govent.api import create_govent_app, create_govent_router
from pageindex.govent.mcp_server import GovEntMCPServer

DOC = {
    "doc_id": "d",
    "text": "# AAA级服务\n可用率99.99%，响应5分钟，恢复15分钟，违约金10%\n★ 专线时延≤5ms",
}
PHONE = "13800138000"
CALLS = [
    ("ingest_document", "/documents", DOC, "doc_id"),
    ("tree_retrieve", "/retrieve", {"doc_id": "d", "query": "专线"}, "hits"),
    ("audit_bid_deviations", "/bid-audit", {"doc_id": "d"}, "items"),
    (
        "dispatch_sla_ticket",
        "/sla-dispatch",
        {"doc_id": "d", "ticket": "专线中断" + PHONE},
        "severity",
    ),
    ("redact_sensitive_text", "/pii-redact", {"text": PHONE}, "redacted_text"),
]


class Router:
    def __init__(self, prefix, lifespan):
        self.lifespan = lifespan
        self.routes = {}
        self.prefix = prefix

    def get(self, path):
        return lambda f: self.routes.setdefault(("GET", self.prefix + path), f)

    def post(self, path):
        return lambda f: self.routes.setdefault(("POST", self.prefix + path), f)

    def close(self):
        async def shutdown():
            async with self.lifespan(None):
                pass

        asyncio.run(shutdown())


class InterfaceTests(unittest.TestCase):
    def test_mcp(self):
        builder = GovDocumentTreeBuilder()
        self.addCleanup(builder.close)
        server = GovEntMCPServer(builder)
        requests = [("initialize", {}), ("tools/list", {})]
        requests.extend(
            ("tools/call", {"name": "govent_" + op, "arguments": args})
            for op, _, args, _ in CALLS
        )
        source = io.BytesIO()
        for i, (method, params) in enumerate(requests):
            raw = json.dumps(
                {"jsonrpc": "2.0", "id": i, "method": method, "params": params},
                ensure_ascii=False,
            ).encode("utf-8")
            if i % 2:
                source.write(
                    f"Content-Length: {len(raw)}\r\nContent-Type: application/json\r\n\r\n".encode(
                        "ascii"
                    )
                    + raw
                )
            else:
                source.write(raw + b"\n")
            if i == 0:
                source.write(
                    b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
                )
        source.seek(0)
        sink = io.BytesIO()
        server.serve(source, sink)
        self.assertNotIn(PHONE.encode("utf-8"), sink.getvalue())
        sink.seek(0)
        for i in range(len(requests)):
            line = sink.readline()
            if i % 2:
                self.assertTrue(line.startswith(b"Content-Length:"))
                self.assertEqual(sink.readline(), b"\r\n")
                line = sink.read(int(line.split(b":")[1]))
            msg = json.loads(line)
            self.assertEqual(msg["id"], i)
            result = msg["result"]
            if i == 0:
                self.assertIn("tools", result["capabilities"])
            elif i == 1:
                self.assertEqual(
                    {t["name"] for t in result["tools"]},
                    {"govent_" + row[0] for row in CALLS},
                )
            else:
                self.assertTrue(
                    json.loads(result["content"][0]["text"])[CALLS[i - 2][3]]
                )
        self.assertEqual(sink.read(), b"")

    def test_stdio_errors(self):
        out = subprocess.run(
            [sys.executable, "-m", "pageindex.govent.mcp_server"],
            input='bad\n{"jsonrpc":"2.0","method":"unknown","id":0}\n',
            capture_output=True,
            encoding="utf-8",
            cwd=Path(__file__).resolve().parents[2],
            check=True,
        )
        self.assertEqual(
            [json.loads(line)["error"]["code"] for line in out.stdout.splitlines()],
            [-32700, -32601],
        )

    def test_http(self):
        app = SimpleNamespace()

        def include(router):
            app.router = router

        app.include_router = include
        web = SimpleNamespace(
            APIRouter=Router, FastAPI=lambda **kw: app, HTTPException=ValueError
        )
        with patch.dict(sys.modules, fastapi=web):
            router = create_govent_app().router
        self.addCleanup(router.close)
        base = "/api/govent"
        for op, path, args, key in CALLS:
            result = router.routes["POST", base + path](args)
            self.assertTrue(result[key])
            self.assertNotIn(PHONE, json.dumps(result))
        self.assertEqual(router.routes["GET", base + "/health"]()["status"], "ok")
        self.assertEqual(router.routes["GET", base + "/stats"]()["documents"], 1)
        self.assertTrue(
            router.routes["GET", base + "/documents/{doc_id}/tree"]("d")["tree"]
        )
        with self.assertRaises(ValueError):
            router.routes["POST", base + "/sla-dispatch"](
                dict(CALLS[3][2], restore_for_internal_bss=True)
            )

    def test_missing_fastapi(self):
        with (
            patch.dict(sys.modules, fastapi=None),
            self.assertRaisesRegex(ImportError, "fastapi"),
        ):
            create_govent_router()

    def test_lazy(self):
        surface = Path(__file__).parents[1] / "test_package_surface.py"
        tree = ast.parse(surface.read_text(encoding="utf-8"))
        test = next(
            f
            for f in tree.body
            if getattr(f, "name", None) == "test_import_pageindex_is_lazy"
        )
        probe = ast.literal_eval(test.body[0].value)
        for code, expected in [
            (probe, ["clean", "function"]),
            (
                "import sys,pageindex; assert 'pageindex.govent' not in sys.modules; print(pageindex.govent.__name__)",
                ["pageindex.govent"],
            ),
        ]:
            out = subprocess.run(
                [sys.executable, "-c", code],
                capture_output=True,
                encoding="utf-8",
                cwd=Path(__file__).resolve().parents[2],
                check=True,
            )
            self.assertEqual(out.stdout.split(), expected)
