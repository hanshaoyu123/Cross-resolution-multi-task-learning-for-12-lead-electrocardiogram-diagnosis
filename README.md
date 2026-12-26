# CRMT-ECG

基于 PTB-XL 的可复现跨分辨率多任务 12 导联 ECG 深度学习项目。主模型 CRMT-Net 同时接收原生 100 Hz 和 500 Hz 信号，使用分辨率专用前端、共享时序编码器、跨分辨率一致性约束和门控融合，并联合学习 5 个诊断超类、23 个诊断亚类和 12 个节律编码。

## 项目组成

- `preprocessing/`：原始 WFDB 到物理单位数组、标签、官方患者隔离划分和时间外推划分。
- `src/crmt_ecg/`：数据集、配对增强、模型、损失、训练、评价、校准和统计模块。
- `scripts/`：预处理后训练、评价、稳健性、交叉验证、预测一致性和绘图入口。
- `configs/`：主实验 M1–M6、辅助消融和稳健性条件。
- `tests/`：配置、数据、模型、损失和评价指标测试。
- `docs/research_protocol_PTBXL.md`：完整研究方案。
- `processed/`：预处理产物，两个信号数组合计约 6.3 GB。

## 环境

当前项目的正式 CUDA 环境位于：

```text
.\.venv-cuda\Scripts\python.exe
Python 3.14.6
PyTorch 2.14.0+cu130
CUDA 13.0
```

检查 CUDA：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\check_cuda.py
```

当前机器已确认：

- GPU：NVIDIA GeForce RTX 5060 Ti，16 GB，Compute Capability 12.0；
- PyTorch：`2.14.0+cu130`；
- CUDA：13.0；
- CUDA、AMP、卷积、反向传播和梯度同步均通过。

本机 Windows Application Control 会阻止 CUDA wheel 中的特定未签名 `shm.dll`。项目内环境使用同版本 CPU wheel 中 ABI 兼容且可加载的 `shm.dll` 解决该问题。需要重建环境时执行：

```powershell
.\setup_cuda_env.ps1
```

该脚本仅重建项目目录内的 `.venv-cuda`，不会修改系统 Python 或其他已有虚拟环境。项目脚本会通过 `scripts/common.py` 自动把 `src` 加入模块路径。

注意：在本机完成全部正式训练后，Windows Application Control 又陆续阻止了复制到项目环境中的其他未签名 CUDA DLL（包括 `c10.dll` 和 `caffe2_nvrtc.dll`）。因此当前 `.venv-cuda` 可能只能作为历史训练环境，不能保证再次导入 CUDA PyTorch。正式训练和检查点均已在阻止发生前完成；轻量后处理使用可正常工作的 CPU PyTorch 环境。

CPU 后处理示例：

```powershell
D:\shiyan01\.venv\Scripts\python.exe scripts\run_branch_ablation.py
D:\shiyan01\.venv\Scripts\python.exe scripts\run_calibration.py
D:\shiyan01\.venv\Scripts\python.exe scripts\posthoc_error_subgroups.py
D:\shiyan01\.venv\Scripts\python.exe scripts\analyze_representations.py
```

## 数据要求

训练前应确认：

- `processed/signals_100hz_mV.npy` 形状为 `[21799, 1000, 12]`；
- `processed/signals_500hz_mV.npy` 形状为 `[21799, 5000, 12]`；
- `processed/splits/{train,val,test}.csv` 存在；
- 所有划分文件都含 `ecg_id`、`patient_id`、`signal_row` 和 `dx_*` 标签；
- 患者不得跨划分集合。

原始数据和当前处理产物的生成方法见 `preprocessing/README.md`。

## 快速验证

直接执行完整冒烟流程：

```powershell
.\run_smoke.ps1
```

也可以逐步执行：

生成 96/32/32 条冒烟测试划分：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\make_subset_splits.py
```

运行单元测试：

```powershell
.\.venv-cuda\Scripts\python.exe -m pytest -q
```

