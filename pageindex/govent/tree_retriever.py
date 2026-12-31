"""Deterministic offline routing, sparse retrieval and feature hashing."""

import math
import re
from collections import Counter
from hashlib import blake2b
from itertools import zip_longest

from .tree_builder import PACKAGE, category, tags


def tokens(text):
    terms = tags(text)
    for word in re.findall(
        r"[\u3400-\u9fff]+|[a-z0-9]+(?:[.-][a-z0-9]+)*|[★▲]", text.lower()
    ):
        if "\u3400" <= word[0] <= "\u9fff":
            terms.extend(word)
            terms.extend(word[i : i + 2] for i in range(len(word) - 1))
        else:
            terms.append(word)
    return terms


class OkapiBM25:
    def __init__(self, texts):
        self.docs = [Counter(tokens(t)) for t in texts]
        self.avg = sum(d.total() for d in self.docs) / max(1, len(self.docs)) or 1
        df = Counter(term for d in self.docs for term in d)
        self.idf = {
            term: math.log1p((len(self.docs) - n + 0.5) / (n + 0.5))
            for term, n in df.items()
        }

    def scores(self, query):
        terms = set(tokens(query))
        result = []
        for doc in self.docs:
            k = 1.5 * (0.25 + 0.75 * doc.total() / self.avg)
            result.append(
                sum(
                    self.idf[t] * doc[t] * 2.5 / (doc[t] + k)
                    for t in sorted(terms)
                    if doc[t]
                )
            )
        return result


class LocalGovEntDenseEmbedder:
    """Signed random projection of lexical and domain synonym features."""

    dimension = 384

    def embed(self, text):
        vector = [0.0] * self.dimension
        for alias, canonical in [
            ("延迟", "时延"),
            ("恢复时间", "RTO"),
            ("专用网络", "专网"),
            ("国产化", "信创"),
            ("处理器", "CPU"),
        ]:
            text = text.replace(alias, canonical)
        for term in tokens(text):
            digest = blake2b(term.encode("utf-8"), digest_size=16).digest()
            for i in range(0, 16, 2):
                index = int.from_bytes(digest[i : i + 2], "little")
                vector[index % self.dimension] += 1 if index < 32768 else -1
        norm = math.sqrt(sum(x * x for x in vector)) or 1
        return [x / norm for x in vector]


def hybrid(query, texts):
    encoder = LocalGovEntDenseEmbedder()
    q = encoder.embed(query)
    dense = [sum(x * y for x, y in zip(q, encoder.embed(t))) for t in texts]
    scores = [0.0] * len(texts)
    for ranking in (OkapiBM25(texts).scores(query), dense):
        for rank, index in enumerate(
            sorted(range(len(texts)), key=ranking.__getitem__, reverse=True), 1
        ):
            scores[index] += 1 / (60 + rank)
    return scores


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node["nodes"])


class TreeGuidedHybridRetriever:
    def __init__(self, builder):
        self.builder = builder

    def sweep_mandatory_clauses(self, doc_id, package_scope=None):
        return [
            c
            for c in self.builder.load(doc_id).clauses
            if c.priority != "STANDARD"
            and (not package_scope or c.package_scope == package_scope)
        ]

    def retrieve(
        self, doc_id, query, top_k=5, package_scope=None, mode="govent_dict_full"
    ):
        doc = self.builder.load(doc_id)
        if top_k <= 0:
            return []
        if mode == "baseline_flat_chunk":
            scores = hybrid(query, doc.chunks)
            return sorted(
                [
                    {"text": t, "score": s, "doc_id": doc_id}
                    for t, s in zip(doc.chunks, scores)
                ],
                key=lambda h: -h["score"],
            )[:top_k]
        if mode not in ("tree_only_routing", "govent_dict_full"):
            raise ValueError(mode)
        package = PACKAGE.search(query)
        scope = package_scope or ("分包" + package[1] if package else None)
        query = PACKAGE.sub("", query)
        intent = category(query)
        full = mode == "govent_dict_full"
        # Give separate commercial and technical intents room in one top-k.
        parts = re.split(r"以及|和|(?<!涉)及(?!时)", query)
        if (
            full
            and top_k > 1
            and len(parts) == 2
            and all(len(p.strip()) >= 3 for p in parts)
        ):
            lists = [self.retrieve(doc_id, part, top_k, scope, mode) for part in parts]
            merged = {}
            for pair in zip_longest(*lists):
                for hit in pair:
                    if hit is not None:
                        merged.setdefault(hit["node_id"], hit)
            return list(merged.values())[:top_k]

        clauses = {c.node_id: c for c in doc.clauses} if full else {}
        terms = set(tokens(query))

        def route(path):
            words = set(tokens(path))
            return len(terms & words) / math.sqrt(max(1, len(words) * len(terms)))

        groups = {}
        for node in walk(doc.tree):
            if scope and node["package_scope"] != scope:
                continue
            clause = clauses.get(node["node_id"])
            if node["nodes"] and not clause:
                continue
            path = node["breadcrumb"]
            parent = path.rpartition(" > ")[0]
            key = parent or node["package_scope"]
            groups.setdefault(key, []).append((node, clause))

        def relevance(key):
            bonus = (
                any(c and c.category == intent for _, c in groups[key])
                and intent != "TECHNICAL"
            )
            return (
                route(key)
                + 0.35 * bonus
                + 0.3 * max(route(n["title"]) for n, _ in groups[key])
            )

        ranked = sorted(groups, key=relevance, reverse=True)
        hits = []
        # Compute separate corpus statistics for selected subtrees and fallback.
        for keys, penalty in ((ranked[:3], 1), (ranked[3:], 0.65)):
            rows = [(key, n, c) for key in keys for n, c in groups[key]]
            scores = (
                hybrid(query, [n["text"] for _, n, _ in rows])
                if full
                else [0] * len(rows)
            )
            for (key, n, c), score in zip(rows, scores):
                path = n["breadcrumb"]
                if full:
                    score += 0.007 * route(key)
                    if c:
                        # Prefer stated limits over blank response forms.
                        if c.thresholds and re.search(
                            "金额|保证金|比例|时限|多少|带宽", query
                        ):
                            score += 0.004 * route(n["text"])
                        score += 0.004 * (
                            c.category == intent and intent != "TECHNICAL"
                        ) + 0.001 * (c.priority != "STANDARD")
                else:
                    score = route(path)
                hit = {
                    "doc_id": doc_id,
                    "node_id": n["node_id"],
                    "text": n["text"],
                    "page_index": n["page_index"],
                    "breadcrumb": path,
                    "package_scope": n["package_scope"],
                    "score": penalty * score,
                    "citation": f"[DOC:{doc_id} | NODE:{n['node_id']} | {path} | P.{n['page_index']}]",
                }
                if c:
                    hit.update(priority=c.priority, category=c.category, clause=c)
                hits.append(hit)
            if len(hits) >= top_k and any(
                terms.intersection(tokens(h["text"])) for h in hits
            ):
                break
        return sorted(hits, key=lambda h: -h["score"])[:top_k]
