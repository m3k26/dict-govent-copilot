# 运营商政企 DICT 项目演示与面试指南

适用于中国移动、中国电信、中国联通政企服务岗、政企解决方案支撑岗和 DICT 数字化交付岗。以下客户、资费、部门名称和产品规格均为模拟数据。面试时可从一张偏离表或一张工单切入，再解释背后的检索与规则。

## 用两件事讲清项目

**售前看证据。** 市政务云标书里，分包一投标保证金为 18 万元，签约后履约保证金为合同额的 5%。分包二对应 9 万元和 3%。搜“保证金”还会找到空白保函和退还流程。系统把章、分包、节串成路径，限定分包后再找带数值的原句。交付给方案经理时同时展示原文、页码、产品能力、差异和补证建议。

**售后看时钟。** 医院双路由 OTN 全断，AAA 合同要求 5 分钟响应、15 分钟恢复。报障第 4 分钟尚未响应，两只时钟分别剩 1 分钟和 11 分钟。NOC 查光路，客户经理 AM 负责通报，方案经理 SM 评估切换。若第 3 分钟已响应、第 18 分钟仍未恢复，响应达标、恢复超时 3 分钟。系统引用阶梯赔付条款，金额交由合同人员核算。

## 系统架构

```mermaid
flowchart LR
    A[Markdown / PDF 文本层] --> B[GovDocumentTreeBuilder]
    B --> C[(SQLite 文档树、条款和原文块)]
    C --> D[章节与分包路由]
    D --> E[子树 BM25 + 384 维特征哈希 + RRF]
    E --> F[原文、路径和页码]
    C --> G[标记条款扫描]
    G --> H[偏离审查]
    I[产品与资质目录] --> H
    C --> J[SLAComplianceEngine]
    K[客户工单] --> L[GovEntPIIGuard]
    L --> M[WorkOrderDispatcher]
    J --> M
    F --> N[MCP / FastAPI]
    H --> N
    M --> N
```

[建树代码](pageindex/govent/tree_builder.py)用中文编号和 Markdown 标题维护祖先栈，保存 PageIndex 兼容节点。目录路由本身无需向量库。[检索代码](pageindex/govent/tree_retriever.py)在完整模式对候选叶子计算 BM25 和本地特征哈希相似度，按两路排名累加 `1/(60+名次)`。向量来自词项和别名，未训练语义模型。两个并列子问题可在同一分包分别召回、交替去重，共享五条预算。该规则可能误拆中文连接词。

## 从标书到偏离表

```mermaid
flowchart TD
    A[确认标书版本与分包] --> B[逐条扫描星号和三角项]
    B --> C[提取产品族、资质、信创标签与数值]
    C --> D[换算单位并匹配单一产品配置]
    D --> E{证据支持所有要求吗}
    E -->|满足且有更优指标| F[正偏离]
    E -->|全部等值或标签齐全| G[无偏离]
    E -->|不满足或缺证| H{星号项吗}
    H -->|是| I[废标风险预警并提交复核]
    H -->|否| J[记录负偏离及评分影响]
    F --> K[方案经理逐条签核]
    G --> K
    I --> K
    J --> K
```

| 标书原意 | 内置目录证据 | 方案经理的下一步 |
|---|---|---|
| ★ 鲲鹏计算节点至少 64 核 | 政务云 128 核，正偏离 | 核对交付型号和配置清单 |
| ★ UPF 下沉时延不超过 10 ms | 5G 专网 10 ms，无偏离 | 约定采样位置与高峰负载 |
| ★ SD-WAN 汇聚口至少 2 Gbps | 快线 1 Gbps，负偏离预警 | 核实升级资源与报价，不能直接用 OTN 规格替代 |
| ▲ 人大金仓迁移 | 当前目录缺证，负偏离 | 补适配报告并核算可能扣分 |

产品族、资质原件、联合体条件和实际招标文件都需要人工复核。示例中星号和三角的处理来自合成标书。正式投标还要复核通用章节、未标记实质条款和补遗。

## SLA 跨域派单

```mermaid
flowchart TD
    A[选择已签合同并录入工单] --> B[域内替换电话、电路与地址等敏感字段]
    B --> C[匹配服务等级与合同赔付出处]
    C --> D[计算响应和恢复剩余时间及风险]
    D --> E{主故障域}
    E -->|传输| F[NOC 专线班组]
    E -->|云主机或存储| G[省云资源池运维]
    E -->|UPF 或 MEC| H[行业专网维护]
    E -->|攻击或安全告警| I[网信安全支撑]
    F --> J[生成 OSS 主协办建议]
    G --> J
    H --> J
    I --> J
    J --> K{P0、P1 或变更申请}
    K -->|是| L[联动 BSS 客户经理与方案经理]
    K -->|否| M[常规跟踪]
    L --> N[人工确认并回复客户]
    M --> N
```

