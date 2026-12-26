# 当前稿件可投期刊建议

## 先给结论

**第一推荐仍然是 Biomedical Signal Processing and Control (BSPC)。**

当前论文最有价值的结论是：

- 原生 100/500 Hz 与任务类型存在交互；
- 500 Hz 多任务模型内部和外部均表现稳健；
- 复杂跨分辨率 CRMT-Net 没有优于更简单的 M4；
- 0.5–40 Hz 带宽控制和外部验证揭示了高频信息的边界。

这适合技术评估、信号处理和可复现方法论文，而不是“提出全新 SOTA 模型”的论文。

## 推荐投稿顺序

| 顺序 | 期刊 | 匹配度 | 当前可行性 | 主要理由 |
|---|---|---:|---:|---|
| 1 | Biomedical Signal Processing and Control | 很高 | 中高 | 直接覆盖 12 导联信号、采样率、深度学习与外部评价 |
| 2 | Computer Methods and Programs in Biomedicine | 高 | 中高 | 重视完整方法流程、验证、软件和可复现性 |
| 3 | Physiological Measurement | 高 | 中 | 适合 ECG 算法开发、外部验证与性能边界分析 |
| 4 | Computers in Biology and Medicine | 中高 | 中等 | 需要更强的方法创新或临床意义；建议补充频域和导联机制分析 |
| 5 | Scientific Reports | 中等 | 中高 | 重视技术可靠性和完整验证，可接受中性/阴性结果，但新颖性评价较宽 |

BSPC 首页被拒后，优先转投 Computer Methods and Programs in Biomedicine 或 Physiological Measurement，而不是立刻改投影响因子明显更低的期刊。

## 暂不推荐作为首选

### IEEE Journal of Biomedical and Health Informatics

期刊定位很好，但当前外部数据没有患者 ID、五分类标签只能部分映射，MI 外部阳性仅 205 例，且没有新的高性能模型。直接投稿风险偏高。

### Artificial Intelligence in Medicine / npj Digital Medicine

这类期刊更看重方法创新、临床价值和跨中心验证。当前工作更适合“严谨评估 + 负结果 + 可复现”的研究定位，暂不建议作为首选。

### IEEE Access / PLOS ONE

可以作为后期保底选择，但会弱化生物医学信号处理的专业定位。只有在 BSPC、CMPB 和 Physiological Measurement 均反馈不适合后才考虑。

## 各期刊的强调重点

### BSPC

突出：

- 100/500 Hz 分辨率与多任务交互；
- 0.5–40 Hz 带宽控制；
- 频带、导联缺失和噪声稳健性；
- 外部标签协调评估；
- 计算复杂度与融合收益不匹配。

### Computer Methods and Programs in Biomedicine

突出：

- 完整可复现软件链路；
- 配置化实验设计；
- 检查点、校验和及逐样本预测；
- 跨数据源实现细节和缺失数据限制。

### Physiological Measurement

突出：

- ECG 采样率和有效带宽；
- 不同诊断类别对信号质量的依赖；
- 外部队列性能变化及校准退化；
- 对临床可接受性的保守解释。

### Computers in Biology and Medicine

建议先补充：

- 完整频域功率分析；
- 逐导联 occlusion/permutation importance；
- 至少一个更接近临床任务的比较实验；
- 更强的外部标签确认。

## 当前稿件需要补强的位置

1. 将 M4 定位为主模型，将 CRMT-Net 定位为跨分辨率机制和阴性结果。
2. 将外部五分类 NORM 结果降为辅助；主外部终点采用 MI/STTC/CD/HYP 四类病理。
3. 明确本地 Chapman–Shaoxing 文件为 45,152 条，而所附论文描述 25,770 条，二者不可混为同一版队列。
4. 明确外部数据缺少患者 ID，置信区间为记录级 bootstrap。
5. 在摘要和讨论中强调“适度可迁移”和“校准及 STTC 性能下降”，避免临床泛化过度声明。

## 判断

当前实验材料和可复现工程足以支撑 BSPC 投稿。决定录用与否的核心将不再是实验数量，而是：

- 标题、摘要和贡献是否与真实的阴性/中性结果一致；
- 外部验证标签映射是否透明；
- 论文是否把重点放在信号分辨率和带宽机制，而非虚构模型优越性。