在 CUDA 上完成一次 1 epoch 端到端训练：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\train.py `
  --config configs\main_m6_crmt.yaml `
  --run-dir runs\smoke_crmt `
  --set data.split_dir=processed/splits_smoke `
  --set training.epochs=1 `
  --set training.batch_size=16 `
  --set model.d_model=32 `
  --set model.hidden_channels=16 `
  --set evaluation.batch_size=16 `
  --set evaluation.bootstrap_samples=0
```

## 主实验

单个完整训练：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\train.py `
  --config configs\main_m6_crmt.yaml `
  --seed 42
```

运行 M1–M6 和多个随机种子：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\run_matrix.py `
  --configs configs\main_m1_100_single.yaml configs\main_m2_500_single.yaml configs\main_m3_100_multitask.yaml configs\main_m4_500_multitask.yaml configs\main_m5_dual_concat.yaml configs\main_m6_crmt.yaml `
  --seeds 42 2024 2025 2026 2027 `
  --output-dir runs\main_matrix
```

输出包括每个配置和种子的 `best.pt`、训练历史、验证阈值、测试预测、类别指标、训练摘要，以及 `matrix_results.csv` 和 `matrix_summary_by_config.csv`。

## 运行配置覆盖

任意配置项均可在命令行覆盖，值使用 YAML 语法：

```powershell
... --set training.epochs=30 --set model.dropout=0.3 --set data.sampler=multilabel
```

常用开关：

- `model.resolution=100|500|dual`
- `model.fusion=mean|concat|gated`
- `data.label_set=official|high_confidence`
- `data.bandpass.low_hz=0.5`
- `data.bandpass.high_hz=40.0`
- `tasks.use_subclass=true|false`
- `tasks.use_rhythm=true|false`
- `training.device=auto|cpu|cuda`

## 评价与分支消融

单独评价：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\evaluate.py `
  --config configs\main_m6_crmt.yaml `
  --checkpoint runs\main_matrix\main_m6_crmt_seed42\best.pt `
  --split test `
  --output runs\main_matrix\main_m6_crmt_seed42\test_reeval
```

评价双分辨率模型关闭另一个分支后的表现：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\evaluate.py `
  --config configs\main_m6_crmt.yaml `
  --checkpoint runs\main_matrix\main_m6_crmt_seed42\best.pt `
  --split test `
  --output runs\main_matrix\main_m6_crmt_seed42\branch_100 `
  --set evaluation.branch=100
```

将 `evaluation.branch` 改为 `500` 可得到另一分支结果。随后比较融合与分支预测：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\analyze_prediction_consistency.py `
  --fused runs\main_matrix\main_m6_crmt_seed42\test\predictions.npz `
  --branch runs\main_matrix\main_m6_crmt_seed42\branch_100\predictions.npz `
  --output runs\main_matrix\main_m6_crmt_seed42\branch_100_consistency.json
```

两个模型的患者级 bootstrap 性能差：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\compare_predictions.py `
  --a runs\main_matrix\main_m6_crmt_seed42\test\predictions.npz `
  --b runs\main_matrix\main_m4_500_multitask_seed42\test\predictions.npz `
  --output runs\main_matrix\m6_vs_m4.json
```

## 辅助与稳健性实验

辅助配置位于 `configs/aux_*.yaml`，可通过 `run_matrix.py` 批量运行。

仅在验证集进行随机超参数搜索：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\tune.py `
  --config configs\main_m6_crmt.yaml `
  --space configs\tuning_space.yaml `
  --trials 20 `
  --output-dir runs\tuning_m6
```

搜索脚本不会评价测试集，并在 `best_config.json` 保存验证集最优配置。

运行 18 种稳健性条件：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\run_robustness.py `
  --config configs\main_m6_crmt.yaml `
  --checkpoint runs\main_matrix\main_m6_crmt_seed42\best.pt `
  --conditions configs\robustness_conditions.yaml `
  --output runs\main_matrix\main_m6_crmt_seed42\robustness `
  --set evaluation.bootstrap_samples=0
```

## 交叉验证与时间外推

生成官方 10 折患者隔离交叉验证文件：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\make_cv_splits.py
```

对某折训练：

```powershell
... --set data.split_dir=processed/splits_cv/fold_01
```

