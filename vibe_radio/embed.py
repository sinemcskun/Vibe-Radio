"""Audio/text embeddings with a music CLAP model. Heavy imports are lazy so tests stay light."""
import inspect
import os
import tempfile

import numpy as np
import requests

SAMPLE_RATE = 48_000


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32).reshape(-1)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def _as_tensor(out, *attrs):
    """transformers versions differ: get_*_features may return a tensor or an output object."""
    import torch

    if isinstance(out, torch.Tensor):
        return out
    for a in attrs:
        val = getattr(out, a, None)
        if val is not None:
            return val
    raise TypeError(f"Beklenmeyen model çıktısı: {type(out)}")


class ClapEmbedder:
    def __init__(self, model_name: str):
        import torch
        from transformers import ClapModel, ClapProcessor

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        print(f"Ses modeli yükleniyor: {model_name} ({self.device}) — ilk seferde indirme biraz sürer…")
        self.model = ClapModel.from_pretrained(model_name).to(self.device).eval()
        self.processor = ClapProcessor.from_pretrained(model_name)

    def _process_audio(self, wav: np.ndarray):
        # older transformers name the argument "audios", newer ones "audio"
        params = inspect.signature(self.processor.__call__).parameters
        key = "audio" if "audio" in params else "audios"
        return self.processor(**{key: [wav]}, sampling_rate=SAMPLE_RATE, return_tensors="pt")

    def audio(self, preview_url: str) -> np.ndarray | None:
        """Downloads a 30s preview and returns a unit-length embedding (None on failure)."""
        import librosa

        try:
            raw = requests.get(preview_url, timeout=20).content
            # temp file (not BytesIO) so librosa can fall back to ffmpeg/audioread for mp3
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
                f.write(raw)
                tmp = f.name
            try:
                wav, _ = librosa.load(tmp, sr=SAMPLE_RATE, mono=True)
            finally:
                os.unlink(tmp)
        except Exception as exc:  # broken/expired preview, decoder missing, network
            print(f"  ! önizleme okunamadı: {exc.__class__.__name__}")
            return None
        if wav.size < SAMPLE_RATE * 3:
            return None
        inputs = self._process_audio(wav).to(self.device)
        with self.torch.no_grad():
            out = self.model.get_audio_features(**inputs)
        return _unit(_as_tensor(out, "audio_embeds", "pooler_output")[0].cpu().numpy())

    def text(self, prompt: str) -> np.ndarray:
        inputs = self.processor(text=[prompt], return_tensors="pt", padding=True).to(self.device)
        with self.torch.no_grad():
            out = self.model.get_text_features(**inputs)
        return _unit(_as_tensor(out, "text_embeds", "pooler_output")[0].cpu().numpy())
