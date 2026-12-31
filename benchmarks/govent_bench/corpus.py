"""Synthetic procurement dossiers. Each page is also a logical Markdown section."""

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

# Tender, first lot, second lot, experience (万元), bid deposits, performance rates.
TENDERS = {
    "city": (
        "市政务云国产化信创二期扩容公开招标文件",
        "信创云底座",
        "政务外网SD-WAN专网",
        1200,
        (18, 9),
        (5, 3),
    ),
    "mine": (
        "大型能源集团5G+智慧矿山MEC下沉专网建设招标技术规范书",
        "井下5G接入",
        "信创调度平台",
        800,
        (12, 6),
        (6, 4),
    ),
    "park": (
        "智慧工业园区物联网与等保三级态势感知安全托管采购文件",
        "物联网汇聚",
        "MSSP安全托管",
        500,
        (8, 4),
        (4, 2),
    ),
    "health": (
        "省三甲医院影像互联与双活资源采购公告",
        "双路由OTN",
        "医疗云",
        900,
        (14, 7),
        (5, 4),
    ),
    "port": (
        "港区无人集卡远控与边缘安全招标文件",
        "集卡5G专网",
        "边界安全托管",
        600,
        (10, 5),
        (5, 2),
    ),
    "school": (
        "高校国产化实验中心与多校区互联采购文件",
        "教学资源池",
        "校区互联",
        300,
        (6, 3),
        (3, 2),
    ),
}

CLOUD = """★政务云鲲鹏计算节点单机至少64核。
★政务云存储可用容量不少于100TB。
★政务云须提供飞腾处理器适配报告。
▲政务云数据库兼容达梦DM8。
★政务云操作系统支持麒麟V10。
★政务云支持海光双路服务器。
▲政务云支持统信UOS桌面。
★政务云支持国密SM2签名。
▲政务云须支持人大金仓迁移。
★政务云月可用率不低于99.99%。
★政务云密码服务提供SM3摘要。
▲政务云数据盘支持SM4加密。"""
WAN = """★SD-WAN分支接入带宽不少于500Mbps。
★SD-WAN骨干时延不超过15ms。
★SD-WAN核心汇聚口至少2Gbps。
▲SD-WAN月可用率达到99.9%。
★SD-WAN政务大厅上行至少100Mbps。
★SD-WAN至市中心时延不超过20ms。
▲SD-WAN重点节点可用率达到99.99%。
★SD-WAN区县主链路至少1Gbps。
▲SD-WAN视频回传带宽至少800Mbps。
★SD-WAN跨区访问时延不超过12ms。
★SD-WAN应急备链路至少200Mbps。
▲SD-WAN流量镜像口不少于1Gbps。"""
MOBILE = """★5G专网视频上行至少500Mbps。
★UPF下沉时延<=10ms。
★井下防爆终端接入须提供防爆证明。
▲MEC出口带宽至少1Gbps。"""
OTN = """★OTN双路由主链路带宽至少2Gbps。
★OTN端到端单向时延不超过5ms。
★OTN故障恢复不超过15分钟。
▲OTN月可用率不低于99.99%。"""
SEC = """★MSSP威胁响应不超过15分钟。
★MSSP提供等保三级测评支撑。
★MSSP重大事件响应不超过5分钟。
▲MSSP日常响应不超过10分钟。"""
SPECS = {
    "city": (CLOUD, WAN),
    "mine": (MOBILE, CLOUD.replace("数据库", "信创数据库")),
    "park": (OTN, SEC),
    "health": (OTN, CLOUD),
    "port": (MOBILE.replace("井下", "油码头"), SEC),
    "school": (CLOUD, WAN),
}


VERIFY = [
    "验收方式：由采购人在峰值业务时段选取三个不同站点，核对配置清单及现场运行记录。",
    "证明材料：提供原厂规格页、版本号和测试环境说明，标注与本次投标型号一致的配置。",
    "测试方法：在主备切换前后分别采集业务样本，双方共同记录异常、复测时间和判定依据。",
    "交付要求：投标人须在偏离表对应行注明证明文件页码，外文报告同时附中文译本。",
]


