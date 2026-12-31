"""Run from any working directory with the repository interpreter."""

import json
import math
import re
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from benchmarks.govent_bench.corpus import generate_corpus, tender
from benchmarks.govent_bench.dataset import AUDITS, QUESTIONS, TICKETS, LIMITS, CONTROLS
from pageindex.govent.bid_auditor import PointToPointDeviationAuditor
from pageindex.govent.pii_guard import GovEntPIIGuard
from pageindex.govent.sla_dispatcher import WorkOrderDispatcher
from pageindex.govent.tree_builder import GovDocumentTreeBuilder
from pageindex.govent.tree_retriever import TreeGuidedHybridRetriever

MODES = ("baseline_flat_chunk", "tree_only_routing", "govent_dict_full")
LABELS = {"+": "正偏离", "=": "无偏离", "!": "负偏离", "-": "负偏离"}


def ranked_scores(hits, answers):
    # Binary relevance per rank, even when one chunk contains several answers.
    remaining = set(answers)
    ranks = []
    for i, hit in enumerate(hits, 1):
        found = {a for a in remaining if a in hit["text"]}
        if found:
            ranks.append(i)
            remaining -= found

    def dcg(indices):
        return sum(1 / math.log2(i + 1) for i in indices)

    return (
        1 - len(remaining) / len(answers),
        1 / ranks[0] if ranks else 0,
        dcg(ranks) / dcg(range(1, min(5, len(answers)) + 1)),
    )


def package_hits(doc, hits):
    """Count each distinct lot touched per hit, including mixed flat chunks."""
    source = "".join(doc.chunks)
    marks = list(re.finditer(r"(?m)^(?:#{2,3} )?(?:(分包[一二])：|第.章)", source))
    for hit in hits:
        if "package_scope" in hit:
            if hit["package_scope"] != "通用":
                yield hit["package_scope"]
            continue
        start = source.index(hit["text"])
        end = start + len(hit["text"])
        yield from sorted(
            {
                m[1]
                for i, m in enumerate(marks)
                if m[1]
                and m.start() < end
                and (i + 1 == len(marks) or marks[i + 1].start() > start)
            }
        )


