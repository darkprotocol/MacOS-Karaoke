"""Schritt 4: Qwen ueber mlx-lm, direkt im Prozess (kein Server, nur Apple Silicon)."""

from __future__ import annotations

import logging

from .transcribe import free_mlx_memory

log = logging.getLogger(__name__)


class MlxQwenLLM:
    """Kontextmanager: laedt das Modell beim Eintritt und entlaedt es beim Verlassen."""

    def __init__(self, model_path: str):
        # lokaler Ordner unter ./models (oder ein Hugging-Face-Name)
        self.model_path = model_path
        self._model = None
        self._tokenizer = None

    def __enter__(self) -> "MlxQwenLLM":
        try:
            from mlx_lm import load
        except ImportError as exc:
            raise RuntimeError(
                "mlx-lm ist nicht installiert. Es läuft nur auf einem Mac mit Apple Silicon."
            ) from exc
        log.info("Lade LLM %s", self.model_path)
        self._model, self._tokenizer = load(self.model_path)
        return self

    def __exit__(self, *exc_info) -> None:
        self._model = None
        self._tokenizer = None
        free_mlx_memory()

    def complete(self, messages: list[dict[str, str]], max_tokens: int) -> str:
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler

        if self._model is None or self._tokenizer is None:
            raise RuntimeError("Das LLM ist nicht geladen (nur innerhalb von 'with' benutzen).")
        # enable_thinking=False schaltet den Denkmodus im Chat-Template von Qwen ab.
        prompt = self._tokenizer.apply_chat_template(
            messages, add_generation_prompt=True, enable_thinking=False
        )
        return generate(
            self._model,
            self._tokenizer,
            prompt=prompt,
            max_tokens=max_tokens,
            sampler=make_sampler(temp=0.0),  # deterministisch
            verbose=False,
        )
