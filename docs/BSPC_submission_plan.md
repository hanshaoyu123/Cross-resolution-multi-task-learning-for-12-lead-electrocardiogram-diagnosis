# Biomedical Signal Processing and Control 投稿路线图

## 1. 当前完成度

| 模块 | 状态 | 说明 |
|---|---|---|
| PTB-XL 数据预处理 | 完成 | 双采样率、官方划分、时间外推、高置信度标签 |
| 主实验 | 完成 | M1–M6，每个配置 5 个随机种子 |
| 辅助消融 | 完成 | 相同带宽、对齐、层级、亚类、节律 |
| 稳健性 | 完成 | 18 种扰动、分支消融、时间外推、高置信度标签 |
| 交叉验证 | 完成 | M4 十折患者隔离交叉验证 |
| 后处理 | 完成 | 校准、阈值、亚组、错误、表征、gate |
| 可复现工程 | 完成 | 配置、脚本、测试、校验和、CUDA/CPU 环境说明 |
| 文献基准比较 | 未完成 | 需要与已发表 PTB-XL 结果按相同划分和指标比较 |
| 外部数据验证 | 已完成 | Chapman–Shaoxing 本地 45,152 条 WFDB 数据，24,796 条可评价 |
| 论文正文 | 未开始 | 已有结果，但尚未形成期刊稿件 |
| 投稿声明和附件 | 未开始 | CRediT、伦理、数据/代码、AI 使用等 |

## 2. 投稿定位必须调整

### 2.1 当前结果支持的结论

- 500 Hz 下，多任务学习优于对应单任务。
- 100 Hz 下，多任务增益不显著。
- 0.5–40 Hz 相同带宽后，CRMT-Net 与 M4 基本持平。
- 当前 CRMT-Net 没有优于更简单的 500 Hz 多任务模型 M4。
- 高频采样优势不明确，模型在严重噪声、低通和导联缺失下降明显。
- HYP 是主要薄弱类别。

### 2.2 不建议的定位

不要将论文写成：

- “提出优于现有方法的 CRMT-Net”；
- “跨分辨率融合显著提高诊断性能”；
- “500 Hz 保留了对诊断必不可少的高频信息”；
- “模型具有临床可部署性”。

这些表述与当前结果不一致，容易在审稿阶段被直接指出。

### 2.3 推荐定位

推荐将论文定位为：

> A reproducible evaluation of resolution–task interactions in multi-task 12-lead ECG diagnosis, with bandwidth-controlled and perturbation analyses on PTB-XL.

推荐标题之一：

1. **Cross-Resolution Multi-Task Learning for 12-Lead ECG Diagnosis: Resolution–Task Interactions and a Reproducible PTB-XL Benchmark**
2. **Does Higher Sampling Resolution Help? A Reproducible Multi-Task Deep Learning Study for 12-Lead ECG Diagnosis**
3. **Bandwidth-Controlled Evaluation of Cross-Resolution Multi-Task Deep Learning for 12-Lead ECG Diagnosis**

主模型建议使用 M4：500 Hz 多任务模型。CRMT-Net 作为机制验证与阴性结果，不作为主要性能贡献。

## 3. 投稿前最优先补充的研究

### 3.1 外部验证

已完成 Chapman–Shaoxing 外部测试。固定 M4 权重和阈值后，五分类 Macro AUROC 为 0.9061 ± 0.0036，四类病理任务为 0.8980 ± 0.0038。外部数据未参与训练、早停或阈值选择。

必须预先处理：

- 标签映射表及无法映射类别；
- 100/500 Hz 采样差异和滤波带宽；
- 不同设备和记录时长的适配；
- 外部数据中 NORM、MI、STTC、CD、HYP 的可评价样本数；
- 外部测试只用于最终评价，不用于调参；
- 外部验证前冻结模型和阈值；若重新校准，必须明确仅在外部验证集的一部分上完成。

当前外部验证仍有两个限制：本地发布版缺少患者 ID，只能进行记录级 bootstrap；本地实际 45,152 条文件与所附论文中的 25,770 条 SPH 数据版本不一致。论文中必须分别引用和说明，不能把两者混为同一版队列。

### 3.2 与已发表 PTB-XL 结果比较

建立系统比较表，包含：

- 研究、年份、模型类型；
- 使用 100 Hz 或 500 Hz；
- 训练/验证/测试折；
- 标签层级和置信度规则；
- Macro AUROC、Macro AUPRC、F1；
- 是否患者隔离、是否外部验证；
- 是否使用文本、人口学或额外数据。

只比较使用相同官方测试折和相同标签定义的数值；不同定义的结果不能直接排名。

### 3.3 频域机制分析

这是对 BSPC 最有吸引力的补充之一：

- 计算每个导联的相对频带功率：0–0.5、0.5–20、20–40、40–75、75–150、150–250 Hz；
- 比较五个诊断超类的频带能量；
- 比较 500 Hz 原生信号与 100 Hz 下采样信号在有效带宽内的相干性；
- 在 10/20/40/75/150 Hz 截止频率下重复 M4 测试；
- 使用患者聚类 bootstrap 给出频带差异的不确定性。

目标是解释为什么 40 Hz 低通和 500→100 Hz 重采样没有明显损失，以及 CRMT-Net 的优势为何在相同带宽后消失。

### 3.4 导联重要性分析

建议增加：

