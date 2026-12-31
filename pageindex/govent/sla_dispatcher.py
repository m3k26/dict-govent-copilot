"""Offline SLA matching against a caller-selected signed contract."""

import re
from decimal import Decimal

from .models import SLAContractSpec, WorkOrderDispatch
from .pii_guard import GovEntPIIGuard

_TIER = re.compile(r"(?<![a-zA-Z0-9])A{1,3}(?![a-zA-Z0-9])")
_AVAIL = re.compile(
    r"(?:可用(?:性|率)|availability)[^\d，。；]{0,16}(\d+(?:\.\d+)?)\s*[%％]",
    re.IGNORECASE,
)
_TIME = re.compile(
    r"(\d+(?:\.\d+)?)\s*(分钟|分|min(?:utes?)?|小时|h(?:ours?)?)", re.IGNORECASE
)
_EVENT = re.compile(r"响应|应答|response|恢复|修复|修通|RTO|recovery", re.IGNORECASE)
_PENALTY = re.compile(r"违约|赔付|赔偿|扣减|减免|罚金|扣费|补偿|penalty", re.IGNORECASE)


def _sections(nodes, inherited=None):
    # Plain-text tier lines can introduce following sibling paragraphs.
    current = inherited
    for node in nodes:
        tiers = list(_TIER.finditer(node["text"]))
        if not tiers:
            if node["nodes"]:
                current = inherited
            yield current, node, node["text"]
        for i, match in enumerate(tiers):
            current = match[0].upper()
            end = tiers[i + 1].start() if i + 1 < len(tiers) else None
            yield current, node, node["text"][match.start() if i else 0 : end]
        if node["nodes"]:
            yield from _sections(node["nodes"], current)
            current = inherited


def _limits(text):
    for part in re.split(r"[，,。；;]", text):
        events = list(_EVENT.finditer(part))
        for duration in _TIME.finditer(part):
            before = [e for e in events if e.end() <= duration.start()]
            if not events:
                continue
            event = before[-1] if before else events[0]
            response = event[0].lower() in ("响应", "应答", "response")
            minutes = Decimal(duration[1]) * (
                60 if duration[2].lower().startswith(("h", "小时")) else 1
            )
            if minutes <= 0 or minutes != int(minutes):
                raise ValueError("SLA requires positive whole minutes")
            yield "response" if response else "rto", int(minutes)


class SLAComplianceEngine:
    def __init__(self, builder):
        self.builder = builder

    def lookup(self, doc_id, tier=None, package_scope=None):
        doc = self.builder.load(doc_id)
        rows = [
            r
            for r in _sections(doc.tree)
            if not package_scope or r[1]["package_scope"] in ("通用", package_scope)
        ]
        tiers = {t for t, _, _ in rows if t}
        if tier is None and len(tiers) == 1:
            tier = next(iter(tiers))
        if not tier or tier.upper() not in tiers:
            raise ValueError("Select a tier present in the contract")
        tier = tier.upper()
        values = {}
        penalties = []
        formulas = []
        for level, node, line in rows:
            if level not in (tier, None):
                continue
            parent = node["breadcrumb"].rpartition(" > ")[0]
            penalty = _PENALTY.search(line)
            if (penalty and not node["nodes"]) or (
                _PENALTY.search(parent)
                and re.search(r"[%％元]", line)
                and not _AVAIL.search(line)
            ):
                penalties.append(
                    f"[DOC:{doc_id} | NODE:{node['node_id']} | {node['breadcrumb']} | P.{node['page_index']}] {line}"
                )
                formula = line
                if penalty and (
                    _AVAIL.search(line)
                    or _EVENT.search(line[: penalty.start()])
                    and not re.search("超时|逾期|每", line[: penalty.start()])
                ):
                    # Preserve conditions immediately before the penalty keyword.
                    formula = (
                        re.split(r"[，,。；;]", line[: penalty.start()])[-1]
                        + line[penalty.start() :]
                    )
                if re.search(r"[%％元]", formula):
                    formulas.append(formula)
            if level is None:
                continue
            terms = re.split(
                r"每(?:超时|延迟|逾期|满)|超时|逾期", _PENALTY.split(line, 1)[0]
            )[0]
            limits = list(_limits(terms))
            availability = _AVAIL.search(terms)
            if availability:
                limits.append(("availability", float(availability[1])))
            for key, value in limits:
                if values.setdefault(key, value) != value:
                    raise ValueError("Conflicting SLA terms; select package_scope")
        if len(values) != 3 or not 0 < values["availability"] <= 100:
            raise ValueError("Incomplete SLA terms")
        return SLAContractSpec(
            tier,
            values["availability"],
            values["response"],
            values["rto"],
            "\n".join(penalties) or "未找到违约条款，请人工核验",
            tuple(formulas),
        )


def _estimate(terms, monthly_fee_yuan, response_late, recovery_late):
    """Only price a single unambiguous flat charge or monthly fee percentage."""
    if not response_late and not recovery_late:
        return "0.00"
    if len(terms) != 1:
        return None
    formula = terms[0]
    if re.search(
        r"每|阶梯|封顶|累计|超过|低于|可用|不足|分钟|小时|上限|以上|以下", formula
    ):
        return None
    if ("响应" in formula and not response_late) or (
        re.search("恢复|RTO", formula) and not recovery_late
    ):
        return None
    charges = re.findall(r"(\d+(?:\.\d+)?)\s*([%％]|万元|元)", formula)
    if len(charges) != 1:
        return None
    value, unit = charges[0]
    amount = Decimal(value)
    if unit in ("%", "％"):
        if monthly_fee_yuan is None or not re.search(r"月(?:服务|租|使用)?费", formula):
            return None
        amount = amount * Decimal(str(monthly_fee_yuan)) / 100
    elif unit == "万元":
        amount *= 10000
    return f"{amount:.2f}"


