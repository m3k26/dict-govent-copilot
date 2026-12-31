import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

from pageindex.govent import GovDocumentTreeBuilder
from pageindex.utils import create_node_mapping, get_node, get_node_path


class BuilderTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.builder = GovDocumentTreeBuilder(self.root / "db.sqlite")
        self.addCleanup(self.builder.close)

    def test_hierarchy_and_reload(self):
        source = self.root / "采购.md"
        titles = [
            "第五章 采购需求",
            "第一节 技术规范",
            "分包一：云",
            "一、计算",
            "（一）处理器",
            "1. 架构",
            "1.1 性能",
            "(1) ★鲲鹏CPU不少于64核",
        ]
        source.write_text(
            "# "
            + "\n".join(titles)
            + "\n分包二：网络\n▲时延≤5ms\n第七章 合同\n可用率≥99.99%",
            encoding="utf-8",
        )
        doc = self.builder.build_file(source)
        other = GovDocumentTreeBuilder(self.root / "db.sqlite")
        self.addCleanup(other.close)
        self.assertEqual(doc, other.load("采购"))
        mapping = create_node_mapping(doc.tree)
        self.assertIs(mapping["0007"], get_node(doc.tree, "0007"))
        self.assertEqual([n["title"] for n in get_node_path(doc.tree, "0007")], titles)
        first, second, third = doc.clauses
        self.assertEqual(first.breadcrumb, " > ".join(titles))
        self.assertEqual(
            (first.category, first.thresholds[0].metric), ("XINCHUANG", "cpu_cores")
        )
        self.assertEqual(
            [c.package_scope for c in doc.clauses], ["分包一", "分包二", "通用"]
        )
        self.assertEqual(second.priority, "IMPORTANT_TRIANGLE")
        self.assertEqual(third.category, "SLA_PENALTY")

    def test_pdf(self):
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        path = self.root / "rfp.pdf"
        canvas = Canvas(str(path))
        for lines in [
            ["第五章 技术规范", "分包一：政务云", "★鲲鹏处理器64核"],
            ["▲国密SM4", "分包二：网络", "★时延不超过5ms"],
        ]:
            canvas.setFont("STSong-Light", 12)
            for i, line in enumerate(lines):
                canvas.drawString(40, 760 - 25 * i, line)
            canvas.showPage()
        canvas.save()
        doc = self.builder.build_file(path)
        self.assertEqual(
            [(c.page_index, c.package_scope, c.priority) for c in doc.clauses],
            [
                (1, "分包一", "MANDATORY_STAR"),
                (2, "分包一", "IMPORTANT_TRIANGLE"),
                (2, "分包二", "MANDATORY_STAR"),
            ],
        )
        self.assertIn("国密", doc.clauses[1].text)
        self.assertIn("P.2", doc.clauses[-1].citation)

    def test_text(self):
        path = self.root / "投标.txt"
        path.write_text(
            "※同类业绩合同额至少1000万元\n【实质性条款】国产麒麟\n评分满分10分\nRTO<=30分钟",
            encoding="utf-8",
        )
        clauses = self.builder.build_file(path).clauses
        self.assertEqual(
            [c.category for c in clauses],
            ["QUALIFICATION", "XINCHUANG", "SCORING", "SLA_PENALTY"],
        )
        self.assertEqual([c.priority for c in clauses[:2]], ["MANDATORY_STAR"] * 2)

    def test_lazy(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys,pageindex; assert 'pageindex.govent' not in sys.modules; assert pageindex.govent.GovDocument",
            ],
            cwd=Path(__file__).resolve().parents[2],
            check=True,
        )