[派单器](pageindex/govent/sla_dispatcher.py)按传入的已过分钟数计算快照。接入真实系统还需计时任务、维护窗口、人工改派、审批与回单。这里没有连接任何运营商生产 BSS/OSS，也不会实际发单。

## 36 题实测与边界

在 Windows、Python 3.14.0、ReportLab 4.4.10、pypdf 6.10.2 下执行[离线脚本](benchmarks/govent_bench/run_benchmark.py)。下表与本次[机器可读报告](docs/GOVENT_BENCHMARK_REPORT.json)一致。

| 指标 | baseline_flat_chunk | tree_only_routing | govent_dict_full |
|---|---:|---:|---:|
| MandatoryStarClauseRecall | 0.424242 | 0.515152 | 1.0 |
| MarkedClauseRecall | 0.354167 | 0.5625 | 1.0 |
| CrossPackagePrecision | 0.5 | 1.0 | 1.0 |
| Recall@5 | 0.833333 | 0.75 | 0.958333 |
| MRR | 0.501389 | 0.877778 | 0.944444 |
| NDCG@5 | 0.416574 | 0.715853 | 0.928835 |
| DeviationAuditAccuracy | — | — | 1.0 |
| SLADispatchAccuracy | — | — | 0.916667 |
| PIIRedactionRecall | — | — | 1.0 |
| PIIFalsePositiveRate | — | — | 0.0 |
| RestoreAccuracy | — | — | 1.0 |
| AvgLatencyMs | 14.7182 | 1.8356 | 4.6144 |

- **A 组 12 题**覆盖 6 份标书的双分包，共 66 条 ★、30 条 ▲。平铺组用 280 字符窗口，目录组按路径打分，两者只返回前五条。完整组做不限条数的扫描。因此星号召回提升包含扫描策略的贡献。96 项偏离判断同时校验标签与预警。
- **B 组 12 题**每题两句证据。完整组命中 23/24，平铺组 20/24。完整组漏掉医院采购文件中的商务业绩最高 12 分，前五条混入资格业绩证明。分包精度仅统计 8 道指定分包题，混包块按涉及的包分别计。目录组也达到 100%，说明分包过滤本身就有价值。
- **C 组 12 题**按整票严格匹配，完整组 11/12。港区“MEC时延抖动”命中专网和传输词表，多派了 NOC 协办。24 个敏感值全部遮蔽，48 个普通字段均保留，12 张票逐字复原。对照字段在不同票中复用，样本外的名称、地址和新编码仍需测试。
- **如何解读**：两种检索组没有审查、派单和脱敏工具，表中用“—”表示。耗时排除建库，按 36 题平均，各组工作量不同。18 份合成文档中有 3 份九页 PDF、3 份 Markdown 招标文件、6 份合同和 6 份目录或交付资料。按已知文档 ID 检索，目录资料参与入库，审查使用内置产品库。题目与模板有复用，开发时依据这些题改进过检索。数据用于回归，不能推断上线收益、统计显著性或真实废标率。扫描件、复杂表格和跨页断句需要额外处理。

## 本地复现与演示

仓库根目录运行 PowerShell。指定环境已装 PDF 依赖，无需密钥、网络或手设 PYTHONPATH。新环境可先安装 `reportlab==4.4.10 pypdf==6.10.2`。

```powershell
$py = 'C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe'
& $py benchmarks/govent_bench/run_benchmark.py
& $py -m unittest discover -s tests/govent
& $py benchmarks/govent_bench/test_govent_bench.py
```

脚本自动清理临时语料并刷新 [Markdown 报告](docs/GOVENT_BENCHMARK_REPORT.md)。如需现场展示原始 PDF 和标书风险，可单独生成样本。

```powershell
& $py -c "from benchmarks.govent_bench.corpus import generate_corpus; generate_corpus('demo-govent')"
& $py -X utf8 -c "from pageindex.govent import GovDocumentTreeBuilder, PointToPointDeviationAuditor; b=GovDocumentTreeBuilder(); b.build_file('demo-govent/city.pdf'); print([(i.clause.citation,i.label,i.remediation) for i in PointToPointDeviationAuditor(b).audit('city').risks]); b.close()"
```

**MCP stdio** 支持逐行 JSON-RPC 和 Content-Length。先列工具，再用第二条命令为客户端启动持久会话。

```powershell
'{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | & $py -m pageindex.govent.mcp_server
& $py -m pageindex.govent.mcp_server --db govent-demo.sqlite
```

在客户端通过 `govent_ingest_document` 提交 doc_id 与文本，随后可调用 `govent_tree_retrieve`、`govent_audit_bid_deviations`、`govent_dispatch_sla_ticket`、`govent_redact_sensitive_text`。PDF 从 Python 的 `build_file` 导入。

**FastAPI 可选演示** 需要另装依赖，以下在独立虚拟环境中运行。

