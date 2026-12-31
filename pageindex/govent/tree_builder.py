"""Outline parsing and atomic, document-level SQLite snapshots."""

import json
import re
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .models import GovDocument, TenderClause, Threshold, TreeSectionNode

NUM = r"[零〇一二三四五六七八九十百千万\d]+"
PACKAGE = re.compile(rf"分包\s*({NUM})")
MARK = re.compile(r"★|※|【实质性条款】|▲")
LEVELS = [
    rf"第\s*{NUM}\s*章",
    rf"第\s*{NUM}\s*节",
    PACKAGE.pattern,
    rf"{NUM}、",
    r"[（(][一二三四五六七八九十百]+[)）]",
    r"\d+[.．](?!\d)",
    r"\d+(?:[.．]\d+)+",
    r"[（(]\d+[)）]",
]
XC = [
    "鲲鹏",
    "海光",
    "飞腾",
    "龙芯",
    "麒麟",
    "统信UOS",
    "达梦",
    "OceanBase",
    "人大金仓",
    "东方通",
    "国密",
    "SM2",
    "SM3",
    "SM4",
]
QUAL = ["等保三级", "云服务安全评估", "CMMI5", "通信工程总承包", "ISO9001", "ISO27001"]
TECH = [
    "OTN",
    "MPLS-VPN",
    "SD-WAN",
    "UPF",
    "MEC",
    "MSSP",
    "智算",
    "双路由",
    "防爆",
    "5G",
    "下沉",
    "政务云",
]


def tags(text):
    compact = re.sub(r"\s+", "", text.upper()).replace("统信UOS", "统信")
    compact = compact.replace("统信", "统信UOS").replace("政务专属云", "政务云")
    compact = re.sub(r"(?<!统信)UOS", "统信UOS", compact)
    compact = re.sub(r"5G(?=BPS|BIT/S|B\b)", "5 G", compact)
    compact = re.sub(r"等保(?:第)?(?:3|三)级", "等保三级", compact)
    compact = compact.replace("通信工程施工总承包", "通信工程总承包")
    compact = re.sub(r"SM2[/、]3[/、]4", "SM2 SM3 SM4", compact)
    return [t for t in XC + QUAL + TECH if t.upper() in compact]


def category(text):
    required = tags(text)
    if re.search(r"评分|评标|分值|得\d+分|满分", text):
        return "SCORING"
    if set(QUAL).intersection(required) or re.search(
        "资格|资质|业绩|合同额|证书", text
    ):
        return "QUALIFICATION"
    if set(XC).intersection(required) or "信创" in text:
        return "XINCHUANG"
    if re.search("可用|响应|恢复|违约|赔付|SLA|RTO", text, re.IGNORECASE):
        return "SLA_PENALTY"
    return "TECHNICAL"


QUANTITY = re.compile(
    r"(\d+(?:\.\d+)?)\s*(Gbps|Mbps|Gbit/s|Mbit/s|ms|毫秒|%|％|核|TB|GB|分钟|min|小时|百万元|万元|元)",
    re.IGNORECASE,
)
DEFAULTS = {
    "ms": "latency",
    "毫秒": "latency",
    "%": "availability",
    "核": "cpu_cores",
    "tb": "storage",
    "gb": "storage",
    "分钟": "rto_minutes",
    "min": "rto_minutes",
    "小时": "rto_minutes",
    "万元": "project_experience_million",
    "百万元": "project_experience_million",
    "元": "project_experience_million",
}
OPS = {
    "<=": r"≤|<=|不超过|不高于|不大于|至多|最多|以内|以下",
    ">=": r"≥|>=|不少于|不低于|不小于|至少|达到|以上",
    "<": r"<|小于|低于|少于",
    ">": r">|大于|高于|超过",
    "=": r"=",
}


def thresholds(text):
    start = 0
    for match in QUANTITY.finditer(text):
        prefix = text[start : match.start()]
        start = match.end()
        value, unit = match.groups()
        unit = unit.replace("％", "%")
        metric = DEFAULTS.get(unit.lower(), "bandwidth")
        # Only refine ambiguous units with context from this quantity.
        if metric == "availability" and "丢包" in prefix:
            metric = "packet_loss"
        if (
            metric == "rto_minutes"
            and "响应" in prefix
            and not re.search("恢复|RTO", prefix, re.IGNORECASE)
        ):
            metric = "response_minutes"
        if metric == "project_experience_million":
            if re.search("违约|赔偿", prefix):
                metric = "penalty"
            elif "保证金" in prefix:
                metric = "bond"
        direction = (
            "<="
            if metric in ("latency", "packet_loss", "response_minutes", "rto_minutes")
            else ">="
        )
        context = prefix + (re.match(r"\s*(以上|以下|以内)?", text[start:])[0])
        op = next(
            (op for op, pattern in OPS.items() if re.search(pattern, context)),
            direction,
        )
        yield Threshold(metric, op, float(value), unit)