def evaluate(builder, mode):
    full = mode == MODES[-1]
    search = TreeGuidedHybridRetriever(builder)
    auditor = PointToPointDeviationAuditor(builder)
    dispatch = WorkOrderDispatcher(builder)
    guard = GovEntPIIGuard()
    elapsed = 0
    stars, marked, decisions, scopes, rankings, sla, pii, fp, restored = (
        [] for _ in range(9)
    )
    for key, lot, labels in AUDITS:
        expected = [
            line
            for page in tender(key)
            if lot + "：" in page
            for line in page.splitlines()
            if line.startswith(("★", "▲"))
        ]
        if len(expected) != len(labels):
            raise ValueError((key, lot, expected))
        start = perf_counter_ns()
        if full:
            texts = [c.text for c in search.sweep_mandatory_clauses(key, lot)]
            items = auditor.audit(key, lot).items
        else:
            texts = [
                h["text"]
                for h in search.retrieve(
                    key, lot + " ★ ▲ 强制条款及信创技术指标", mode=mode
                )
            ]
        elapsed += perf_counter_ns() - start
        if full:
            predicted = {
                x.clause.text: (x.label, x.disqualification_risk) for x in items
            }
        for line, label in zip(expected, labels):
            found = any(line in t for t in texts)
            marked.append(found)
            if line.startswith("★"):
                stars.append(found)
            if full:
                decisions.append(predicted.get(line) == (LABELS[label], label == "!"))

    for key, query, answers in QUESTIONS:
        start = perf_counter_ns()
        hits = search.retrieve(key, query, mode=mode)
        elapsed += perf_counter_ns() - start
        lines = "".join(builder.load(key).chunks).splitlines()
        evidence = []
        for answer in answers:
            (line,) = [line for line in lines if answer in line]
            evidence.append(line)
        rankings.append(ranked_scores(hits, evidence))
        if query.startswith("分包"):
            scopes.extend(
                lot == query[:3] for lot in package_hits(builder.load(key), hits)
            )

    for key, event, minutes, responded, severity, team, others, risk, values in TICKETS:
        ticket = "，".join((event, *values, *CONTROLS))
        start = perf_counter_ns()
        if full:
            masked, vault = guard.redact(ticket)
            original = guard.restore(masked, vault)
            result = dispatch.dispatch(
                key, ticket, elapsed_minutes=minutes, responded_after_minutes=responded
            )
        else:
            search.retrieve(key, event + " SLA响应恢复违约", mode=mode)
        elapsed += perf_counter_ns() - start
        if full:
            restored.append(original == ticket and result.redacted_ticket == masked)
            pii.extend(
                v in vault.replacements.values() and v not in masked for v in values
            )
            fp.extend(v not in masked for v in CONTROLS)
            tier, response, rto, penalty = LIMITS[key]
            sla.append(
                (
                    result.severity,
                    result.primary_department,
                    set(result.collaborating_departments),
                    result.breach_risk_level,
                    result.tier,
                    result.response_deadline_minutes,
                    result.recovery_rto_minutes,
                    result.response_remaining_minutes,
                    result.recovery_remaining_minutes,
                )
                == (
                    severity,
                    team,
                    set(others),
                    risk,
                    tier,
                    response,
                    rto,
                    response - (minutes if responded is None else responded),
                    rto - minutes,
                )
                and penalty in result.penalty_clause_ref
                and "第三章" in result.penalty_clause_ref
            )

    def mean(values):
        return round(sum(values) / len(values), 6) if values else None

    recall, mrr, ndcg = map(mean, zip(*rankings))
    return {
        "MandatoryStarClauseRecall": mean(stars),
        "MarkedClauseRecall": mean(marked),
        "CrossPackagePrecision": mean(scopes),
        "Recall@5": recall,
        "MRR": mrr,
        "NDCG@5": ndcg,
        "DeviationAuditAccuracy": mean(decisions),
        "SLADispatchAccuracy": mean(sla),
        "PIIRedactionRecall": mean(pii),
        "PIIFalsePositiveRate": mean(fp),
        "RestoreAccuracy": mean(restored),
        "AvgLatencyMs": round(
            elapsed / 1e6 / (len(AUDITS) + len(QUESTIONS) + len(TICKETS)), 4
        ),
    }


def run_benchmark():
    with TemporaryDirectory() as directory, closing(
        GovDocumentTreeBuilder()
    ) as builder:
        for path in generate_corpus(directory):
            builder.build_file(path)
        return {mode: evaluate(builder, mode) for mode in MODES}


def markdown(results):
    lines = [
        "# 政企 DICT 离线消融评测",
        "",
        "18 份合成文档（3 PDF、15 Markdown），A/B/C 各 12 题。",
        "",
        "| 指标 | " + " | ".join(MODES) + " |",
        "|---|---:|---:|---:|",
    ]
    for metric in results[MODES[0]]:
        row = [results[m][metric] for m in MODES]
        lines.append(
            "| "
            + metric
            + " | "
            + " | ".join("—" if v is None else str(v) for v in row)
            + " |"
        )
    lines.extend(
        [
            "",
            "## 统计口径",
            "",
            "- A 按分包逐条微平均。分别计完整星号句、全部星号及三角句，前两组取前五条，完整组不限条数。偏离须同时命中中文标签和废标预警。",
            "- B 按题平均。Recall@5 计算标注证据完整句覆盖率，MRR 使用前五条内首次命中倒数。NDCG@5 每个新增证据的结果记一次，理想排序每条证据各占一位。分包精度按前五条涉及的分包计，混包各计一次，通用段不计。",
            "- C 逐票核对等级、主协办、风险、双时限与剩余分钟数、赔付出处。脱敏召回按24个敏感值计，误报按48个非敏感对照计，复原按整票计。",
            "- — / JSON null 表示该组没有相应工具。C 的检索组仅查询合同，完整组另做独立脱敏复原及派单。耗时为36题平均墙钟毫秒，排除建库和判分，工作量不同，随机器负载波动。",
        ]
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    results = run_benchmark()
    base = ROOT / "docs" / "GOVENT_BENCHMARK_REPORT"
    base.with_suffix(".json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    base.with_suffix(".md").write_text(markdown(results), encoding="utf-8")
    print(json.dumps(results, indent=2))
