"""Run with python -m pageindex.govent.mcp_server [--db PATH]."""

import argparse
import json
import sys
from contextlib import closing

from .api import OPERATIONS, GovEntService, schema
from .tree_builder import GovDocumentTreeBuilder

_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_TOOLS = {"govent_" + op: op for op in OPERATIONS}


def error(code, message, request_id=None):
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


class GovEntMCPServer:
    def __init__(self, builder):
        self.service = GovEntService(builder)

    def handle(self, request):
        if (
            not isinstance(request, dict)
            or request.get("jsonrpc") != "2.0"
            or not isinstance(request.get("method"), str)
        ):
            return error(-32600, "Invalid Request")
        if "id" not in request:
            return None
        rid = request["id"]
        if type(rid) not in (int, str, type(None)):
            return error(-32600, "Invalid Request")
        method = request["method"]
        params = request.get("params", {})
        if not isinstance(params, dict):
            return error(-32602, "Invalid params", rid)
        if method == "initialize":
            version = params.get("protocolVersion")
            result = {
                "protocolVersion": version if version in _VERSIONS else _VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "govent", "version": "1.0.0"},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": name,
                        "description": OPERATIONS[op][1],
                        "inputSchema": schema(op),
                    }
                    for name, op in _TOOLS.items()
                ]
            }
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in _TOOLS:
                return error(-32602, "Unknown tool", rid)
            try:
                data = self.service.call(_TOOLS[name], params.get("arguments", {}))
            except (KeyError, ValueError):
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "result": {
                        "isError": True,
                        "content": [
                            {
                                "type": "text",
                                "text": "Check arguments, document ID and contract terms.",
                            }
                        ],
                    },
                }
            result = {
                "content": [
                    {"type": "text", "text": json.dumps(data, ensure_ascii=False)}
                ],
                "structuredContent": data,
                "isError": False,
            }
        else:
            return error(-32601, "Method not found", rid)
        return {"jsonrpc": "2.0", "id": rid, "result": result}

    def serve(self, source, sink):
        """Read binary stdio. Reply using the framing of each request."""
        while line := source.readline():
            if not line.strip():
                continue
            framed = line.lower().startswith(b"content-length:")
            try:
                if framed:
                    size = int(line.partition(b":")[2])
                    if not 0 < size <= 64 * 1024 * 1024:
                        raise ValueError
                    while source.readline().strip():
                        pass
                    line = source.read(size)
                    if len(line) != size:
                        raise ValueError
                request = json.loads(line.decode("utf-8"))
            except (ValueError, RecursionError):
                response = error(-32700, "Parse error")
            else:
                try:
                    response = self.handle(request)
                except Exception:  # noqa: BLE001 - isolate requests and keep raw errors local
                    response = error(-32603, "Internal error", request.get("id"))
            if response is None:
                continue
            body = json.dumps(
                response, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            if framed:
                sink.write(
                    f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
                )
            else:
                sink.write(body + b"\n")
            sink.flush()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=":memory:")
    args = parser.parse_args()
    with closing(GovDocumentTreeBuilder(args.db)) as builder:
        GovEntMCPServer(builder).serve(sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
