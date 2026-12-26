# 实验配置

所有配置继承 `base.yaml`。单个配置可通过脚本的 `--set key=value` 继续覆盖，无需复制文件。

| 配置 | 输入 | 任务 | 作用 |
|---|---|---|---|
| `main_m1_100_single.yaml` | 100 Hz | 5 超类 | 低采样率单任务基线 |
| `main_m2_500_single.yaml` | 500 Hz | 5 超类 | 高采样率单任务基线 |
| `main_m3_100_multitask.yaml` | 100 Hz | 5+23+12 | 100 Hz 多任务效应 |
| `main_m4_500_multitask.yaml` | 500 Hz | 5+23+12 | 500 Hz 多任务效应 |
| `main_m5_dual_concat.yaml` | 双分辨率 | 5+23+12 | 简单拼接融合对照 |
| `main_m6_crmt.yaml` | 双分辨率 | 5+23+12 | 门控融合、对齐和层级约束 |
| `aux_common_bandwidth_40hz.yaml` | 双分辨率 | 5+23+12 | 相同 0.5–40 Hz 带宽分析 |
| `aux_no_alignment.yaml` | 双分辨率 | 5+23+12 | 去除跨分辨率一致性损失 |
| `aux_no_hierarchy.yaml` | 双分辨率 | 5+23+12 | 去除层级 noisy-OR 约束 |
| `aux_no_subclass.yaml` | 双分辨率 | 5+12 | 去除亚类任务 |
| `aux_no_rhythm.yaml` | 双分辨率 | 5+23 | 去除节律任务 |

`robustness_conditions.yaml` 定义 18 种评价条件，包括高斯噪声、基线漂移、肌电噪声、突发噪声、低通、重采样、导联缺失和幅值缩放。

## 路径覆盖

- 主实验：`data.split_dir=processed/splits`
- 时间外推：`data.split_dir=processed/splits_temporal`
- 交叉验证第 k 折：`data.split_dir=processed/splits_cv/fold_0k`
- 小样本冒烟：`data.split_dir=processed/splits_smoke`

## 运行环境覆盖

```text
training.device=cuda
training.batch_size=128
training.num_workers=4
model.d_model=192
```

必须保证对照实验的数据划分、标签定义和随机种子一致；超参数搜索只能使用验证集。

