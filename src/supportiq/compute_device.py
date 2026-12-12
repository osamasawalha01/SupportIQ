"""Resolve the query encoder device once at startup."""

from typing import Literal

from supportiq.dense_encoder import Device

type ComputeMode = Literal["auto", "cpu", "cuda"]

CUDA_UNAVAILABLE = (
    "NVIDIA CUDA is unavailable. Check the NVIDIA driver and the dense CUDA "
    "installation, or restart with --compute-device cpu."
)


class CudaUnavailableError(RuntimeError):
    pass


def resolve_device(mode: ComputeMode) -> Device:
    if mode == "cpu":
        return "cpu"

    import torch

    try:
        if torch.cuda.is_available():
            # Availability alone does not establish that the build can run a kernel
            # on the selected GPU. Do not load weights or open the index here.
            torch.ones(1, device="cuda", dtype=torch.float16).add_(1)
            torch.cuda.synchronize()
            return "cuda"
    except torch.OutOfMemoryError:
        raise
    except RuntimeError:
        # Driver and kernel compatibility failures are reported without raw details.
        pass
    if mode == "cuda":
        raise CudaUnavailableError(CUDA_UNAVAILABLE)
    return "cpu"