```powershell
& $py -m venv .venv-demo
.\.venv-demo\Scripts\python.exe -m pip install fastapi uvicorn
.\.venv-demo\Scripts\python.exe -m uvicorn pageindex.govent.api:create_govent_app --factory --host 127.0.0.1 --port 8000
```

打开 [Swagger UI](http://127.0.0.1:8000/docs)，先用 `GET /api/govent/health` 检查服务。依次向 `POST /api/govent/documents` 与 `POST /api/govent/sla-dispatch` 提交以下两个请求体。

```json
{"doc_id":"h","text":"第一章 服务\nAAA级月可用率99.99%，响应5分钟，RTO15分钟。\n第二章 违约\n超时30分钟以内赔付月费5%，超过30分钟赔付月费10%。"}
```

```json
{"doc_id":"h","ticket":"双路由OTN全断，GD-GZ-OTN-20260108","elapsed_minutes":4}
```

## 双版本 STAR 简历模板

按实际贡献取舍。面试时给出复现命令和样本范围，避免把离线结果写成生产业绩。

### 版 A · 运营商政企服务岗 / 解决方案支撑岗

- **S 情境**　政务云多分包投标需要逐项核验信创能力，医院专线故障又涉及客户通报与跨部门抢修。
- **T 任务**　把防漏项、产品举证和 SLA 履约做成可追溯的售前售后支撑流程。
- **A 行动**　按分包扫描实质条款，对照云网融合与信创目录生成偏离表。按已签 SLA 计算时限，生成 OSS 主协办和 BSS 客户沟通建议，减少人工重复查表。
- **R 结果**　在合成评测中找全 66 条星号要求，96 项偏离及预警与标注一致，12 张工单中 11 张整票匹配，定位一例多派协办问题。

### 版 B · 运营商数科 / 云公司 / 省公司 AI 研发岗

- **S 情境**　固定切块丢失章节归属，多意图查询挤占前五名，工单含敏感标识。
- **T 任务**　构建可离线复现、能引用原文且支持本地可逆脱敏的检索和规则服务。
- **A 行动**　基于 PageIndex 节点结构实现无向量目录路由，叶层融合 BM25、384 维特征哈希和 RRF，按分包合并子查询。通过请求级映射复原字段，复用 MCP 与 FastAPI 服务接口。
- **R 结果**　构建 18 文档、36 题三组消融，跨章证据 Recall@5 从 83.33% 提至 95.83%，分包精度从 50% 提至 100%，12 张合成票全部复原。

## 六道业务与技术追问

1. **两个包都写“保证金”，怎样给客户经理一个能核对的答案？**  
   [GovDocumentTreeBuilder](pageindex/govent/tree_builder.py)沿祖先栈继承分包。[TreeGuidedHybridRetriever](pageindex/govent/tree_retriever.py)先限定包，再检索投标和履约两项。展示市云分包二的 9 万元与 3%，附节点、章节、页码。通用章要单独查，避免严格过滤漏掉共同要求。

2. **为什么招标审查不能只把 top_k 调大？**  
   `sweep_mandatory_clauses` 遍历文档全部非标准优先级条款，保持原顺序。市云有 24 个标记，空白保函和验收表也会参与相似度竞争。逐页核对标记与补遗后，才能确认扫描范围。

3. **5G 时延满足了，为什么仍会触发风险？**  
   [PointToPointDeviationAuditor.evaluate](pageindex/govent/bid_auditor.py)逐项比对单一产品的标签和指标。UPF 时延 10 ms 达标，井下防爆证明仍缺失。先让行业专网团队补证，再把已核验的配置登记到 `DictProductCatalog`。缺证风险和设备实测失败需要分别说明。

4. **医院重保客户要求立即给出赔付金额，怎么答？**  
   [SLAComplianceEngine.lookup](pageindex/govent/sla_dispatcher.py)按合同和等级提取时限、赔付原文。先报告响应、恢复是否超时和对应条款。单一固定费用或明确月费比例可估算，阶梯条款由 `_estimate` 返回空值，需核实计费基数与责任时间。

5. **一张工单同时提到 MEC 和时延，谁主办？**  
   `WorkOrderDispatcher.dispatch` 先匹配行业专网，再把命中的传输团队列为协办。这解释了本次误差。交付时应结合 OSS 链路告警和切片指标判断是否跨域，记录人工改派原因，重点观察多派率和首派正确率。

6. **工单能复原，会不会把明文带出域？**  
   [GovEntPIIGuard](pageindex/govent/pii_guard.py)在请求内维护占位符映射，重复字段复用编号。[接口层](pageindex/govent/api.py)不接收内部复原开关。授权的本地调用可复原电话和电路用于回复。生产仍要限制原文日志、控制映射访问、设置销毁周期，并对新型标识做漏检抽样。
