from __future__ import annotations

import threading
from pathlib import Path

MODEL_REPO = "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
MODEL_FILE = "qwen2.5-1.5b-instruct-q4_k_m.gguf"
# About 1.1 GB of weights. Refuse to map them when the machine is already swapping.
COMFORTABLE_AVAILABLE_MB = 2600

_LOCK = threading.Lock()
_PLANNER: LlamaPlanner | None = None


class LlamaPlanner:
    """Small local instruct model. It only chooses the next catalog action."""

    def __init__(self, model_path: Path | None = None) -> None:
        self.model_path = model_path
        self._llm = None

    def ensure(self) -> None:
        if self._llm is not None:
            return
        assert_ram_for_model()
        path = self.model_path or download_model()
        from llama_cpp import Llama

        self._llm = Llama(
            model_path=str(path),
            n_ctx=1024,
            n_threads=2,
            n_threads_batch=2,
            n_batch=64,
            n_gpu_layers=0,
            use_mmap=True,
            use_mlock=False,
            verbose=False,
        )

    def complete(self, system: str, user: str) -> str:
        self.ensure()
        assert self._llm is not None
        result = self._llm.create_chat_completion(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.0,
            max_tokens=120,
            seed=1,
        )
        return str(result["choices"][0]["message"].get("content") or "")


def download_model() -> Path:
    from huggingface_hub import hf_hub_download

    path = hf_hub_download(repo_id=MODEL_REPO, filename=MODEL_FILE)
    return Path(path)


def memory_mb() -> tuple[int, int]:
    available = swap_free = 0
    with open("/proc/meminfo", encoding="utf-8") as handle:
        for line in handle:
            key, raw = line.split(":", 1)
            amount = int(raw.split()[0]) // 1024
            if key == "MemAvailable":
                available = amount
            elif key == "SwapFree":
                swap_free = amount
    return available, swap_free


def ram_is_safe(available_mb: int, swap_free_mb: int) -> bool:
    if available_mb >= 3400:
        return True
    return available_mb >= COMFORTABLE_AVAILABLE_MB and swap_free_mb >= 1500


def assert_ram_for_model() -> None:
    available, swap_free = memory_mb()
    if ram_is_safe(available, swap_free):
        return
    raise MemoryError(
        f"Not enough free memory to load the model safely "
        f"({available} MB available, {swap_free} MB swap free). "
        "Close the browser and other heavy apps, then search again. "
        "Recognition will not load a 1.1 GB model into a machine that is already swapping."
    )


def get_planner() -> LlamaPlanner:
    global _PLANNER
    with _LOCK:
        if _PLANNER is None:
            _PLANNER = LlamaPlanner()
        return _PLANNER