def tender(key):
    title, first, second, experience, deposits, rates = TENDERS[key]
    pages = [
        f"""{title}
第一章 投标公告
本项目采用电子投标，各包独立报价、独立评审，允许兼投。投标有效期为开标后九十日。
采购范围包括{first}和{second}，报价应包含三年驻场和巡检费用。
第二章 资格审查
近三年同类业绩单项合同额不少于{experience}万元。
须提交合同首页、金额页、双方签章页及验收证明，框架合同按已验收订单累计。
投标人应具有ISO9001证书，复印件加盖公章，开标时证书须在有效期内。
第三章 综合评分办法
评标满分100分，其中商务20分、技术50分、价格30分。
价格得分=最低有效评标价/本包评标价×30，保留两位小数。
商务业绩每增加一项得4分，最高12分；驻场团队证书最高8分。
技术方案演示占30分，重要项响应占20分，每项缺失扣5分，扣完为止。
星号项不满足按无效投标处理，三角项仅参与技术评分。"""
    ]
    for i, name in enumerate((first, second)):
        lot = "分包" + "一二"[i] + "：" + name
        pages.append(
            f"""第四章 {name}投标人须知
{lot}
一、投标保证金
本包投标保证金为{deposits[i]}万元，截止日前到账。
允许以银行保函替代现金，保函应覆盖投标有效期，逾期未续保的应提交书面说明。
开标后撤回投标、提供虚假资料或无正当理由拒绝签约的，采购人可依约不予退还。
二、履约保证金
签约后履约保证金按合同金额的{rates[i]}%提交。
履约担保有效期至终验通过后三十日，试运行延期时供应商应同步延长担保期限。
履约保函应由中标人基本账户开户行出具，原件由采购人财务部门登记并留存。
三、退还程序
未中标人的投标保证金自中标通知发出后五个工作日内原路退还。
中标人的投标保证金在合同签订并完成履约担保核验后退还，不得直接抵扣履约款。
终验合格且无未结争议的，凭履约保证金收据、验收单及退款申请办理退付。
四、结算与审计
本包不设预付款，初验支付四成，终验支付五成，剩余款项在质保期满后支付。
发票须列明本包编号、合同编号及服务期间。采购人按月核对资源使用量和故障记录。
投标报价须覆盖履约期间的设备替换、应急调度、人员驻场、保险与税费。"""
        )
    for name, spec, number in zip((first, second), SPECS[key], "一二"):
        spec = "\n".join(
            line + "\n" + VERIFY[j % 4] for j, line in enumerate(spec.splitlines())
        )
        pages.append(
            f"""第五章 {name}采购需求与技术规范
分包{number}：{name}
一、关键技术指标
{spec}
二、验收
由双方在业务高峰期连续采样七日，提供原始日志及第三方测试报告。
切换演练失败时须回退至原生产环境，整改完成后重新申请验收。"""
        )
    for number, name in zip("一二", (first, second)):
        pages.append(
            f"""第六章 {name}投标文件格式
分包{number}：{name}
一、投标保证金保函
致采购人：我行已知悉投标人参加本包投标，按须知约定承担投标保证金担保责任。
请填写投标保证金金额（大写）、担保起止日期、开立银行及查询渠道。
如发生招标文件约定的投标保证金不予退还情形，我行将在收到书面索赔通知后付款。
索赔通知应明确违约事实、担保编号、索赔金额及收款账户，且在保函有效期内送达。
投标保证金保函不得转让。投标截止时间变动的，申请人应及时办理延期手续。
二、履约保证金保函
我行同意按中标合同约定的履约保证金比例提供不可撤销担保。
履约保证金金额由中标合同含税总价乘以本包履约担保比例确定，以人民币计价。
履约担保覆盖设备交付、部署调试、培训、试运行及终验期间的合同义务。
受益人提交索赔时须列明履约保证金扣除依据，累计赔付不得超过本保函担保金额。
合同金额调整时，供应商应在补充协议签署后补足履约保证金差额并提交新保函。
三、商务响应表
逐项列明投标保证金形式、金额、有效期及履约保证金比例，注明附件所在页码。
承诺的交付周期和履约担保条件应与投标函保持一致，由授权代表逐页签字。
四、技术响应表
按采购需求原编号列出实测值、偏离方向及证明材料，禁止以笼统承诺代替测试记录。
涉及第三方软硬件的，列明版本、授权期限、维保单位及停产后的替代计划。"""
        )
    for number, name, spec in zip("一二", (first, second), SPECS[key]):
        rows = []
        for line in spec.splitlines():
            subject = line[1:-1]
            rows.append(f"核验对象：{subject}（引用采购需求）")
            rows.append("记录栏：实测值____  偏离说明____  见证人____  证据页码____")
        table = "\n".join(rows)
        pages.append(
            f"""第七章 {name}现场验收记录
分包{number}：{name}
以下为交付阶段复测清单，须与投标时提交的测试报告分开归档。
{table}
整改期限由双方现场确认，重新测试合格后方可签署验收意见。"""
        )
    # A chapter spans two lots. Keep its heading only on the first page.
    for i in range(1, len(pages), 2):
        pages[i] = pages[i].replace(first, "", 1)
        pages[i + 1] = pages[i + 1].split("\n", 1)[1]
    return pages


