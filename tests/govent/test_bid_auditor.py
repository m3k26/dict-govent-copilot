import unittest

from pageindex.govent import (
    DictProductCatalog,
    GovDocumentTreeBuilder,
    PointToPointDeviationAuditor,
    ProductCapability,
)


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.builder = GovDocumentTreeBuilder()
        self.addCleanup(self.builder.close)
        self.auditor = PointToPointDeviationAuditor(self.builder)

    def test_normalization(self):
        self.builder.build_text(
            "d",
            "分包一：OTN\n★带宽≥10000Mbps，时延≤5ms，可用率≥99.99%\n▲恢复时间不超过1小时\n★带宽>10Gbps\n分包二：云\n同类业绩合同额不低于2000万元",
        )
        report = self.auditor.audit("d")
        self.assertEqual(
            [i.label for i in report.items], ["无偏离", "正偏离", "负偏离", "无偏离"]
        )
        self.assertEqual(report.risks, [report.items[2]])
        self.assertIn("OTN", report.risks[0].remediation)
        self.assertEqual(len(self.auditor.audit("d", "分包一").items), 3)

    def test_tags(self):
        self.builder.build_text(
            "d",
            "★鲲鹏920+麒麟V10+达梦DM8+国密SM4\n海光+统信UOS+OceanBase+SM2/3/4\n▲飞腾+人大金仓\n★具备CMMI5资质",
        )
        report = self.auditor.audit("d")
        self.assertEqual(
            [i.deviation for i in report.items],
            ["ZERO_DEVIATION"] * 2 + ["NEGATIVE_DEVIATION"] * 2,
        )
        self.assertIn("支持 SM4", report.items[0].evidence)
        self.assertEqual(len(report.risks), 1)
        self.assertIn("资质", report.risks[0].remediation)

    def test_inherited_family_and_inline_markers(self):
        self.builder.build_text(
            "d",
            "分包一：政务云\n★CPU至少192核 ▲存储至少20TB\n分包二：SD-WAN\n★带宽≥5Gbps",
        )
        report = self.auditor.audit("d")
        self.assertEqual(
            [i.label for i in report.items], ["负偏离", "正偏离", "负偏离"]
        )
        self.assertIn("专属云", report.items[0].product)
        self.assertIn("SD-WAN", report.items[2].product)

    def test_custom(self):
        catalog = DictProductCatalog([])
        catalog.register(
            ProductCapability(
                "专属云",
                {"鲲鹏", "麒麟", "达梦"},
                {"storage": (1024, "GB"), "cpu_cores": (64, "核")},
            )
        )
        self.builder.build_text("d", "★鲲鹏CPU至少64核，存储≥1TB\n★麒麟+达梦+SM4")
        report = PointToPointDeviationAuditor(self.builder, catalog).audit("d")
        self.assertEqual([i.label for i in report.items], ["无偏离", "负偏离"])
        self.assertIn("缺少 SM4", report.risks[0].evidence)
