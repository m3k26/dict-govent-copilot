# DICT-GovEnt-Copilot Secondary Development Specification (on VectifyAI/PageIndex)

## 1. Business Domain & Positioning (三大运营商政企服务与解决方案支撑岗)

**DICT-GovEnt-Copilot** is a vertical secondary development ("二编") built on top of `VectifyAI/PageIndex` (`v0.8.13`, MIT License), engineered specifically for **Telecom Carrier Government & Enterprise Services (三大运营商政企事业部：DICT 售前招投标支撑、云网融合方案偏离核查、售后 SLA 履约与 BSS/OSS 跨域工单智能分拨)**.

In China Mobile (中国移动), China Telecom (中国电信), and China Unicom (中国联通) Gov-Enterprise (政企 ToG/ToB) workflows, solution managers and service engineers face three mission-critical pain points that flat vector RAG fails to solve:

1. **100+ Page Government RFP Bidding Documents & Mandatory `★` Disqualification Clauses (政企招标书层级归属错乱与 `★` 号实质性废标条款漏检)**:
   - Public-sector DICT tenders (政务云信创扩容、医疗双活云网融合、5G+智慧矿山专网) have strict hierarchical chapters (`第一章 投标公告` -> `第二章 投标人须知与资格要求` -> `第三章 评标办法与商务技术评分细则` -> `第五章 采购需求与技术规范（分包一/分包二）` -> `第七章 合同与 SLA 违约条款`).
   - Flat fixed-window chunking loses chapter/package breadcrumbs (confusing Package 1政务云 specs with Package 2视频专网 specs, or bid bond 投标保证金 with performance bond 履约保证金) and truncates at `top_k=5`, missing mandatory `★` (`实质性废标条款`) items where **missing even 1 `★` clause disqualifies the entire bid**.
2. **Automated Point-to-Point Technical Deviation Table against Carrier DICT Product Catalog & Xinchuang Specs (政企产品库与国产化信创点对点偏离表自动核验)**:
   - Pre-sales support engineers spend late nights cross-checking RFP `★`/`▲` clauses against internal DICT product capabilities (MPLS-VPN/OTN 精品专线、天翼云/移动云/联通云信创底座、鲲鹏/海光 CPU、麒麟/统信 OS、达梦/OceanBase 数据库、国密 SM2/SM3/SM4、等保三级资质、5G UPF 下沉专网) to produce a **Point-to-Point Deviation Table (`正偏离` / `无偏离` / `负偏离废标预警`)**.
3. **Post-Sales SLA Breach Countdown, BSS/OSS Cross-Department Ticket Dispatch & Gov-Enterprise PII Redaction (售后 SLA 履约倒计时、跨域派单与政务涉敏数据不出域脱敏)**:
   - When a key Gov-Enterprise customer reports an outage or change request, support teams must match the customer's contract SLA tier (`AAA级重保` / `AA级关键业务` / `A级标准专线`), compute response/RTO recovery deadlines and breach penalty exposure, dispatch across internal carrier departments (`政企客户经理 AM`, `解决方案经理 SM`, `云网运营中心 NOC 专线班组`, `省云资源池运维组`, `网信安全与信创支撑中心`, `5G 行业专网维护组`), and perform **100% reversible PII/sensitive redaction** (手机号、身份证、统一社会信用代码、政企专线电路代号、政务内网 IP 段) before external LLM calls.

---

## 2. Environment & Engineering Invariants