CONTRACTS = {
    "hospital": (
        "省三甲医院双活医疗云与双路由OTN精品专线",
        "AAA",
        "99.99",
        5,
        15,
        "超时30分钟以内赔付月费5%，超过30分钟赔付月费10%。",
    ),
    "security": (
        "智慧工业园区等保三级态势感知MSSP",
        "AA",
        "99.95",
        10,
        60,
        "违约赔付月服务费3%。",
    ),
    "iot": ("智慧工业园区物联网网关接入", "A", "99.9", 30, 120, "违约赔付500元。"),
    "shaft": ("矿区井下5G切片与UPF", "AA", "99.95", 8, 45, "违约赔付月费4%。"),
    "campus": ("高校教学云弹性扩容", "A", "99.8", 20, 180, "违约赔付300元。"),
    "harbor": ("港口集卡MEC边缘计算", "AAA", "99.99", 3, 20, "违约赔付月费8%。"),
}
MANUALS = {
    "catalog": (
        "省级运营商政企DICT标准产品与信创能力底座目录",
        "政务云支持鲲鹏、海光、麒麟、统信UOS、达梦及OceanBase，单机128核，存储100TB。",
        "OTN双路由10Gbps，时延5ms；SD-WAN快线1Gbps，时延15ms。",
    ),
    "drill": (
        "医院双活切换演练方案",
        "隔离主院区光路前冻结影像写入并记录双端复制位点。",
        "备院区接管挂号流量后抽查处方流水，发现重复扣费立即回切。",
    ),
    "radio": (
        "矿山井下覆盖验收细则",
        "在回风巷、提升机房布设测点，防爆终端逐台登记入井。",
        "采集UPF分流前后时延及切片负载，盲区整改后同点复测。",
    ),
    "soc": (
        "园区安全托管值守手册",
        "态势平台汇聚WAF和网关日志，按资产重要性合并告警。",
        "封堵前经业务负责人确认白名单，留存工单审批和回滚记录。",
    ),
    "move": (
        "高校信创数据库迁移计划",
        "达梦目标库按院系划分租户，迁移前核验字符集与存储过程。",
        "对账学籍总数和成绩摘要，差异未清零不得关闭源库。",
    ),
    "fiber": (
        "港区双路由光缆勘察报告",
        "北线经码头桥架，南线经保税仓管井，末端分机房成端。",
        "核查共沟风险，附光功率测试记录和沿途接头盒定位图。",
    ),
}


def documents():
    for key in TENDERS:
        yield key + (".pdf" if key in ("city", "mine", "park") else ".md"), tender(key)
    for key, (name, tier, uptime, response, rto, penalty) in CONTRACTS.items():
        yield key + ".md", [
            f"""# {name}服务合同
## 第一章 服务范围
乙方承担{name}的监控、巡检与故障处置，以甲方报障受理时刻起算。
计划割接须提前三个工作日申请，经双方确认的维护窗口不计入中断。
## 第二章 SLA服务承诺
{tier}级服务月可用率≥{uptime}%，响应<={response}分钟，RTO<={rto}min。
## 第三章 违约结算
{penalty}
以双方确认的事件单为准，在次月账单冲抵，争议由项目经理会签。"""
        ]
    for key, (title, scope, detail) in MANUALS.items():
        yield key + ".md", [
            f"""# {title}
## 第一章 实施范围
{scope}
## 第二章 交付核对
{detail}
## 第三章 归档
交付经理将现场记录、配置清单和签收单按项目编号归档，变更须保留修订历史。"""
        ]


def generate_corpus(directory):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    paths = []
    for filename, pages in documents():
        path = root / filename
        if path.suffix == ".pdf":
            pdf = Canvas(str(path), invariant=1, pagesize=(595, 842))
            pdf.setTitle(pages[0].splitlines()[0])
            for page in pages:
                pdf.setFont("STSong-Light", 10)
                for i, line in enumerate(page.splitlines()):
                    pdf.drawString(36, 790 - 24 * i, line)
                pdf.showPage()
            pdf.save()
        else:
            content = "\n".join(pages)
            if not content.startswith("#"):
                content = "# " + content.replace("\n第", "\n## 第").replace(
                    "\n分包", "\n### 分包"
                )
            path.write_text(content, encoding="utf-8", newline="\n")
        paths.append(path)
    return paths