- 逐导联 occlude/permutation importance；
- I、II、III、aVR、aVL、aVF、V1–V6 缺失曲线；
- 按 NORM、MI、STTC、CD、HYP 分别计算导联重要性；
- 比较 M4 与 CRMT-Net 的导联依赖是否不同。

这能解释现有稳健性结果，并增强生物医学信号处理意义。

## 4. 论文结构

建议正文按以下结构组织：

1. Introduction：分辨率、滤波器带宽、多任务标签层级和可复现评价之间的缺口。
2. Related Work：PTB-XL 基准、ECG 多任务学习、跨采样率方法、外部验证要求。
3. Methods：队列、标签、划分、预处理、M1–M6、训练、阈值、评价和统计。
4. Results：
   - 5 个种子主结果；
   - 分辨率×任务交互；
   - CRMT-Net 与简单方法；
   - 相同带宽和任务消融；
   - 校准、亚组、错误和分支分析；
   - 噪声、降采样和导联缺失。
5. Discussion：为什么复杂融合未获益、HYP 漏诊、模型对 0.5–40 Hz 信息的依赖、外部验证需求。
6. Limitations：单数据库、类别不平衡、标签噪声、设备异质性、无真实临床结局。
7. Conclusion：500 Hz 多任务是当前稳定折中，但跨分辨率复杂融合没有形成超越简单模型的证据。

## 5. 主要科学与统计补充

- 对五个预设主比较进行 Benjamini–Hochberg FDR 校正。
- 所有主要结果同时报告 Macro AUROC、Macro AUPRC、Macro F1 和 95% CI。
- 逐类别结果报告阳性数、AUROC、AUPRC、敏感度、特异度和 PPV。
- 明确区分主分析、辅助分析和事后分析。
- 亚组分析只作探索性解释；如需确证，应预先定义并校正。
- 校准结果应说明温度缩放降低了 Brier score，但未持续降低 ECE。
- 不将时间外推或高置信度标签的绝对 AUROC 与官方折直接进行性能排名。

## 6. 最终图表

### 图

1. 研究流程与患者隔离划分。
2. 数据质量和五类标签分布。
3. 模型架构；M4 与 CRMT-Net 同时展示。
4. 5 个种子的主结果和置信区间。
5. 预设模型比较森林图。
6. 逐类别 ROC/PR 与敏感度/特异度。
7. 相同带宽、任务头和分支消融。
8. 校准曲线与风险分布。
9. 噪声、低通、重采样和导联缺失稳健性。
10. 年龄、性别、站点、设备和质量问题亚组。
11. 频谱分析、导联重要性和 t-SNE/gate 分析。

### 表

1. 样本、患者、人口学和标签分布。
2. M1–M6 五种子主结果。
3. 患者聚类 bootstrap 模型比较。
4. 辅助消融。
5. 稳健性与外部验证。
6. 与已发表 PTB-XL 方法比较。

所有图片优先提交矢量 PDF/EPS；栅格图至少 300 dpi；图内文字建议 7–10 pt，并保证单栏和双栏尺寸下可读。

## 7. BSPC 投稿文件清单

最终以投稿时 Elsevier Guide for Authors 为准：

- Title page：题目、作者、单位、通信作者、ORCID、邮箱；
- 匿名或非匿名主稿，按期刊当期要求；
- Abstract，通常控制在 250 词以内；
- 3–6 个关键词；
- Highlights，通常 3–5 条，每条尽量不超过 85 个字符；
- Main manuscript；
- CRediT 作者贡献声明；
- Declaration of competing interests；
- Funding statement；
- Ethics statement；
- Data availability statement；
- Code availability statement；
- Generative AI 使用声明；
- 参考文献及 DOI；
- 图注单独文件；
- 可编辑或高分辨率图片；
- Supplementary material；
- Cover letter；
- Suggested reviewers，如系统要求；
- Graphical abstract，如选择提交。

伦理与数据声明建议：

- 本研究使用公开、去标识化的 PTB-XL 数据，不涉及新的患者招募或干预；
- 引用 PTB-XL 原始论文和 PhysioNet 版本；
- 不把 PTB-XL 标签解释为独立临床金标准；
- 数据许可与再分发限制以 PhysioNet 和本地 LICENSE 为准。

## 8. 可复现附件

建议随论文提供：

- 完整训练与评估代码；
- 环境版本；
- 所有配置文件和随机种子；
- 数据下载与重建脚本；
- 划分清单；
- 模型权重或下载地址；
- 逐样本预测；
- 统计脚本；
- `SHA256SUMS.project`；
- TRIPOD+AI 检查表；
- PROBAST 风险偏倚评估说明。

代码与配置建议上传 GitHub 后创建 Zenodo 快照并获取 DOI。不要在补充材料中直接分发未经确认许可的大体积原始信号。

## 9. 投稿前门禁条件

达到以下条件后再投稿：

- 标题和摘要不再暗示 CRMT-Net 已超过最佳基线；
- 至少完成文献基准表；
- 主结果、亚组和稳健性统计口径一致；
- 外部验证完成，或明确降低结论强度并解释原因；
- 所有图片通过尺寸、字体、DPI 和可读性检查；
- 所有数据、代码、伦理、利益冲突和 AI 使用声明完整；
- 作者顺序、通信作者和基金信息已由全体作者确认；
- 全文经过专业英文润色和最终查重。