- **Offline Verification Python Interpreter**:
  `C:\Users\Administrator\AppData\Local\Programs\Python\Python314\python.exe`
  - Available offline packages: Python 3.14 stdlib (`sqlite3`, `re`, `json`, `math`, `decimal`, `dataclasses`, `datetime`, `hashlib`, `unittest`, etc.), `pypdf`, `reportlab`, `PyYAML`, `httpx`, `jsonschema`.
  - **CRITICAL PACKAGE SURFACE RULE**: Check `pageindex/__init__.py` and `tests/test_package_surface.py`! `import pageindex` MUST remain 100% lazy (do NOT import `govent` eagerly at top of `pageindex/__init__.py`; instead add `"govent"` to `_SUBMODULES` in `pageindex/__init__.py` so `pageindex.govent` loads lazily on access and `test_import_pageindex_is_lazy` stays 100% green!).
  - Produce tree structures compatible with PageIndex's native node dict schema (`{"node_id": "0001", "title": "...", "page_index": 1, "text": "...", "nodes": [...]}`) so existing `pageindex.utils` tree navigation helpers (`get_node`, `get_node_path`, `create_node_mapping`) work seamlessly on `GovDocumentTreeBuilder` trees!
  - All tests MUST use `unittest.TestCase` (compatible with both `python -m unittest` offline and `pytest`) and explicitly specify `encoding="utf-8"`.

---

## 3. Three-Phase Implementation Roadmap

### Phase 1: Chinese Gov-Enterprise Document Tree Builder, Tree-Guided Hybrid Retriever & Point-to-Point Bid Deviation Auditor

Create `pageindex/govent/` and `tests/govent/`:

```text
pageindex/govent/
├── __init__.py
├── models.py          # GovDocument, TreeSectionNode, TenderClause, ProductCapability, DeviationItem, BidAuditReport, SLAContractSpec, WorkOrderDispatch, RedactionVault
├── tree_builder.py    # GovDocumentTreeBuilder: Markdown/TXT & PDF (pypdf) hierarchical outline parser (第X章/第X节/分包X/一、(一)/1.1) -> PageIndex-compatible tree + SQLite persistence + ★/▲/信创/资质/SLA clause extractor
├── tree_retriever.py  # TreeGuidedHybridRetriever: 2-stage Chapter/Package Tree Router + Subtree BM25 & Dense RRF + 100% Mandatory ★ Clause Sweep (with baseline_flat_chunk, tree_only_routing, govent_dict_full modes)
└── bid_auditor.py     # DictProductCatalog (telecom DICT cloud/network/5G/security/Xinchuang products) + PointToPointDeviationAuditor (正偏离 / 无偏离 / 负偏离废标高危预警)
```

#### Phase 1 Detailed Requirements:
1. **`tree_builder.py` (`GovDocumentTreeBuilder`)**:
   - Parse `.md`/`.txt` and multi-page `.pdf` (via `pypdf.PdfReader`) into a nested PageIndex-compatible tree (`node_id` `"0000"`, `"0001"`, ...), computing full ancestor `breadcrumb` (e.g., `"第五章 采购需求 > 分包一：政务信创云底座 > 5.1.2 计算与国产化要求"`) and `package_scope` (e.g. `"分包一"`, `"分包二"`, or `"通用"`).
   - Extract structured `TenderClause` records from tree leaf sections, identifying:
     - Priority markers: `MANDATORY_STAR` (`★`, `※`, `【实质性条款】`), `IMPORTANT_TRIANGLE` (`▲`), `STANDARD`.
     - Clause categories: `TECHNICAL`, `XINCHUANG` (鲲鹏/海光/飞腾/麒麟/统信UOS/达梦/OceanBase/人大金仓/东方通/国密SM2-SM3-SM4), `QUALIFICATION` (等保三级/云服务安全评估/CMMI5/通信工程总承包/同类业绩合同额), `SCORING` (评标分值与计算办法), `SLA_PENALTY` (可用率/响应恢复时限/违约金).
     - Quantitative thresholds & units (e.g., `availability >= 99.99%`, `latency <= 5 ms`, `cpu_cores >= 64`, `rto_minutes <= 30`, `project_experience_million >= 10`).
