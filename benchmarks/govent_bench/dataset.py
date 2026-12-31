"""Human-authored labels. Never derive expected decisions from the system under test."""

# In source order: + exceeds, = meets, ! mandatory failure, - optional failure.
CLOUD = "+=!=====-==="
WAN = "+=!=++-=+!+="
AUDITS = [
    ("city", "分包一", CLOUD),
    ("city", "分包二", WAN),
    ("mine", "分包一", "+=!="),
    ("mine", "分包二", CLOUD),
    ("park", "分包一", "+=!="),
    ("park", "分包二", "+=!="),
    ("health", "分包一", "+=!="),
    ("health", "分包二", CLOUD),
    ("port", "分包一", "+=!="),
    ("port", "分包二", "+=!="),
    ("school", "分包一", CLOUD),
    ("school", "分包二", WAN),
]

# Evidence strings are unique within the selected document.
QUESTIONS = [
    (
        "city",
        "分包一投标保证金和履约保证金分别怎么交",
        ("投标保证金为18万元", "合同金额的5%"),
    ),
    (
        "city",
        "分包二投标保证金和履约保证金分别怎么交",
        ("投标保证金为9万元", "合同金额的3%"),
    ),
    (
        "mine",
        "分包一投标人须知中投标保证金金额及履约担保比例",
        ("投标保证金为12万元", "合同金额的6%"),
    ),
    (
        "mine",
        "分包二投标人须知中投标保证金金额及履约担保比例",
        ("投标保证金为6万元", "合同金额的4%"),
    ),
    (
        "school",
        "分包一投标保证金及★计算节点单机至少多少核",
        (
            "投标保证金为6万元",
            "★政务云鲲鹏计算节点单机至少64核",
        ),
    ),
    (
        "school",
        "分包二投标保证金及★核心汇聚口带宽最低要求",
        (
            "投标保证金为3万元",
            "★SD-WAN核心汇聚口至少2Gbps",
        ),
    ),
    (
        "park",
        "分包一履约保证金比例和★故障恢复时限",
        (
            "合同金额的4%",
            "★OTN故障恢复不超过15分钟",
        ),
    ),
    (
        "park",
        "分包二履约保证金比例和★重大事件响应时限",
        (
            "合同金额的2%",
            "★MSSP重大事件响应不超过5分钟",
        ),
    ),
    (
        "city",
        "资格审查同类业绩合同额和综合评标分值分配",
        ("合同额不少于1200万元", "商务20分、技术50分、价格30分"),
    ),
    (
        "health",
        "综合评分办法中的价格得分公式及商务业绩最高分",
        ("最低有效评标价/本包评标价×30", "每增加一项得4分"),
    ),
    ("hospital", "医疗服务RTO和超时阶梯赔付", ("RTO<=15min", "超过30分钟赔付月费10%")),
    (
        "security",
        "安全服务可用率和违约赔付比例",
        ("可用率≥99.95%", "违约赔付月服务费3%"),
    ),
]

NOC = "云网运营中心(NOC专线与传输班组)"
CLOUD_OPS = "省云公司资源池运维组(政务云底座)"
SEC = "网信安全与信创支撑中心"
MEC = "5G行业专网交付维护中心"
BSS = ("政企解决方案支撑经理(SM)", "政企客户经理(AM)")
# Tier, response, recovery, penalty evidence
LIMITS = {
    "hospital": ("AAA", 5, 15, "超过30分钟赔付月费10%"),
    "security": ("AA", 10, 60, "月服务费3%"),
    "iot": ("A", 30, 120, "500元"),
    "shaft": ("AA", 8, 45, "月费4%"),
    "campus": ("A", 20, 180, "300元"),
    "harbor": ("AAA", 3, 20, "月费8%"),
}
# Contract, incident, elapsed, first response, severity, team, collaborators, risk, sensitive spans.
TICKETS = [
    (
        "hospital",
        "双路由OTN全断",
        4,
        None,
        "P0_CRITICAL",
        NOC,
        BSS,
        "HIGH",
        ("GD-GZ-OTN-20260108", "13800000001"),
    ),
    (
        "hospital",
        "影像云主机宕机",
        18,
        3,
        "P0_CRITICAL",
        CLOUD_OPS,
        BSS,
        "BREACHED",
        ("10.4.1.7", "11010119900101001X"),
    ),
    (
        "security",
        "WAF遭DDoS攻击",
        3,
        None,
        "P1_HIGH",
        SEC,
        BSS,
        "MEDIUM",
        ("59.255.1.0/24", "010-55550001"),
    ),
    (
        "security",
        "国密网关告警",
        11,
        None,
        "P2_MAJOR",
        SEC,
        (),
        "BREACHED",
        ("91310000MA1234567X", "172.16.8.2"),
    ),
    (
        "iot",
        "园区专线丢包",
        24,
        None,
        "P2_MAJOR",
        NOC,
        (),
        "HIGH",
        ("GD-GZ-MPLS-20260108", "192.168.4.0/24"),
    ),
    (
        "iot",
        "申请BGP带宽变更",
        6,
        None,
        "P3_NORMAL",
        NOC,
        BSS,
        "LOW",
        ("13900000002", "6222000000000001"),
    ),
    (
        "shaft",
        "井下UPF切片故障",
        46,
        6,
        "P1_HIGH",
        MEC,
        BSS,
        "BREACHED",
        ("10.3.0.0/16", "13700000003"),
    ),
    (
        "shaft",
        "5G回传光纤中断",
        3,
        None,
        "P1_HIGH",
        MEC,
        (NOC, *BSS),
        "MEDIUM",
        ("BJ-ZW-OTN-8812", "010-55550002"),
    ),
    (
        "campus",
        "申请鲲鹏云主机扩容",
        2,
        None,
        "P3_NORMAL",
        CLOUD_OPS,
        BSS,
        "LOW",
        ("91320000MA1234567X", "13500000004"),
    ),
    (
        "campus",
        "Ceph存储缓慢",
        100,
        7,
        "P2_MAJOR",
        CLOUD_OPS,
        (),
        "MEDIUM",
        ("172.31.9.4", "110101199001010022"),
    ),
    (
        "harbor",
        "AGV掉线",
        21,
        2,
        "P0_CRITICAL",
        MEC,
        BSS,
        "BREACHED",
        ("10.5.5.5", "13600000005"),
    ),
    (
        "harbor",
        "MEC时延抖动",
        16,
        2,
        "P2_MAJOR",
        MEC,
        (),
        "HIGH",
        ("192.168.0.1", "0755-55550003"),
    ),
]
CONTROLS = ("条款5.1.2.1", "可用率99.99%", "条款10.1.2.3", "预算13800000000元")