NOC = "云网运营中心(NOC专线与传输班组)"
CLOUD = "省云公司资源池运维组(政务云底座)"
MOBILE = "5G行业专网交付维护中心"
SECURITY = "网信安全与信创支撑中心"
SM = "政企解决方案支撑经理(SM)"
AM = "政企客户经理(AM)"
_ROUTES = [
    (SECURITY, r"DDOS|WAF|勒索|等保|国密|攻击|入侵|安全告警|ransomware"),
    (MOBILE, r"5G|UPF|MEC|gNodeB|切片|AGV"),
    (CLOUD, r"云|VM|裸金属|Ceph|K8s|数据库|鲲鹏|存储|bare.metal|database"),
    (
        NOC,
        r"专线|电路|光纤|光缆|BGP|OTN|MPLS|VPN|丢包|时延|延迟|CIRCUIT_ID|fiber|latency|packet loss",
    ),
]
_CHANGE = re.compile(
    r"变更|扩容|开通|升级|调整|申请|change|expansion|scaling", re.IGNORECASE
)


def _severity(text, tier):
    outage = re.search(
        r"中断|宕机|瘫痪|全断|不可用|无法访问|断网|断线|掉线|失联|outage|offline|down\b",
        text,
        re.IGNORECASE,
    )
    if re.search(r"P0|全面中断|大面积中断|全网瘫痪", text, re.IGNORECASE) or (
        outage and (tier == "AAA" or re.search("重保|政务核心|核心业务|全网", text))
    ):
        return "P0_CRITICAL"
    if outage or re.search(
        r"P1|严重|紧急|DDoS|勒索|攻击|切片故障|ransomware", text, re.IGNORECASE
    ):
        return "P1_HIGH"
    if re.search(
        r"P2|丢包|时延|延迟|降级|异常|抖动|告警|故障|缓慢|卡顿|latency|packet loss|degradation",
        text,
        re.IGNORECASE,
    ):
        return "P2_MAJOR"
    return "P3_NORMAL"


class WorkOrderDispatcher:
    def __init__(self, builder, guard=None):
        self.engine = (
            builder
            if isinstance(builder, SLAComplianceEngine)
            else SLAComplianceEngine(builder)
        )
        self.guard = guard or GovEntPIIGuard()

    def dispatch(
        self,
        doc_id,
        ticket,
        tier=None,
        elapsed_minutes=0,
        responded_after_minutes=None,
        package_scope=None,
        restore_for_internal_bss=False,
        monthly_fee_yuan=None,
    ):
        """Elapsed time is measured from report; recovery is still pending."""
        text, vault = self.guard.redact(ticket)
        if monthly_fee_yuan is not None and monthly_fee_yuan < 0:
            raise ValueError("Invalid monthly fee")
        if elapsed_minutes < 0 or (
            responded_after_minutes is not None
            and not 0 <= responded_after_minutes <= elapsed_minutes
        ):
            raise ValueError("Invalid incident timeline")
        match = _TIER.search(text)
        spec = self.engine.lookup(doc_id, tier or (match and match[0]), package_scope)
        severity = _severity(text, spec.tier)
        teams = [
            team for team, pattern in _ROUTES if re.search(pattern, text, re.IGNORECASE)
        ]
        primary = teams.pop(0) if teams else SM
        if severity.startswith(("P0", "P1")) or _CHANGE.search(text) or primary == SM:
            teams.extend(t for t in (SM, AM) if t != primary)
        response = spec.response_deadline_minutes
        rto = spec.recovery_rto_minutes
        pending = responded_after_minutes is None
        left = response - (elapsed_minutes if pending else responded_after_minutes)
        recovery = rto - elapsed_minutes
        breached = []
        if left < 0:
            breached.append(f"响应超时{-left}分钟")
        if recovery < 0:
            breached.append(f"恢复超时{-recovery}分钟")
        risk = "LOW"
        if breached:
            risk = "BREACHED"
        elif (
            recovery <= rto * 0.2
            or (pending and left <= response * 0.2)
            or severity == "P0_CRITICAL"
        ):
            risk = "HIGH"
        elif severity == "P1_HIGH" or elapsed_minutes >= rto * 0.5:
            risk = "MEDIUM"
        estimate = _estimate(
            spec.penalty_terms, monthly_fee_yuan, left < 0, recovery < 0
        )
        exposure = "、".join(breached) or "尚未超时"
        exposure += (
            f"；预估赔付{estimate}元" if estimate is not None else "；金额需按合同核算"
        )
        citation, _ = self.guard.redact(spec.penalty_clause_ref)
        exposure += f"；适用条款：{citation}"
        fields = [
            k for k in vault.replacements if k.startswith(("<PHONE_", "<CIRCUIT_ID_"))
        ]
        details = "、".join(fields)
        if restore_for_internal_bss:
            details = self.guard.restore(details, vault)
        reply = (
            f"尊敬的政企客户，您的{spec.tier}级服务工单已受理（{severity}）。"
            f"由{primary}跟进，合同约定{response}分钟内响应、{rto}分钟内恢复。"
            "我们将持续通报处理进展，感谢您的配合。"
        )
        if details:
            reply += " 工单关联信息：" + details
        return WorkOrderDispatch(
            severity,
            response,
            rto,
            risk,
            citation,
            primary,
            teams,
            reply,
            spec.tier,
            spec.availability,
            text,
            left,
            recovery,
            exposure,
            estimate,
        )