2. **`tree_retriever.py` (`TreeGuidedHybridRetriever`)**:
   - Persist document trees, clauses, and flat baseline chunks in SQLite.
   - **Two-Stage Tree-Guided Retrieval (`govent_dict_full`)**:
     - Stage 1: Score chapter/section tree nodes using title, breadcrumb, package scope (`分包一` vs `分包二` strict disambiguation!), and clause category intent to select relevant subtrees while pruning distracting chapters.
     - Stage 2: Within selected subtrees (plus global fallback with penalty), combine domain-aware `OkapiBM25` + `384-dim LocalGovEntDenseEmbedder` via `RRF (k=60)`, attaching full chapter breadcrumb citations (`[DOC:xxx | NODE:0012 | 第五章>分包一>5.1.2 | P.4]`).
     - Also provide `sweep_mandatory_clauses(doc_id, package_scope=None)` returning **100% of `★`/`▲` clauses** in document tree order without top-K truncation!
   - Implement clean ablation modes:
     - `baseline_flat_chunk`: Fixed 280-char flat window chunking without tree breadcrumbs or package scoping.
     - `tree_only_routing`: Pure PageIndex-style tree title/summary routing without hybrid leaf scoring or structured clause metadata.
     - `govent_dict_full`: Full Tree Routing + Package Scope Filtering + Subtree Hybrid BM25/Dense RRF + Structured Clause Boosting.
3. **`bid_auditor.py` (`DictProductCatalog` & `PointToPointDeviationAuditor`)**:
   - Ship a realistic built-in **运营商政企 DICT 标准产品与资质能力库** (covering 政企精品 OTN/MPLS-VPN 专线、SD-WAN 云网快线、信创政务专属云底座、5G 尊享专网 MEC/UPF 下沉、政企等保三级安全托管 MSSP、智算训推一体机、省级运营商资质证照池) AND allow registering custom product catalogs.
   - Compare every extracted `★` / `▲` / `QUALIFICATION` / `XINCHUANG` clause of a target RFP (and optional target `package_scope`) against the carrier catalog:
     - Compare numeric thresholds with unit normalization (`ms`, `%`, `Gbps`, `Mbps`, `核`, `TB`, `分钟`, `小时`, `万元`, `百万元`) and required Xinchuang/certification tags.
     - Classify each item into `"POSITIVE_DEVIATION"` (`正偏离`), `"ZERO_DEVIATION"` (`无偏离`), or `"NEGATIVE_DEVIATION"` (`负偏离`).
     - Flag any negative deviation on a `MANDATORY_STAR` (`★`) clause as `disqualification_risk=True` (`废标高危项`) and recommend concrete pre-sales remediation (e.g., `"升级政企OTN双路由精品专线方案"`, `"启用鲲鹏920+麒麟V10+达梦DM8信创资源池"`, `"联合具备对应专项资质的生态伙伴组成联合体投标"`).

---

### Phase 2: SLA Breach & BSS/OSS Work-Order Dispatcher, Reversible Gov-Enterprise PII Redaction, FastAPI Router & Stdio MCP Server

Extend `pageindex/govent/` and `tests/govent/`:

1. **`pageindex/govent/pii_guard.py` (`GovEntPIIGuard`)**:
   - Reversible sensitive-data redaction enforcing Gov-Enterprise data-residency compliance (`政务/政企涉敏数据脱敏不出域`):
     - Chinese mobile phones (`1[3-9]\d{9}`) & area-code landlines -> `<PHONE_N>`
     - 18-digit Resident ID cards -> `<ID_CARD_N>`
     - 18-char Unified Social Credit Codes (统一社会信用代码) -> `<CREDIT_CODE_N>`
     - Telecom dedicated circuit IDs (e.g. `GD-GZ-MPLS-20260108`, `BJ-ZW-OTN-8812`, `电路代号/专线编号: ...`) -> `<CIRCUIT_ID_N>`
     - Internal/Gov IPv4 & CIDR ranges (`10.x.x.x`, `172.16-31.x.x`, `192.168.x.x`, `59.255.x.x` 政务外网段) -> `<GOV_IP_N>`
     - Bank account numbers (16–20 digits in contract payment clauses) -> `<BANK_ACCT_N>`
   - Ensure deterministic placeholder ordering, idempotent handling, zero false redaction of ordinary RFP clause numbers (`5.1.2.1`) or SLA percentages (`99.99%`), and lossless `restore(redacted_text, vault)`.
