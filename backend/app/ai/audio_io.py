import hashlib
import wave
from pathlib import Path

import numpy as np

try:
    from scipy.signal import resample_poly
except ImportError:  # pragma: no cover
    resample_poly = None


class AudioValidationError(ValueError):
    def __init__(self, message, code="invalid_audio"):
        super().__init__(message)
        self.code = code


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_wav(path):
    try:
        handle = wave.open(str(path), "rb")
    except wave.Error as exc:
        raise AudioValidationError("The WAV file could not be read.", "invalid_wav") from exc
    with handle:
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        sample_rate = handle.getframerate()
        frame_count = handle.getnframes()
        raw = handle.readframes(frame_count)
    if frame_count <= 0 or not raw:
        raise AudioValidationError("The audio file is empty.", "empty_audio")
    if sample_width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 1:
        data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise AudioValidationError("Only 8-bit, 16-bit, and 32-bit PCM WAV files are supported.", "unsupported_pcm")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    return data.astype(np.float32), int(sample_rate)


def _read_soundfile(path):
    try:
        import soundfile as sf
    except ImportError as exc:
        raise AudioValidationError(
            "FLAC and OGG decoding needs the optional soundfile package and libsndfile.",
            "decoder_missing",
        ) from exc
    try:
        data, sample_rate = sf.read(str(path), always_2d=True, dtype="float32")
    except Exception as exc:
        raise AudioValidationError("The audio file could not be decoded.", "invalid_audio") from exc
    if data.size == 0:
        raise AudioValidationError("The audio file is empty.", "empty_audio")
    return data.mean(axis=1).astype(np.float32), int(sample_rate)


def load_audio(path):
    suffix = Path(path).suffix.lower()
    if suffix == ".wav":
        audio, sample_rate = _read_wav(path)
    elif suffix in {".flac", ".ogg"}:
        audio, sample_rate = _read_soundfile(path)
    elif suffix == ".mp3":
        raise AudioValidationError(
            "MP3 uploads are rejected until ffmpeg is installed. Export a PCM WAV file and upload that.",
            "unsupported_format",
        )
    else:
        raise AudioValidationError("Upload a WAV, FLAC, or OGG file.", "unsupported_format")
    if sample_rate < 4000 or sample_rate > 96000:
        raise AudioValidationError("Sample rate must be between 4000 Hz and 96000 Hz.", "invalid_sample_rate")
    if not np.isfinite(audio).all():
        raise AudioValidationError("The audio contains non-finite samples.", "invalid_audio")
    return audio, sample_rate


def resample(audio, source_rate, target_rate):
    if source_rate == target_rate:
        return audio.astype(np.float32)
    if resample_poly is None:
        duration = len(audio) / float(source_rate)
        target_length = max(1, int(round(duration * target_rate)))
        x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_length, endpoint=False)
        return np.interp(x_new, x_old, audio).astype(np.float32)
    from math import gcd

    divisor = gcd(int(source_rate), int(target_rate))
    converted = resample_poly(audio, int(target_rate) // divisor, int(source_rate) // divisor)
    return np.asarray(converted, dtype=np.float32)


def fit_length(audio, samples, training=False, rng=None):
    audio = np.asarray(audio, dtype=np.float32)
    if len(audio) > samples:
        if training:
            start = int(rng.integers(0, len(audio) - samples + 1))
        else:
            start = (len(audio) - samples) // 2
        audio = audio[start : start + samples]
    elif len(audio) < samples:
        pad = samples - len(audio)
        left = pad // 2
        audio = np.pad(audio, (left, pad - left))
    return audio.astype(np.float32)


def peak_normalize(audio):
    audio = np.asarray(audio, dtype=np.float32)
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if peak < 1e-8:
        raise AudioValidationError("The audio is silent.", "silent_audio")
    return (audio / peak * 0.95).astype(np.float32)


def extract_features(audio, sample_rate):
    audio = np.asarray(audio, dtype=np.float32)
    if len(audio) == 0:
        raise AudioValidationError("The audio is empty.", "empty_audio")
    spectrum = np.abs(np.fft.rfft(audio))
    freqs = np.fft.rfftfreq(len(audio), d=1.0 / sample_rate)
    centroid = float((freqs * spectrum).sum() / (spectrum.sum() + 1e-8))
    signs = np.sign(audio)
    signs[signs == 0] = 1
    zero_crossings = float(np.mean(np.abs(np.diff(signs)) > 0)) if len(audio) > 1 else 0.0
    return {
        "sample_rate": int(sample_rate),
        "duration_seconds": round(len(audio) / float(sample_rate), 4),
        "rms": round(float(np.sqrt(np.mean(np.square(audio)))), 6),
        "spectral_centroid_hz": round(centroid, 2),
        "zero_crossing_rate": round(zero_crossings, 6),
        "clip_fraction": round(float(np.mean(np.abs(audio) > 0.99)), 6),
    }


def prepare_model_input(audio, sample_rate, target_rate, samples):
    normalized = peak_normalize(audio)
    converted = resample(normalized, sample_rate, target_rate)
    return fit_length(converted, samples, training=False)
