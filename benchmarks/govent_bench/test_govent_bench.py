"""Direct execution and unittest discovery need no PYTHONPATH."""

import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pypdf import PdfReader
from benchmarks.govent_bench.corpus import documents, generate_corpus
from benchmarks.govent_bench.dataset import AUDITS, QUESTIONS, TICKETS
from benchmarks.govent_bench.run_benchmark import MODES, ranked_scores, run_benchmark
from pageindex.govent.tree_builder import GovDocumentTreeBuilder
from pageindex.govent.tree_retriever import TreeGuidedHybridRetriever


class BenchmarkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = run_benchmark()

    def test_round_trip(self):
        with TemporaryDirectory() as tmp, closing(GovDocumentTreeBuilder()) as builder:
            sources = dict(documents())
            files = generate_corpus(tmp)
            self.assertEqual(len(set(files)), 18)
            self.assertEqual(sum(p.suffix == ".pdf" for p in files), 3)
            for path, copy in zip(
                files, generate_corpus(Path(tmp) / "second"), strict=True
            ):
                with self.subTest(path=path.name):
                    self.assertEqual(path.read_bytes(), copy.read_bytes())
                    doc = builder.build_file(path)
                    self.assertEqual(doc, builder.load(path.stem))
                    self.assertGreaterEqual(len(doc.tree), 3)
                    if path.suffix == ".pdf":
                        with path.open("rb") as stream:
                            pages = PdfReader(stream).pages
                            self.assertGreater(len(pages), 1)
                            self.assertEqual(
                                [p.extract_text().strip() for p in pages],
                                sources[path.name],
                            )
                        self.assertGreater(max(c.page_index for c in doc.clauses), 1)
                    else:
                        self.assertEqual(
                            "".join(doc.chunks), path.read_text(encoding="utf-8")
                        )
                        self.assertIn("## 第二章", doc.chunks[0])
            search = TreeGuidedHybridRetriever(builder)
            self.assertEqual(len(search.sweep_mandatory_clauses("city")), 24)
            hits = search.retrieve("city", "分包一投标保证金和履约保证金", 5)
            self.assertTrue(all(h["package_scope"] == "分包一" for h in hits))
            self.assertEqual(len({h["node_id"] for h in hits}), 5)
            self.assertEqual(ranked_scores(hits, ("18万元", "合同金额的5%"))[0], 1)

    def test_reproducible(self):
        self.assertEqual(list(map(len, (AUDITS, QUESTIONS, TICKETS))), [12] * 3)
        second = run_benchmark()
        for mode in MODES:
            self.assertGreater(second[mode].pop("AvgLatencyMs"), 0)
            self.assertEqual(
                second[mode],
                {k: v for k, v in self.results[mode].items() if k != "AvgLatencyMs"},
            )

    def test_quality(self):
        baseline, full = self.results[MODES[0]], self.results[MODES[-1]]
        for metric in (
            "MandatoryStarClauseRecall",
            "CrossPackagePrecision",
            "Recall@5",
        ):
            self.assertGreaterEqual(full[metric] - baseline[metric], 0.10, metric)
        for metric in (
            "MandatoryStarClauseRecall",
            "MarkedClauseRecall",
            "DeviationAuditAccuracy",
            "PIIRedactionRecall",
            "RestoreAccuracy",
        ):
            self.assertEqual(full[metric], 1.0, metric)
        self.assertEqual(full["PIIFalsePositiveRate"], 0.0)
        self.assertGreaterEqual(full["SLADispatchAccuracy"], 0.90)

    def test_ranking_duplicates(self):
        recall, mrr, ndcg = ranked_scores(
            [{"text": s} for s in ("x", "a", "a")], ("a", "b")
        )
        self.assertEqual((recall, mrr), (0.5, 0.5))
        self.assertAlmostEqual(ndcg, 0.3868528)


if __name__ == "__main__":
    unittest.main()