2. **`pageindex/govent/sla_dispatcher.py` (`SLAComplianceEngine` & `WorkOrderDispatcher`)**:
   - Retrieve the customer's signed contract SLA tree section (tier `AAA` / `AA` / `A`, guaranteed availability, response time limit, RTO restoration deadline, penalty formula).
   - Parse incoming Gov-Enterprise customer tickets (outage reports, latency degradation, Xinchuang cloud scaling, 5G MEC slice faults, DDoS security alerts — automatically passing raw ticket text through `GovEntPIIGuard` first!).
   - Output `WorkOrderDispatch`:
     - `severity`: `"P0_CRITICAL"` (重保/政务核心中断) / `"P1_HIGH"` / `"P2_MAJOR"` / `"P3_NORMAL"`
     - `response_deadline_minutes` & `recovery_rto_minutes` & `breach_risk_level` & estimated `penalty_clause_ref` (citing exact contract tree breadcrumb!)
     - `primary_department` & `collaborating_departments` mapped accurately to carrier BSS/OSS teams:
       - `"云网运营中心(NOC专线与传输班组)"` (dedicated line / fiber / BGP / OTN / MPLS-VPN / packet loss / latency)
       - `"省云公司资源池运维组(政务云底座)"` (VM / bare-metal / Ceph storage / K8s / Kunpeng cloud host / database)
       - `"5G行业专网交付维护中心"` (5G UPF / MEC / gNodeB / industrial slice / AGV disconnection)
       - `"网信安全与信创支撑中心"` (DDoS / WAF / ransomware / 等保重保 / 国密网关告警)
       - `"政企解决方案支撑经理(SM)"` & `"政企客户经理(AM)"` (always attached on P0/P1 or change/expansion requests for customer communication!)
     - `customer_reply_template` (standardized carrier Gov-Enterprise assurance message, automatically restoring authorized circuit/contact fields locally when `restore_for_internal_bss=True`).
3. **`pageindex/govent/mcp_server.py` & `pageindex/govent/api.py`**:
   - `mcp_server.py`: Standard JSON-RPC 2.0 `stdio` MCP server (both newline-delimited and `Content-Length` framed) exposing 5 tools:
     - `govent_ingest_document`
     - `govent_tree_retrieve`
     - `govent_audit_bid_deviations`
     - `govent_dispatch_sla_ticket`
     - `govent_redact_sensitive_text`
   - `api.py`: Conditional FastAPI router/app factory (`create_govent_router`, `create_govent_app`) exposing `/api/govent/health`, `/api/govent/stats`, `POST /api/govent/documents`, `GET /api/govent/documents/{doc_id}/tree`, `POST /api/govent/retrieve`, `POST /api/govent/bid-audit`, `POST /api/govent/sla-dispatch`, and `POST /api/govent/pii-redact` (gracefully lazy if `fastapi` is absent in stdlib-only test runs).
4. **Update `pageindex/__init__.py`**:
   - Add `"govent"` to `_SUBMODULES` so `import pageindex; pageindex.govent` works cleanly while `import pageindex` stays 100% lazy!

---

### Phase 3: 18-Document Telecom Gov-Enterprise Corpus (Markdown + PDF), 36-Case Benchmark & Carrier Interview Guide