时间外推使用：

```powershell
... --set data.split_dir=processed/splits_temporal
```

高置信度敏感性分析使用：

```powershell
... --set data.label_set=high_confidence
```

## 图表

```powershell
.\.venv-cuda\Scripts\python.exe scripts\make_figures.py `
  --prediction runs\main_matrix\main_m6_crmt_seed42\test\predictions.npz `
  --metrics runs\main_matrix\main_m6_crmt_seed42\test\metrics.json `
  --output-dir figures\main_m6_seed42 `
  --robustness-summary runs\main_matrix\main_m6_crmt_seed42\robustness\summary.csv
```

脚本生成 5 类 ROC、PR、校准曲线和稳健性 AUROC 图，输出 PNG 与 PDF。

正式实验后的机制与误差分析：

```powershell
D:\shiyan01\.venv\Scripts\python.exe scripts\run_branch_ablation.py
D:\shiyan01\.venv\Scripts\python.exe scripts\run_calibration.py
D:\shiyan01\.venv\Scripts\python.exe scripts\posthoc_error_subgroups.py
D:\shiyan01\.venv\Scripts\python.exe scripts\analyze_representations.py
```

结果写入 `results/posthoc/`。

正式主实验、辅助消融和稳健性报告分别位于：

- `results/README.md`
- `results/formal/formal_experiment_report.md`
- `results/auxiliary/auxiliary_experiment_report.md`
- `results/robustness/robustness_report.md`
- `docs/BSPC_submission_plan.md`：BSPC 投稿差距、补充实验和材料清单
- `docs/journal_recommendations.md`：基于当前证据的期刊优先级与投稿顺序
- `external/chapman_shaoxing/external_validation_report.md`：Chapman–Shaoxing 外部验证

## Chapman–Shaoxing 外部验证

当前固定模型外部验证结果：M4 五分类 Macro AUROC 为 `0.9061 ± 0.0036`，四类病理任务为 `0.8980 ± 0.0038`。本地 WFDB 文件为 45,152 条，但缺少患者 ID；因此只报告记录级 bootstrap，详细限制见外部验证报告。

原始 WFDB 与 SNOMED 标签审计：

```powershell
E:\Anaconda\python.exe preprocessing\audit_chapman_shaoxing.py
```

构建固定模型输入：

```powershell
E:\Anaconda\python.exe preprocessing\prepare_chapman_external.py
```

执行 5 个种子、M4/M6 的外部推断和汇总：

```powershell
D:\shiyan01\.venv\Scripts\python.exe scripts\run_external_validation.py
D:\shiyan01\.venv\Scripts\python.exe scripts\summarize_external_validation.py
D:\shiyan01\.venv\Scripts\python.exe scripts\compare_external_models.py
```

## 项目校验和

先运行结构与数据完整性预检：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\validate_project.py
```

再生成校验和：

```powershell
.\.venv-cuda\Scripts\python.exe scripts\checksum_project.py
```

生成 `SHA256SUMS.project`，覆盖源代码、配置、测试、方案、预处理清单和信号数组。

## 训练设计

- 主终点：5 个诊断超类的宏观 AUROC。
- 类别不平衡：训练集负正比正权重，权重上限默认 10。
- 多任务：诊断超类 + 层级亚类 + 节律；可选形态头。
- 跨分辨率：两前端对齐到相同时间网格，共享编码器权重，支持门控融合和一致性损失。
- 早停和阈值只在验证集上进行，测试集不参与任何选择。
- 评价保留逐样本预测和患者 ID，支持患者级 cluster bootstrap。
- 随机种子、完整解析配置、训练日志、检查点和指标均落盘。

## 注意事项

- 冒烟测试结果只验证程序流程，不能用于论文性能解释。
- CUDA 运行时已通过自检；重建环境后先运行 `scripts/check_cuda.py`。
- 不要把 `.npy` 原始数组直接提交到代码仓库；应通过目标期刊认可的数据仓库和 PTB-XL 获取方式分发。
- 站点和设备字段只用于亚组分析，当前主模型不使用这些采集中心变量。
