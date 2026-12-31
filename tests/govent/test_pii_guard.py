import unittest

from pageindex.govent import GovEntPIIGuard


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.guard = GovEntPIIGuard()

    def test_all_types(self):
        cases = {
            "PHONE": ["13800138000", "010-12345678", "02087654321", "0755-12345678"],
            "ID_CARD": ["11010519491231002X", "440101199001011234"],
            "CREDIT_CODE": ["91350211M000100Y43", "911101081234567890"],
            "CIRCUIT_ID": ["GD-GZ-MPLS-20260108", "BJ-ZW-OTN-8812"],
            "GOV_IP": [
                "10.0.1.2/8",
                "172.16.0.0/12",
                "172.31.3.4",
                "192.168.1.1",
                "59.255.2.1/32",
            ],
            "BANK_ACCT": ["6222021234567890" + "1" * n for n in range(5)],
        }
        text = "，".join(v for group in cases.values() for v in group)
        masked, vault = self.guard.redact(text)
        self.assertEqual(
            masked,
            "，".join(
                f"<{k}_{i + 1}>"
                for k, group in cases.items()
                for i in range(len(group))
            ),
        )
        self.assertEqual(self.guard.restore(masked, vault), text)
        self.assertEqual(self.guard.redact(masked)[0], masked)
        self.assertEqual(self.guard.redact(text), (masked, vault))

    def test_collisions_and_labels(self):
        text = "<PHONE_1> 13800138000 13800138000\r\n电路编号: ZZ-X_01 专线代号：ABC777 电路代号: 12345678 专线编号: 01234"
        masked, vault = self.guard.redact(text)
        self.assertEqual(
            masked,
            "<PHONE_1> <PHONE_2> <PHONE_2>\r\n电路编号: <CIRCUIT_ID_1> 专线代号：<CIRCUIT_ID_2> 电路代号: <CIRCUIT_ID_3> 专线编号: <CIRCUIT_ID_4>",
        )
        self.assertEqual(self.guard.restore(masked, vault), text)
        self.assertNotIn("13800138000", repr(vault))

    def test_negative_controls(self):
        text = (
            "5.1.2.1 条款10.1.2.3 可用率≥99.99% ￥1,234,567.89 13800138000.50万元 "
            "人民币 12345678901234567890 1234567890123456元 172.32.1.1 172.15.0.1 10.256.0.1 8.8.8.8 10.2.3.4/33"
        )
        self.assertEqual(self.guard.redact(text)[0], text)
