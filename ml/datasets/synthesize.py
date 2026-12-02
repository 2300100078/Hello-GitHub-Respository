"""Create labelled proxy waveforms.

These are not recordings of people and they are not ASVspoof. They exist so the
RawNet2 training script can be executed offline. Harmonic, jittered vowels stand
in for bonafide speech. Frozen, clipped, frame-copied buzzes stand in for spoofed
audio. Train on ASVspoof or another labelled speech corpus before claiming
real-world deepfake detection accuracy.
"""

import wave
from pathlib import Path

import numpy as np


def write_wav(path, audio, sample_rate=16000):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(audio, -1, 1)
    pcm = (pcm * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def synth_genuine(rng, samples=16000, sample_rate=16000):
    time = np.arange(samples, dtype=np.float32) / sample_rate
    fundamental = float(rng.uniform(95, 210))
    vibrato = 1.0 + float(rng.uniform(0.008, 0.02)) * np.sin(2 * np.pi * float(rng.uniform(4.0, 6.5)) * time)
    phase = 2 * np.pi * np.cumsum(fundamental * vibrato) / sample_rate
    audio = np.zeros(samples, dtype=np.float32)
    harmonic_count = int(rng.integers(6, 10))
    for harmonic in range(1, harmonic_count + 1):
        audio += (1.0 / harmonic) * np.sin(harmonic * phase + float(rng.uniform(0, 0.4)))
    syllable = np.clip(np.sin(np.pi * np.clip(time / float(rng.uniform(0.35, 0.55)), 0, 1)), 0, 1)
    tremor = 0.65 + 0.35 * np.sin(2 * np.pi * float(rng.uniform(2.5, 4.0)) * time) ** 2
    breath = rng.normal(0, 0.015, samples).astype(np.float32)
    audio = audio * syllable * tremor + breath
    peak = np.max(np.abs(audio)) + 1e-6
    return (audio / peak * 0.75).astype(np.float32)


def synth_spoof(rng, samples=16000, sample_rate=16000):
    frame = int(0.02 * sample_rate)
    fundamental = float(rng.choice([120.0, 160.0, 200.0, 240.0]))
    local = np.arange(frame, dtype=np.float32) / sample_rate
    buzz = np.sign(np.sin(2 * np.pi * fundamental * local)).astype(np.float32)
    buzz += rng.normal(0, 0.35, frame).astype(np.float32)
    audio = np.tile(buzz, int(np.ceil(samples / frame)))[:samples]
    audio = np.clip(audio * 2.5, -1, 1)
    # Insert hard discontinuities the way a bad concatenative vocoder does.
    for boundary in range(frame, samples, frame):
        audio[boundary : boundary + 8] *= -1
    peak = np.max(np.abs(audio)) + 1e-6
    return (audio / peak * 0.9).astype(np.float32)


def build_proxy_dataset(out_dir, per_class=80, samples=16000, sample_rate=16000, seed=42):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    rows = []
    for label, synthesizer in (("genuine", synth_genuine), ("synthetic", synth_spoof)):
        for index in range(per_class):
            audio = synthesizer(rng, samples=samples, sample_rate=sample_rate)
            path = out_dir / f"{label}_{index:03d}.wav"
            write_wav(path, audio, sample_rate)
            rows.append((path, label, audio))
    metadata = out_dir / "metadata.csv"
    with metadata.open("w", encoding="utf-8", newline="") as handle:
        handle.write("path,label\n")
        for path, label, _audio in rows:
            handle.write(f"{path.name},{label}\n")
    return rows, metadata
