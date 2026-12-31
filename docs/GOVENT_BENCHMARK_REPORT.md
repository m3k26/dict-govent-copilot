# 政企 DICT 离线消融评测

18 份合成文档（3 PDF、15 Markdown），A/B/C 各 12 题。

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

## 统计口径

- A 按分包逐条微平均。分别计完整星号句、全部星号及三角句，前两组取前五条，完整组不限条数。偏离须同时命中中文标签和废标预警。
- B 按题平均。Recall@5 计算标注证据完整句覆盖率，MRR 使用前五条内首次命中倒数。NDCG@5 每个新增证据的结果记一次，理想排序每条证据各占一位。分包精度按前五条涉及的分包计，混包各计一次，通用段不计。
- C 逐票核对等级、主协办、风险、双时限与剩余分钟数、赔付出处。脱敏召回按24个敏感值计，误报按48个非敏感对照计，复原按整票计。
- — / JSON null 表示该组没有相应工具。C 的检索组仅查询合同，完整组另做独立脱敏复原及派单。耗时为36题平均墙钟毫秒，排除建库和判分，工作量不同，随机器负载波动。
