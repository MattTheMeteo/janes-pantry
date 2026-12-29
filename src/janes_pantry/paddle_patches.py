"""Targeted runtime workarounds for PaddlePaddle / PaddleOCR-VL bugs.

Paddle and PaddleX are imported lazily inside each helper so that CLI startup,
the cloud worker, and unit tests do not pay PaddleX import cost or write to
``~/.paddlex`` unless OCR inference is actually initialized.
"""

from functools import cache
from typing import Any


@cache
def avoid_redundant_device_copy() -> None:
    """Skip PaddleX's redundant same-device copy of preprocessed tensors.

    ``DocVLMLocalPredictor.process()`` replaces its preprocessed ``data`` dict
    with the result of ``_switch_inputs_to_device(data)``. The stock helper
    calls ``paddle.to_tensor(tensor, place=device)`` even when the tensor is
    already on that device, which allocates a new tensor and queues an async
    GPU-to-GPU copy before the source tensors are dropped. With Paddle 3.4.0's
    stream-safe CUDA allocator that can deadlock the first embedding kernel.

    Keep already-on-device tensors in place, and synchronize only if an actual
    cross-device copy is needed. Verified with paddlepaddle-gpu 3.4.0; re-test
    when upgrading Paddle or PaddleX.
    """
    import paddle
    import paddlex.inference.models.doc_vlm.predictor as doc_vlm_predictor

    predictor_cls = doc_vlm_predictor.DocVLMLocalPredictor

    def _switch_inputs_to_device(self: Any, input_dict: dict[str, Any]) -> dict[str, Any]:
        if self.device is None:
            return input_dict
        target = paddle.device._convert_to_place(self.device)
        moved: dict[str, Any] = {}
        copied = False
        for key, value in input_dict.items():
            if not isinstance(value, paddle.Tensor) or value.place == target:
                moved[key] = value
            else:
                moved[key] = paddle.to_tensor(value, place=self.device)
                copied = True
        if copied:
            paddle.device.synchronize(self.device)
        return moved

    predictor_cls._switch_inputs_to_device = _switch_inputs_to_device  # type: ignore[method-assign]


@cache
def install_truncation_monitor() -> None:
    """Flag generations that hit ``max_new_tokens`` without emitting EOS.

    PaddleOCR-VL's predictor discards the generated token IDs after decoding,
    so truncation is otherwise invisible in the returned text. The wrapper
    leaves generation behavior unchanged and only records a flag on the model
    instance when any sequence finishes without an EOS token.
    """
    from paddlex.inference.models.doc_vlm.modeling.paddleocr_vl._paddleocr_vl import (
        PaddleOCRVLForConditionalGeneration,
    )

    install_truncation_monitor_on(PaddleOCRVLForConditionalGeneration)


def install_truncation_monitor_on(model_cls: type[Any]) -> None:
    """Wrap ``model_cls.generate`` to set ``_janes_pantry_truncated`` on truncation."""
    original_generate = model_cls.generate
    if getattr(original_generate, "_janes_pantry_truncation_monitor", False):
        return

    def generate(self: Any, inputs: Any, **kwargs: Any) -> Any:
        result = original_generate(self, inputs, **kwargs)
        max_new_tokens = kwargs.get("max_new_tokens")
        if max_new_tokens is None:
            return result

        ids = result[0] if isinstance(result, tuple) else result
        eos_token_id = getattr(self.config, "eos_token_id", None)
        if eos_token_id is None:
            eos_token_id = getattr(self.generation_config, "eos_token_id", None)
        if eos_token_id is None:
            return result

        eos_ids = (
            set(eos_token_id)
            if isinstance(eos_token_id, (list, tuple, set))
            else {eos_token_id}
        )
        rows = ids.tolist()
        if rows and not isinstance(rows[0], list):
            rows = [rows]

        def row_truncated(row: list[int]) -> bool:
            if not row or eos_ids.intersection(row):
                return False
            return len(row) >= max_new_tokens

        if any(row_truncated(row) for row in rows):
            setattr(self, "_janes_pantry_truncated", True)  # noqa: B010
        return result

    setattr(generate, "_janes_pantry_truncation_monitor", True)  # noqa: B010
    model_cls.generate = generate


def get_generation_model(ocr: object) -> Any | None:
    """Return the underlying VLM generation model if accessible."""
    pipeline = getattr(ocr, "paddlex_pipeline", None)
    predictor = getattr(pipeline, "vl_rec_model", None)
    model = getattr(predictor, "infer", None)
    if model is None:
        return None
    from paddlex.inference.models.doc_vlm.modeling.paddleocr_vl._paddleocr_vl import (
        PaddleOCRVLForConditionalGeneration,
    )

    return model if isinstance(model, PaddleOCRVLForConditionalGeneration) else None
