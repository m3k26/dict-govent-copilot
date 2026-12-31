import unittest
from unittest.mock import patch

from pageindex.govent import (
    GovDocumentTreeBuilder,
    SLAComplianceEngine,
    WorkOrderDispatcher,
)
from pageindex.govent.sla_dispatcher import _severity

CONTRACT = """第七章 履约
## AAA级重保
业务可用率≥99.999%，5分钟内响应，RTO<=15min
违约赔付月费10%
## AA级关键业务
可用性99.99%，响应10分钟，恢复时限0.5小时
违约金为月费5%
## A级标准专线
可用率99.9%，响应30分钟，恢复2小时
超时扣减月费2%"""


class DispatchTests(unittest.TestCase):
    def setUp(self):
        builder = GovDocumentTreeBuilder()
        self.addCleanup(builder.close)
        self.doc = builder.build_text("contract", CONTRACT)
        self.engine = SLAComplianceEngine(builder)
        self.dispatch = WorkOrderDispatcher(self.engine).dispatch

    def test_contract(self):
        for i, (tier, availability, response, rto) in enumerate(
            [("AAA", 99.999, 5, 15), ("AA", 99.99, 10, 30), ("A", 99.9, 30, 120)]
        ):
            with self.subTest(tier=tier):
                spec = self.engine.lookup("contract", tier)
                self.assertEqual(
                    (
                        spec.availability,
                        spec.response_deadline_minutes,
                        spec.recovery_rto_minutes,
                    ),
                    (availability, response, rto),
                )
                penalty = self.doc.tree[0]["nodes"][i]["nodes"][-1]
                self.assertIn(penalty["breadcrumb"], spec.penalty_clause_ref)
                self.assertEqual(spec.penalty_clause_ref.count("[DOC:"), 1)
        with self.assertRaises(ValueError):
            self.engine.lookup("contract")

    def test_routes(self):
        for ticket, severity, team in [
            (
                "AAA级重保政务核心专线中断",
                "P0_CRITICAL",
                "云网运营中心(NOC专线与传输班组)",
            ),
            ("AA级5G MEC切片故障 AGV掉线", "P1_HIGH", "5G行业专网交付维护中心"),
            ("A级政务云DDoS攻击 WAF告警", "P1_HIGH", "网信安全与信创支撑中心"),
            ("AA级MPLS丢包时延升高", "P2_MAJOR", "云网运营中心(NOC专线与传输班组)"),
            (
                "A级信创政务云K8s扩容申请",
                "P3_NORMAL",
                "省云公司资源池运维组(政务云底座)",
            ),
        ]:
            with self.subTest(ticket=ticket):
                result = self.dispatch("contract", ticket)
                self.assertEqual(
                    (result.severity, result.primary_department), (severity, team)
                )
                if severity != "P2_MAJOR":
                    self.assertIn("政企客户经理(AM)", result.collaborating_departments)
                    self.assertIn(
                        "政企解决方案支撑经理(SM)", result.collaborating_departments
                    )

    def test_estimate_and_ambiguous_formula(self):
        result = self.dispatch(
            "contract", "AA级丢包", elapsed_minutes=31, monthly_fee_yuan=12345
        )
        self.assertEqual(result.estimated_penalty_yuan, "617.25")
        self.engine.builder.build_text(
            "complex",
            "AAA级 可用率99.999%，响应5分钟，恢复15分钟\n每超时30分钟，赔付月费10%",
        )
        result = self.dispatch(
            "complex", "专线中断", elapsed_minutes=47, monthly_fee_yuan=12000
        )
        self.assertIsNone(result.estimated_penalty_yuan)
        self.assertIn("每超时30分钟", result.penalty_clause_ref)

    def test_package_selection(self):
        self.engine.builder.build_text(
            "packages",
            "分包一\nAA级 可用率99.9%，响应5分钟，恢复15分钟，赔付300元\n分包二\nAA级 可用率99.99%，响应10分钟，恢复30分钟，赔付500元",
        )
        with self.assertRaises(ValueError):
            self.engine.lookup("packages", "AA")
        result = self.dispatch(
            "packages", "丢包", package_scope="分包二", elapsed_minutes=31
        )
        self.assertEqual(result.estimated_penalty_yuan, "500.00")
        self.assertNotIn("分包一", result.penalty_clause_ref)

    def test_countdown(self):
        result = self.dispatch(
            "contract", "AA级丢包", elapsed_minutes=26, responded_after_minutes=4
        )
        self.assertEqual(result.breach_risk_level, "HIGH")
        self.assertEqual(result.recovery_remaining_minutes, 4)
        result = self.dispatch("contract", "AA级丢包", elapsed_minutes=35)
        self.assertEqual(result.breach_risk_level, "BREACHED")
        for term in ("响应超时25分钟", "恢复超时5分钟", "月费5%"):
            self.assertIn(term, result.penalty_exposure)

    def test_mask_before_diagnosis(self):
        raw = "GD-GZ-OTN-1234 13800138000 10.1.1.1 11010519491231002X"
        with patch(
            "pageindex.govent.sla_dispatcher._severity", wraps=_severity
        ) as diagnose:
            result = self.dispatch("contract", raw, "AAA")
            self.assertEqual(diagnose.call_args.args[0], result.redacted_ticket)
            for value in raw.split():
                self.assertNotIn(value, repr(result))
        internal = self.dispatch("contract", raw, "AAA", restore_for_internal_bss=True)
        for i, value in enumerate(raw.split()):
            self.assertEqual(value in internal.customer_reply_template, i < 2)
            self.assertNotIn(value, internal.redacted_ticket)
