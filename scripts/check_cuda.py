#!/usr/bin/env python
"""Validate PyTorch CUDA, AMP, convolution, backward and synchronization."""

from __future__ import annotations

import argparse
import platform
import sys
import time
from pathlib import Path

import torch

from common import PROJECT_ROOT

from crmt_ecg.utils import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("CUDA_VALIDATION.json"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not torch.cuda.is_available():
        raise RuntimeError(
            "torch.cuda.is_available() is False; CUDA validation cannot continue"
        )
    device = torch.device("cuda")
    properties = torch.cuda.get_device_properties(0)
    started = time.perf_counter()

    x = torch.randn(8, 12, 5000, device=device, requires_grad=True)
    convolution = torch.nn.Conv1d(12, 32, kernel_size=7, stride=5, padding=3).to(device)
    with torch.amp.autocast(device_type="cuda", enabled=True):
        features = torch.nn.functional.gelu(convolution(x))
        loss = features.float().square().mean()
    loss.backward()
    torch.cuda.synchronize()
    elapsed = time.perf_counter() - started

    report = {
        "status": "PASS",
        "python_executable": sys.executable,
        "python_version": sys.version,
        "platform": platform.platform(),
        "torch_version": torch.__version__,
        "torch_cuda_version": torch.version.cuda,
        "cudnn_version": torch.backends.cudnn.version(),
        "cuda_available": torch.cuda.is_available(),
        "device_count": torch.cuda.device_count(),
        "device_name": properties.name,
        "device_capability": [properties.major, properties.minor],
        "device_total_memory_bytes": properties.total_memory,
        "amp_forward_backward": True,
        "loss": float(loss.detach().cpu()),
        "gradient_finite": bool(torch.isfinite(convolution.weight.grad).all().item()),
        "elapsed_seconds": elapsed,
    }
    output = args.output if args.output.is_absolute() else PROJECT_ROOT / args.output
    write_json(output, report)
    print(f"CUDA validation PASS: {output}")
    print(
        f"{properties.name} | PyTorch {torch.__version__} | "
        f"CUDA {torch.version.cuda} | cuDNN {torch.backends.cudnn.version()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

