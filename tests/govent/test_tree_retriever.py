import unittest

from pageindex.govent import (
    GovDocumentTreeBuilder,
    LocalGovEntDenseEmbedder,
    OkapiBM25,
    TreeGuidedHybridRetriever,
)


class RetrievalTest(unittest.TestCase):
    def setUp(self):
        self.builder = GovDocumentTreeBuilder()
        self.addCleanup(self.builder.close)
        self.search = TreeGuidedHybridRetriever(self.builder)

    def test_packages_and_modes(self):
        self.builder.build_text(
            "rfp",
            "第五章 采购需求\n分包一：云\n5.1.2 接入\n★接入带宽1Gbps\n分包二：视频\n★接入带宽10Gbps",
        )
        query = "分包一接入带宽"
        flat = self.search.retrieve("rfp", query, mode="baseline_flat_chunk")[0]
        self.assertIn("10Gbps", flat["text"])
        self.assertNotIn("breadcrumb", flat)
        full = self.search.retrieve("rfp", query)
        self.assertEqual([h["text"] for h in full], ["★接入带宽1Gbps"])
        self.assertIn("第五章 采购需求 > 分包一：云 > 5.1.2", full[0]["citation"])
        tree = self.search.retrieve("rfp", "分包二带宽", mode="tree_only_routing")
        self.assertNotIn("priority", tree[0])
        self.assertEqual(tree[0]["package_scope"], "分包二")

    def test_sweep(self):
        stars = [f"{i}. ★要求{i}" for i in range(1, 16)]
        self.builder.build_text(
            "d", "分包一\n" + "\n".join(stars) + "\n分包二\n▲时延\n※资质"
        )
        self.assertEqual(
            [c.text for c in self.search.sweep_mandatory_clauses("d", "分包一")], stars
        )
        self.assertEqual(len(self.search.sweep_mandatory_clauses("d")), 17)
        self.assertEqual(len(self.search.retrieve("d", "要求")), 5)

    def test_routing_and_rankers(self):
        self.builder.build_text(
            "d",
            "第一章 商务\n投标保证金2万元\n第二章 合同\n履约保证金5万元\n第三章 评分\n商务评分20分\n第四章 技术\n带宽100Mbps",
        )
        self.assertEqual(
            self.search.retrieve("d", "履约保证金", 1)[0]["text"], "履约保证金5万元"
        )
        self.assertEqual(len(LocalGovEntDenseEmbedder().embed("时延")), 384)
        a, b = OkapiBM25(["带宽", "时延"]).scores("时延")
        self.assertGreater(b, a)