def split_requirements(line):
    """Keep the numbering before the first marker and split subsequent items."""
    start = 0
    previous = None
    for marker in MARK.finditer(line):
        if previous and line[previous.end() : marker.start()].strip():
            yield line[start : marker.start()].strip()
            start = marker.start()
        previous = marker
    yield line[start:].strip()


def level_of(line, markdown):
    clean = MARK.sub("", line).strip()
    for i, pattern in enumerate(LEVELS, 1):
        match = re.match(pattern, clean)
        if match:
            if i == 7:
                return i + len(re.findall("[.．]", match[0])) - 1
            return 50 if i == 8 else i
    return markdown or 100


class GovDocumentTreeBuilder:
    def __init__(self, db_path=":memory:", *, check_same_thread=True):
        self.db = sqlite3.connect(db_path, check_same_thread=check_same_thread)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS govent_docs(id TEXT PRIMARY KEY, snapshot TEXT NOT NULL)"
        )

    def close(self):
        self.db.close()

    def load(self, doc_id):
        row = self.db.execute(
            "SELECT snapshot FROM govent_docs WHERE id=?", (doc_id,)
        ).fetchone()
        if row is None:
            raise KeyError(doc_id)
        data = json.loads(row[0])
        for c in data["clauses"]:
            c["thresholds"] = [Threshold(**t) for t in c["thresholds"]]
        data["clauses"] = [TenderClause(**c) for c in data["clauses"]]
        return GovDocument(**data)

    def build_file(self, path, doc_id=None):
        path = Path(path)
        if path.suffix.lower() == ".pdf":
            from pypdf import PdfReader

            with path.open("rb") as stream:
                text = "\f".join(
                    page.extract_text() or "" for page in PdfReader(stream).pages
                )
        elif path.suffix.lower() in (".txt", ".md", ".markdown"):
            text = path.read_text(encoding="utf-8")
        else:
            raise ValueError(path.suffix)
        return self.build_text(doc_id or path.stem, text, path.stem)

    def build_text(self, doc_id, text, title=None):
        tree, stack, ordered = [], [], []
        for page, content in enumerate(text.split("\f"), 1):
            for raw in content.splitlines():
                raw = raw.strip().lstrip("\ufeff").replace("**", "")
                markdown = len(raw) - len(raw.lstrip("#"))
                raw = re.sub(r"^(?:#+|[-*+]\s+)\s*", "", raw)
                for line in split_requirements(raw):
                    if not line:
                        continue
                    level = level_of(line, markdown)
                    while stack and stack[-1][0] >= level:
                        stack.pop()
                    parent = stack[-1][1] if stack else None
                    scope = parent["package_scope"] if parent else "通用"
                    package = PACKAGE.match(line)
                    if package:
                        scope = "分包" + package[1]
                    heading = line if level < 100 else line[:48]
                    path = (parent["breadcrumb"] + " > " if parent else "") + heading
                    node = asdict(
                        TreeSectionNode(
                            f"{len(ordered):04d}", heading, page, line, path, scope
                        )
                    )
                    (parent["nodes"] if parent else tree).append(node)
                    ordered.append((level, node))
                    stack.append((level, node))
        clauses = []
        for level, node in ordered:
            line = node["text"]
            marker = MARK.search(line)
            values = list(thresholds(line))
            if (
                not marker
                and not values
                and (node["nodes"] or (level <= 3 and not tags(line)))
            ):
                continue
            priority = "STANDARD"
            if marker:
                priority = (
                    "IMPORTANT_TRIANGLE" if marker[0] == "▲" else "MANDATORY_STAR"
                )
            kind = category(line)
            if kind == "TECHNICAL":
                kind = category(node["breadcrumb"])
            clauses.append(
                TenderClause(
                    doc_id,
                    node["node_id"],
                    line,
                    node["page_index"],
                    node["breadcrumb"],
                    node["package_scope"],
                    priority,
                    kind,
                    values,
                    tags(line),
                )
            )
        doc = GovDocument(
            doc_id,
            title or doc_id,
            tree,
            clauses,
            [text[i : i + 280] for i in range(0, len(text), 280)],
        )
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO govent_docs VALUES (?,?)",
                (doc_id, json.dumps(asdict(doc), ensure_ascii=False)),
            )
        return doc