1. **Reproducible Benchmark Suite (`benchmarks/govent_bench/`)**:
   - `corpus.py`: Deterministically generate **18 realistic Telecom Carrier Gov-Enterprise DICT documents** (including multi-chapter Markdown documents AND real multi-page `.pdf` RFP tender documents generated via `reportlab` and parsed back via `pypdf`!):
     - 市政务云国产化信创二期扩容公开招标文件 (multi-package `分包一：信创云底座` vs `分包二：政务外网SD-WAN专网`, 20+ `★`/`▲` clauses, qualification & 100-point bid evaluation table)
     - 省三甲医院双活医疗云与双路由 OTN 精品专线服务合同 (AAA级 SLA 协议、RTO<=15min、违约赔付阶梯条款)
     - 大型能源集团 5G+智慧矿山 MEC 下沉专网建设招标技术规范书 (`★` UPF 下沉时延 `<=10ms`、防爆终端接入、信创数据库)
     - 智慧工业园区物联网与态势感知安全托管 (MSSP) 采购文件与合同 (AA级与 A级 SLA 条款)
     - 省级运营商政企 DICT 标准产品与信创能力底座目录
   - `dataset.py`: **36 golden benchmark cases** across 3 Telecom Gov-Enterprise core workflows:
     - **Category A (12 cases — Mandatory `★/▲` Clause Sweep & Xinchuang Point-to-Point Deviation Audit)**: Verifying 100% zero-omission extraction of `★` disqualification clauses and exact `正偏离 / 无偏离 / 负偏离废标预警` classification.
     - **Category B (12 cases — Multi-Chapter & Multi-Package Tree Reasoning)**: Cross-chapter commercial scoring rules, qualification thresholds, bond rules, and strict `分包一 vs 分包二` disambiguation where flat chunking suffers cross-package confusion.
     - **Category C (12 cases — SLA Breach Calculation, BSS/OSS Cross-Department Dispatch & Reversible PII Redaction)**: Real-world Gov-Enterprise outage/change tickets packed with phone numbers, ID cards, circuit IDs (`GD-GZ-OTN-...`), credit codes, and Gov intranet IPs.
   - `run_benchmark.py`:
     - Deterministically evaluates 3 ablation modes offline:
       1. `baseline_flat_chunk` (280-char flat chunking + dense/lexical similarity without tree routing or structured `★` sweep)
       2. `tree_only_routing` (PageIndex-style chapter tree routing without leaf hybrid RRF or structured clause auditor)
       3. `govent_dict_full` (Full DICT-GovEnt-Copilot: Tree Routing + Package Scope Disambiguation + Subtree Hybrid BM25/Dense RRF + `★` Mandatory Clause Sweep + Deviation Auditor + SLA Dispatcher + PII Guard)
     - Measures exact metrics: `MandatoryStarClauseRecall` (`★` 废标条款召回率), `CrossPackagePrecision` (跨分包精准率), `Recall@5`, `MRR`, `NDCG@5`, `DeviationAuditAccuracy`, `SLADispatchAccuracy`, `PIIRedactionRecall`, `PIIFalsePositiveRate`, `AvgLatencyMs`.
     - Writes `docs/GOVENT_BENCHMARK_REPORT.json` and `docs/GOVENT_BENCHMARK_REPORT.md`.
   - `test_govent_bench.py`: Offline `unittest.TestCase` (self-bootstrapping `sys.path`) verifying PDF+Markdown ingestion, repeatability, `PIIRedactionRecall == 1.0`, `PIIFalsePositiveRate == 0.0`, and clear ablation superiority of `govent_dict_full` over `baseline_flat_chunk`.
2. **Carrier Gov-Enterprise Portfolio & Interview Guide**:
   - Create `GOVENT_DICT_GUIDE_CN.md` at repository root tailored specifically for **三大运营商（中国移动/中国电信/中国联通）政企服务岗 / 政企解决方案支撑岗 / 政企数字化开发岗** campus recruitment:
     - DICT 业务痛点与 PageIndex 目录树推理的结合点（用政企面试官秒懂的语言讲透“防漏 `★` 废标项、点对点偏离表、云网融合信创适配、SLA 工单跨域分拨、政务数据脱敏不出域”）
     - Mermaid 架构图与业务流转图
     - 36 题三组消融评测实测结果表与客观工程边界说明
     - 零配置本地一键运行与 MCP / FastAPI 演示命令
     - 两版 STAR 简历模板（**版 A：投递运营商政企服务 / 解决方案支撑岗（偏业务+AI赋能）**；**版 B：投递运营商省公司/研究院/云公司 AI 与研发岗（偏架构+算法工程）**）
     - 6 道运营商政企岗高频「业务+技术」复合面试问答
   - Customize the top of `README.md` into a clean portfolio showcase for **DICT-GovEnt-Copilot — 基于 PageIndex 层级文档树推理的运营商政企招投标审查与 SLA 工单智能支撑系统** (folding the upstream PageIndex README inside `<details>` while keeping MIT License & original credits intact).
