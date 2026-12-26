# PTB-XL 预处理

本目录把原始 PTB-XL v1.0.3 数据转换为可直接用于深度学习实验的数据清单、标签和双采样率信号数组。

## 运行

建议在包含 `numpy`、`pandas` 的 Python 环境中执行：

```powershell
E:\Anaconda\python.exe preprocessing\prepare_ptbxl.py --data-dir data --output-dir processed --resolutions both
```

只生成元数据和标签，不生成大体积信号数组：

```powershell
E:\Anaconda\python.exe preprocessing\prepare_ptbxl.py --data-dir data --output-dir processed --resolutions none
```

执行信号一致性与物理合理性审计，并生成产物校验和：

```powershell
E:\Anaconda\python.exe preprocessing\audit_processed.py --processed-dir processed
E:\Anaconda\python.exe preprocessing\checksum_outputs.py --root . --output processed\SHA256SUMS.generated
```

## 输出

- `metadata_clean.csv`：清洗后的元数据、质量标志、官方数据划分与信号行号。
- `labels_diagnostic.csv`：5 个诊断超类、23 个诊断亚类、高置信度敏感性标签。
- `labels_rhythm.csv`、`labels_form.csv`：辅助任务的节律和形态 SCP 标签。
- `splits/train.csv`、`splits/val.csv`、`splits/test.csv`：主诊断任务划分。
- `splits_temporal/train.csv` 等：患者首次检查日期锚定的时间外推稳健性划分。
- `signals_100hz_mV.npy`、`signals_500hz_mV.npy`：`float32` 物理单位信号，形状为 `[N, T, 12]`。
- `normalization_100hz.csv`、`normalization_500hz.csv`：仅基于训练集的逐导联 `mean/std`。
- `preprocessing_report.json`：数据规模、排除数、标签统计、软件版本和输入文件摘要。
- `signal_audit.json`：双分辨率一致性、幅值分布和肢体导联关系审计。
- `SHA256SUMS.generated`：代码、方案和全部预处理产物的 SHA-256。

## 关键约束

1. 使用 `strat_fold` 1–8、9、10 作为训练、验证和测试，且已检查所有患者不跨折。
   另生成时间稳健性划分：患者首次记录早于 1997 年进入训练集，1997–1998 年进入验证集，1999 年起进入测试集；同一患者的所有 ECG 始终留在同一集合。
2. 标准主标签允许 SCP 置信度为 0 的编码，以保持与 PTB-XL 基准研究一致；`dx_hc_*` 是置信度不低于 50 的敏感性定义。
   进行高置信度敏感性分析时，没有任何 ≥50 标签的记录作为未知标签排除，不按全阴性处理。
3. 不做逐条记录 z-score。诊断相关的绝对电压被保留，深度模型应使用 `normalization_*.csv` 中的训练集统计量在 batch 内标准化。
4. 100 Hz 与 500 Hz 使用各自原生文件；若将 500 Hz 下采样至 100 Hz，应在模型代码中固定抗混叠方法并单独做一致性检查。
5. 411 条无诊断超类记录仍保留在信号数组中，但 `eligible_main=0`，不得进入主任务训练或评价。

## 相同带宽辅助实验

为避免每个 epoch 重复滤波，可一次性生成 0.5–40 Hz 零相位缓存：

```powershell
.\.venv-cuda\Scripts\python.exe preprocessing\build_common_bandpass_cache.py
```

缓存写入 `processed_bp40/`，`configs/aux_common_bandwidth_40hz.yaml` 会直接读取该目录。
