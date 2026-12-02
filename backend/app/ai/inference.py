import threading
from pathlib import Path

import numpy as np
import torch

from app.ai.aam_softmax import WeightedAAMSoftmax
from app.ai.audio_io import prepare_model_input
from app.ai.rawnet2 import RawNet2

_LOCK = threading.Lock()
_CACHE = {"path": None, "bundle": None, "error": None}


class ModelNotReady(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        self.code = "model_unavailable"


def reset_model_cache():
    with _LOCK:
        _CACHE["path"] = None
        _CACHE["bundle"] = None
        _CACHE["error"] = None


def _build(meta):
    channels = tuple(meta.get("channels", [32, 64, 64]))
    backbone = RawNet2(
        channels=channels,
        embedding_dim=int(meta.get("embedding_dim", 64)),
        sample_rate=int(meta.get("sample_rate", 16000)),
        sinc_kernel=int(meta.get("sinc_kernel", 129)),
        sinc_stride=int(meta.get("sinc_stride", 16)),
    )
    head = WeightedAAMSoftmax(
        in_features=int(meta.get("embedding_dim", 64)),
        out_features=2,
        scale=float(meta.get("scale", 30.0)),
        margin=float(meta.get("margin", 0.2)),
    )
    return backbone, head


def load_checkpoint(path):
    checkpoint_path = Path(path)
    if not checkpoint_path.is_file():
        raise ModelNotReady(
            "No trained RawNet2 checkpoint was found at "
            f"{checkpoint_path}. Run ml/training/train_rawnet2.py. "
            "A proxy corpus can create a bootstrap checkpoint. "
            "ASVspoof weights are not bundled and must be trained from a labelled dataset."
        )
    try:
        payload = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
        meta = payload["meta"]
        backbone, head = _build(meta)
        backbone.load_state_dict(payload["backbone"])
        head.load_state_dict(payload["aam"])
    except ModelNotReady:
        raise
    except Exception as exc:
        raise ModelNotReady(f"The voice checkpoint could not be loaded: {exc}") from exc
    backbone.eval()
    head.eval()
    return {"backbone": backbone, "head": head, "meta": meta, "path": str(checkpoint_path)}


def get_bundle(path):
    with _LOCK:
        if _CACHE["path"] == str(path) and (_CACHE["bundle"] is not None or _CACHE["error"] is not None):
            if _CACHE["error"] is not None:
                raise ModelNotReady(_CACHE["error"])
            return _CACHE["bundle"]
        try:
            bundle = load_checkpoint(path)
        except ModelNotReady as exc:
            _CACHE["path"] = str(path)
            _CACHE["bundle"] = None
            _CACHE["error"] = str(exc)
            raise
        _CACHE["path"] = str(path)
        _CACHE["bundle"] = bundle
        _CACHE["error"] = None
        return bundle


def predict_waveform(audio, sample_rate, checkpoint_path):
    bundle = get_bundle(checkpoint_path)
    meta = bundle["meta"]
    prepared = prepare_model_input(
        audio,
        sample_rate,
        int(meta.get("sample_rate", 16000)),
        int(meta.get("samples", 16000)),
    )
    tensor = torch.from_numpy(np.ascontiguousarray(prepared)).unsqueeze(0)
    with torch.no_grad():
        embedding = bundle["backbone"](tensor)
        probabilities = bundle["head"].probabilities(embedding).squeeze(0).cpu().numpy()
    classes = list(meta.get("classes", ["genuine", "synthetic"]))
    genuine = float(probabilities[0])
    synthetic = float(probabilities[1])
    top = max(genuine, synthetic)
    margin = abs(genuine - synthetic)
    threshold = float(meta.get("uncertain_threshold", 0.62))
    margin_limit = float(meta.get("uncertain_margin", 0.12))
    if top < threshold or margin < margin_limit:
        label = "uncertain"
    else:
        label = classes[0] if genuine >= synthetic else classes[1]
    return {
        "label": label,
        "confidence": round(top, 6),
        "probabilities": {classes[0]: round(genuine, 6), classes[1]: round(synthetic, 6)},
        "model_version": meta.get("model_version", "rawnet2-simam-aam"),
        "dataset": meta.get("dataset", "unknown"),
        "dataset_note": meta.get("dataset_note", ""),
        "threshold": threshold,
    }
