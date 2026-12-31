"""Compare each requirement against a single evidenced product configuration."""

import operator
from decimal import Decimal

from .models import BidAuditReport, DeviationItem, ProductCapability
from .tree_builder import TECH, tags


def standard_products():
    return [
        ProductCapability(
            "政企OTN/MPLS-VPN双路由精品专线",
            {"OTN", "MPLS-VPN", "双路由"},
            {
                "bandwidth": (10, "Gbps"),
                "latency": (5, "ms"),
                "availability": (99.99, "%"),
                "rto_minutes": (30, "分钟"),
                "response_minutes": (5, "分钟"),
            },
        ),
        ProductCapability(
            "SD-WAN云网快线",
            {"SD-WAN"},
            {
                "bandwidth": (1, "Gbps"),
                "latency": (15, "ms"),
                "availability": (99.9, "%"),
            },
        ),
        ProductCapability(
            "信创政务专属云底座",
            {
                "政务云",
                "鲲鹏",
                "海光",
                "麒麟",
                "统信UOS",
                "达梦",
                "OceanBase",
                "国密",
                "SM2",
                "SM3",
                "SM4",
            },
            {
                "cpu_cores": (128, "核"),
                "storage": (100, "TB"),
                "availability": (99.99, "%"),
            },
        ),
        ProductCapability(
            "5G尊享专网UPF/MEC下沉",
            {"UPF", "MEC", "5G", "下沉"},
            {"latency": (10, "ms"), "bandwidth": (1, "Gbps")},
        ),
        ProductCapability(
            "政企等保三级MSSP安全托管",
            {"MSSP", "等保三级"},
            {"response_minutes": (10, "分钟")},
        ),
        ProductCapability(
            "智算训推一体机",
            {"智算", "海光"},
            {"cpu_cores": (256, "核"), "storage": (50, "TB")},
        ),
        ProductCapability(
            "省级运营商资质证照池",
            {"等保三级", "云服务安全评估", "通信工程总承包", "ISO9001", "ISO27001"},
            {"project_experience_million": (20, "百万元")},
        ),
    ]


class DictProductCatalog:
    """Illustrative capabilities. Supply verified products for a live bid."""

    def __init__(self, products=None):
        self.products = {}
        for product in standard_products() if products is None else products:
            self.register(product)

    def register(self, product):
        self.products[product.name] = product


UNITS = {
    "gbps": ("rate", 1000),
    "mbps": ("rate", 1),
    "gbit/s": ("rate", 1000),
    "mbit/s": ("rate", 1),
    "ms": ("time", 1),
    "毫秒": ("time", 1),
    "分钟": ("time", 60000),
    "min": ("time", 60000),
    "小时": ("time", 3600000),
    "万元": ("money", 10000),
    "百万元": ("money", 1000000),
    "元": ("money", 1),
    "gb": ("storage", 1),
    "tb": ("storage", 1024),
    "%": ("percent", 1),
    "核": ("cores", 1),
}
OPS = {
    "<=": operator.le,
    "<": operator.lt,
    ">=": operator.ge,
    ">": operator.gt,
    "=": operator.eq,
}
LABELS = {
    "POSITIVE_DEVIATION": "正偏离",
    "ZERO_DEVIATION": "无偏离",
    "NEGATIVE_DEVIATION": "负偏离",
}


def compare(product, clause):
    missing = set(clause.required_tags) - product.tags
    evidence = ["缺少 " + tag for tag in sorted(missing)]
    evidence.extend(
        "支持 " + tag for tag in clause.required_tags if tag in product.tags
    )
    failures = len(missing)
    better = False
    for t in clause.thresholds:
        required = f"{t.metric} {t.operator} {t.value:g}{t.unit}"
        if t.metric not in product.metrics:
            failures += 1
            evidence.append("缺少指标 " + required)
            continue
        value, unit = product.metrics[t.metric]
        dim, factor = UNITS.get(unit.lower(), (None, 0))
        target_dim, target_factor = UNITS[t.unit.lower()]
        actual = Decimal(str(value)) * factor
        target = Decimal(str(t.value)) * target_factor
        passed = dim == target_dim and OPS[t.operator](actual, target)
        failures += int(not passed)
        better |= passed and actual != target
        evidence.append(
            f"{required}，产品 {value}{unit}，" + ("满足" if passed else "未满足")
        )
    if not evidence:
        failures += 1
        evidence.append("缺少可核验的指标或资质")
    return failures, better, evidence


def advice(c):
    if c.category == "QUALIFICATION":
        return "核验资质原件及合同金额，招标允许时联合具备专项资质的生态伙伴投标"
    if c.category == "XINCHUANG":
        return "申请信创资源池适配测试并补齐芯片、系统、数据库及国密认证材料"
    if {"MEC", "UPF", "5G"}.intersection(c.required_tags):
        return "申请本地UPF/MEC下沉方案并实测端到端时延"
    if any(t.metric in ("storage", "cpu_cores") for t in c.thresholds):
        return "扩容计算与存储节点并提交配置清单"
    if any(t.metric in ("latency", "bandwidth", "availability") for t in c.thresholds):
        return "升级政企OTN双路由精品专线方案并复核带宽和时延承诺"
    return "请产品经理逐项补齐技术证明和服务承诺，未确认前暂停投标"


class PointToPointDeviationAuditor:
    def __init__(self, builder, catalog=None):
        self.builder = builder
        self.catalog = catalog if catalog is not None else DictProductCatalog()

    def evaluate(self, c):
        products = list(self.catalog.products.values())
        # Respect named product families even when only the parent specifies one.
        families = set(TECH) - {"防爆", "下沉", "双路由"}
        if c.category != "QUALIFICATION":
            for title in reversed(c.breadcrumb.split(" > ")):
                family = families.intersection(tags(title))
                if family:
                    products = [p for p in products if family.intersection(p.tags)]
                    break
        if not products:
            products = [ProductCapability("无匹配产品", set())]
        candidates = [(compare(p, c), p) for p in products]
        (failures, better, evidence), product = min(
            candidates, key=lambda pair: (pair[0][0], not pair[0][1])
        )
        if failures:
            deviation = "NEGATIVE_DEVIATION"
        elif better:
            deviation = "POSITIVE_DEVIATION"
        else:
            deviation = "ZERO_DEVIATION"
        return DeviationItem(
            c,
            product.name,
            deviation,
            LABELS[deviation],
            bool(failures and c.priority == "MANDATORY_STAR"),
            evidence,
            advice(c) if failures else "",
        )

    def audit(self, doc_id, package_scope=None):
        clauses = self.builder.load(doc_id).clauses
        return BidAuditReport(
            doc_id,
            [
                self.evaluate(c)
                for c in clauses
                if (not package_scope or c.package_scope == package_scope)
                and (
                    c.priority != "STANDARD"
                    or c.category in ("QUALIFICATION", "XINCHUANG")
                )
            ],
        )
