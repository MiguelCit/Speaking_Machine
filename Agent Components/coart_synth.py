"""Iteration 1: Coarticulated source-filter synthesizer (Spanish).

Extends the Problem-1 letter-sound baseline (`letter_synth.py`) with:
  1. Cross-word coarticulation (`word_pause_ms` configurable, default 0.0 ms).
  2. Place-of-articulation formant loci for obstruents (with velar fronting/backing).
  3. Per-phoneme `PhonemeSpec` control (`coart` in [0, 1] or explicit `transition_ms`)
     plus `(T, 10)` feature-matrix serialization for a future phoneme/word DNN.
  4. Continuous phase-preserving glottal source + 1 ms time-varying 3-formant
     cascade resonator with exact Direct-Form-I state continuity.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
import numpy as np
from scipy.signal import lfilter, lfiltic, butter, sosfilt

import letter_synth as LS

FS = LS.FS
F0_DEFAULT = float(LS.F0)

VOWELS = set("aeiou")
SONORANTS = set("lɾrmnɲʝ")
VOICED_STOPS = set("bdg")
VOICELESS_STOPS = set("ptk")
FRICATIVES = set("sθfx")
AFFRICATES = {"tʃ"}
OBSTRUENTS = VOICED_STOPS | VOICELESS_STOPS | FRICATIVES | AFFRICATES

# Vowels & sonorants match v0 exactly; obstruents receive place-of-articulation loci (Hz, BW)
BASE_FORMANTS: Dict[str, List[Tuple[float, float]]] = {
    **LS.FORMANTS,
    # Bilabial: low F1, low F2 (~750 Hz), lowered F3
    "p": [(220, 80), (750, 140), (2150, 200)],
    "b": [(220, 80), (750, 140), (2150, 200)],
    # Labiodental: low-mid F2
    "f": [(280, 90), (950, 150), (2250, 200)],
    # Alveolar / Dental: ~1700-1750 Hz F2 locus
    "t": [(220, 80), (1750, 140), (2650, 200)],
    "d": [(220, 80), (1750, 140), (2650, 200)],
    "s": [(280, 90), (1700, 150), (2650, 200)],
    "θ": [(280, 90), (1600, 150), (2550, 200)],
    # Postalveolar / Palatal
    "tʃ": [(250, 80), (2150, 150), (2800, 200)],
    # Velar (neutral /a/ context; dynamically fronted/backed by adjacent vowels)
    "k": [(240, 80), (1450, 140), (2200, 200)],
    "g": [(240, 80), (1450, 140), (2200, 200)],
    "x": [(280, 90), (1450, 150), (2250, 200)],
}

VELAR_FRONT = [(240, 80), (2150, 140), (2700, 200)]   # /i, e/ context
VELAR_BACK  = [(240, 80), (1050, 140), (2200, 200)]   # /o, u/ context

BASE_DUR_MS = {
    "a": 120, "e": 120, "i": 120, "o": 120, "u": 120,
    "m": 80, "n": 80, "ɲ": 80, "l": 80, "ʝ": 80,
    "ɾ": 40, "r": 110,
    "s": 110, "θ": 110, "f": 100, "x": 110,
    "p": 78, "t": 78, "k": 85,
    "b": 62, "d": 62, "g": 65,
    "tʃ": 140,
}

BASE_GAIN = {
    "a": 0.85, "e": 0.85, "i": 0.85, "o": 0.85, "u": 0.85,
    "m": 0.45, "n": 0.45, "ɲ": 0.45, "l": 0.55, "ʝ": 0.50,
    "ɾ": 0.50, "r": 0.50,
    "s": 0.55, "θ": 0.18, "f": 0.18, "x": 0.45,
    "p": 0.45, "t": 0.45, "k": 0.50,
    "b": 0.30, "d": 0.30, "g": 0.32,
    "tʃ": 0.50,
}

STOP_PARAMS = {
    # ph: (closure_ms, burst_ms, lo_hz, hi_hz, is_voiced)
    "p": (60, 18, 400, 1500, False),
    "t": (60, 18, 3000, 6500, False),
    "k": (60, 25, 1400, 2800, False),
    "b": (50, 12, 400, 1500, True),
    "d": (50, 12, 3000, 6500, True),
    "g": (50, 15, 1400, 2800, True),
}

FRIC_BANDS = {
    "s": (4000, 7800),
    "θ": (1500, 7500),
    "f": (1500, 7500),
    "x": (1200, 3800),
}

MATRIX_COLUMNS = [
    "duration_ms", "coart", "f0_hz", "gain",
    "F1_hz", "BW1_hz", "F2_hz", "BW2_hz", "F3_hz", "BW3_hz",
]


@dataclass
class PhonemeSpec:
    """Per-phoneme synthesis control record (target interface for DNN)."""
    graph: str
    ph: str
    stressed: bool = False
    word_idx: int = 0
    duration_ms: float = 100.0
    coart: float = 0.65
    transition_ms: Optional[float] = None
    formants: Tuple[Tuple[float, float], ...] = (
        (500.0, 80.0), (1500.0, 120.0), (2500.0, 180.0)
    )
    f0_hz: float = F0_DEFAULT
    gain: float = 0.85


def text_to_specs(
    text: str,
    seseo: bool = LS.SESEO,
    word_pause_ms: float = 0.0,
    default_coart: float = 0.65,
    transition_ms: Optional[float] = None,
    velar_context: bool = True,
) -> List[PhonemeSpec]:
    """Convert raw Spanish text into a sequence of per-phoneme `PhonemeSpec` objects."""
    raw = LS.g2p(text, seseo=seseo)
    specs: List[PhonemeSpec] = []
    word_idx = 0
    for graph, ph, stressed in raw:
        if ph == "#":
            specs.append(PhonemeSpec(
                graph=graph, ph="#", stressed=False, word_idx=word_idx,
                duration_ms=float(word_pause_ms), coart=0.0, transition_ms=None,
                formants=((500.0, 80.0), (1500.0, 120.0), (2500.0, 180.0)),
                f0_hz=F0_DEFAULT, gain=0.0,
            ))
            word_idx += 1
        else:
            dur = 170.0 if (ph in VOWELS and stressed) else float(BASE_DUR_MS[ph])
            gain = 1.0 if (ph in VOWELS and stressed) else float(BASE_GAIN[ph])
            fmts = tuple((float(f), float(bw)) for f, bw in BASE_FORMANTS[ph])
            specs.append(PhonemeSpec(
                graph=graph, ph=ph, stressed=stressed, word_idx=word_idx,
                duration_ms=dur, coart=float(default_coart),
                transition_ms=transition_ms, formants=fmts,
                f0_hz=F0_DEFAULT, gain=gain,
            ))

    if velar_context:
        non_zero = [i for i, s in enumerate(specs) if not (s.ph == "#" and s.duration_ms <= 0)]
        for pos, idx in enumerate(non_zero):
            s = specs[idx]
            if s.ph in ("k", "g", "x"):
                nxt_ph = specs[non_zero[pos + 1]].ph if pos + 1 < len(non_zero) else None
                prv_ph = specs[non_zero[pos - 1]].ph if pos - 1 >= 0 else None
                ref_v = nxt_ph if nxt_ph in VOWELS else (prv_ph if prv_ph in VOWELS else None)
                if ref_v in ("i", "e"):
                    s.formants = tuple((float(f), float(bw)) for f, bw in VELAR_FRONT)
                elif ref_v in ("o", "u"):
                    s.formants = tuple((float(f), float(bw)) for f, bw in VELAR_BACK)
    return specs


def specs_to_matrix(specs: List[PhonemeSpec]) -> np.ndarray:
    """Serialize `specs` to a `(T_phonemes, 10)` float32 matrix for ML/DNN pipelines."""
    rows = []
    for s in specs:
        (f1, b1), (f2, b2), (f3, b3) = s.formants
        rows.append([s.duration_ms, s.coart, s.f0_hz, s.gain, f1, b1, f2, b2, f3, b3])
    return np.asarray(rows, dtype=np.float32)


def apply_matrix_to_specs(specs: List[PhonemeSpec], mat: np.ndarray) -> List[PhonemeSpec]:
    """Return a new list of `PhonemeSpec` objects updated from a `(T_phonemes, 10)` matrix."""
    mat = np.asarray(mat, dtype=np.float64)
    assert mat.shape == (len(specs), len(MATRIX_COLUMNS)), (
        f"Expected shape {(len(specs), len(MATRIX_COLUMNS))}, got {mat.shape}"
    )
    out: List[PhonemeSpec] = []
    for s, row in zip(specs, mat):
        dur, coart, f0, gain, f1, b1, f2, b2, f3, b3 = row
        out.append(PhonemeSpec(
            graph=s.graph, ph=s.ph, stressed=s.stressed, word_idx=s.word_idx,
            duration_ms=float(max(0.0, dur)),
            coart=float(np.clip(coart, 0.0, 1.0)),
            transition_ms=s.transition_ms,
            formants=(
                (float(np.clip(f1, 120.0, 1200.0)), float(np.clip(b1, 30.0, 400.0))),
                (float(np.clip(f2, 500.0, 3200.0)), float(np.clip(b2, 40.0, 500.0))),
                (float(np.clip(f3, 1500.0, 4500.0)), float(np.clip(b3, 60.0, 600.0))),
            ),
            f0_hz=float(np.clip(f0, 50.0, 500.0)),
            gain=float(max(0.0, gain)),
        ))
    return out


def _cosine_ramp(n: int) -> np.ndarray:
    if n <= 0:
        return np.empty(0, dtype=np.float64)
    return 0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, n, endpoint=False)))

def _glottal_continuous(f0_traj: np.ndarray, fs: int = FS) -> np.ndarray:
    """Phase-continuous glottal pulse train with -6 dB/oct spectral tilt."""
    phase = np.cumsum(f0_traj / fs)
    pulses = np.zeros(len(f0_traj), dtype=np.float64)
    crossings = np.where(np.floor(phase[1:]) > np.floor(phase[:-1]))[0] + 1
    pulses[0] = 1.0
    pulses[crossings] = 1.0
    g = lfilter([1.0], [1.0, -0.95], pulses)
    return lfilter([1.0, -1.0], [1.0, -0.995], g)


def _tv_cascade_resonators(
    x: np.ndarray, F: np.ndarray, BW: np.ndarray, fs: int = FS, block: int = 16
) -> np.ndarray:
    """Time-varying 3-formant cascade resonator with 1 ms updates and exact DF-I state continuity."""
    y = x.astype(np.float64, copy=True)
    N = len(y)
    for k in range(F.shape[1]):
        out = np.empty(N, dtype=np.float64)
        y1, y2 = 0.0, 0.0
        for s in range(0, N, block):
            e = min(s + block, N)
            mid = (s + e) // 2
            f = F[mid, k]
            bw = BW[mid, k]
            r = np.exp(-np.pi * bw / fs)
            B = 2.0 * r * np.cos(2.0 * np.pi * f / fs)
            C = -r * r
            A = 1.0 - B - C
            b_coef = np.array([A], dtype=np.float64)
            a_coef = np.array([1.0, -B, -C], dtype=np.float64)
            zi = lfiltic(b_coef, a_coef, y=np.array([y1, y2]), x=np.array([0.0]))
            blk_out, _ = lfilter(b_coef, a_coef, y[s:e], zi=zi)
            out[s:e] = blk_out
            if e - s >= 2:
                y1, y2 = blk_out[-1], blk_out[-2]
            else:
                y2, y1 = y1, blk_out[-1]
        y = out
    return y


def _noise_band(n: int, lo: float, hi: float, rng, fs: int = FS) -> np.ndarray:
    if n <= 0:
        return np.empty(0, dtype=np.float64)
    sos = butter(4, [lo, min(hi, fs / 2 - 100)], btype="band", fs=fs, output="sos")
    y = sosfilt(sos, rng.standard_normal(n))
    return y / (np.max(np.abs(y)) + 1e-9)


def _envelope_smooth(env: np.ndarray, win_ms: float = 10.0, fs: int = FS) -> np.ndarray:
    k = max(1, int(round(fs * win_ms / 1000.0)))
    if k <= 1:
        return env
    w = np.hanning(k + 2)[1:-1]
    w /= w.sum()
    pad_l = len(w) // 2
    pad_r = len(w) - 1 - pad_l
    padded = np.pad(env, (pad_l, pad_r), mode="edge")
    return np.convolve(padded, w, mode="valid")


def render_specs(
    specs: List[PhonemeSpec],
    fs: int = FS,
    seed: int = 0,
    use_obstruent_loci: bool = True,
    smooth_env_ms: float = 10.0,
):
    """Render a list of `PhonemeSpec` objects into `(wav, segs, traj)`."""
    rng = np.random.default_rng(seed)

    # Zero-duration '#' markers are preserved in `segs` for plotting but omitted from audio timeline
    active_items = []
    segs = []
    t_samples = 0
    for sp in specs:
        n = int(round(fs * sp.duration_ms / 1000.0))
        segs.append(dict(
            graph=sp.graph, ph=sp.ph, stressed=sp.stressed, word_idx=sp.word_idx,
            t0=t_samples / fs, t1=(t_samples + n) / fs,
            coart=sp.coart, duration_ms=sp.duration_ms,
        ))
        if n > 0:
            active_items.append((sp, t_samples, t_samples + n))
            t_samples += n

    N = t_samples
    if N == 0:
        return np.zeros(1, dtype=np.float64), segs, {}

    F = np.zeros((N, 3), dtype=np.float64)
    BW = np.zeros((N, 3), dtype=np.float64)
    f0_traj = np.full(N, F0_DEFAULT, dtype=np.float64)
    v_env = np.zeros(N, dtype=np.float64)
    vb_env = np.zeros(N, dtype=np.float64)
    noise_wav = np.zeros(N, dtype=np.float64)

    def _half_win(sp: PhonemeSpec, length: int) -> int:
        if sp.transition_ms is not None:
            return int(min(round(fs * sp.transition_ms / 1000.0), length // 2))
        c = float(np.clip(sp.coart, 0.0, 1.0))
        return int(round(0.5 * c * length))

    def _is_pause(sp: PhonemeSpec) -> bool:
        return sp.ph == "#"

    def _is_sonorant_or_vowel(sp: PhonemeSpec) -> bool:
        return (sp.ph in VOWELS) or (sp.ph in SONORANTS)

    M = len(active_items)
    # 1. Formant & F0 trajectories
    for i, (sp, s, e) in enumerate(active_items):
        L = e - s
        tgt_F = np.array([f for f, _ in sp.formants], dtype=np.float64)
        tgt_BW = np.array([bw for _, bw in sp.formants], dtype=np.float64)
        F[s:e] = tgt_F
        BW[s:e] = tgt_BW
        f0_traj[s:e] = sp.f0_hz

        if _is_pause(sp) or not _is_sonorant_or_vowel(sp):
            continue

        left_F, left_BW = tgt_F, tgt_BW
        if i > 0:
            prev_sp = active_items[i - 1][0]
            if not _is_pause(prev_sp):
                prev_F = np.array([f for f, _ in prev_sp.formants], dtype=np.float64)
                prev_BW = np.array([bw for _, bw in prev_sp.formants], dtype=np.float64)
                if prev_sp.ph in OBSTRUENTS:
                    if use_obstruent_loci:
                        left_F, left_BW = prev_F, prev_BW
                else:
                    left_F = 0.5 * (prev_F + tgt_F)
                    left_BW = 0.5 * (prev_BW + tgt_BW)

        right_F, right_BW = tgt_F, tgt_BW
        if i + 1 < M:
            next_sp = active_items[i + 1][0]
            if not _is_pause(next_sp):
                next_F = np.array([f for f, _ in next_sp.formants], dtype=np.float64)
                next_BW = np.array([bw for _, bw in next_sp.formants], dtype=np.float64)
                if next_sp.ph in OBSTRUENTS:
                    if use_obstruent_loci:
                        right_F, right_BW = next_F, next_BW
                else:
                    right_F = 0.5 * (tgt_F + next_F)
                    right_BW = 0.5 * (tgt_BW + next_BW)

        w = _half_win(sp, L)
        if w > 0:
            ramp = _cosine_ramp(w)[:, None]
            F[s:s + w] = left_F + ramp * (tgt_F - left_F)
            BW[s:s + w] = left_BW + ramp * (tgt_BW - left_BW)
            F[e - w:e] = tgt_F + ramp * (right_F - tgt_F)
            BW[e - w:e] = tgt_BW + ramp * (right_BW - tgt_BW)

    # Hold neighbor formants across pauses so resonator state remains smooth
    for i, (sp, s, e) in enumerate(active_items):
        if _is_pause(sp):
            if i + 1 < M and not _is_pause(active_items[i + 1][0]):
                F[s:e] = F[e]; BW[s:e] = BW[e]
            elif i > 0:
                F[s:e] = F[s - 1]; BW[s:e] = BW[s - 1]

    # 2. Voicing envelope and obstruent noise tracks
    for i, (sp, s, e) in enumerate(active_items):
        L = e - s
        ph = sp.ph
        if ph == "#":
            continue
        elif ph in VOWELS:
            v_env[s:e] = sp.gain
        elif ph in ("m", "n", "ɲ", "l", "ʝ"):
            v_env[s:e] = sp.gain
            if ph == "ʝ":
                n_sig = _noise_band(L, 2000, 6000, rng, fs) * 0.15
                k = min(int(fs * 0.008), L // 2)
                if k > 0:
                    w = np.ones(L); w[:k] = _cosine_ramp(k); w[-k:] = 1.0 - _cosine_ramp(k)
                    n_sig *= w
                noise_wav[s:e] += n_sig
        elif ph == "ɾ":
            env_loc = np.full(L, sp.gain, dtype=np.float64)
            d14, d26 = min(int(fs * 0.014), L), min(int(fs * 0.026), L)
            env_loc[d14:d26] *= 0.12
            v_env[s:e] = env_loc
        elif ph == "r":
            t_loc = np.arange(L) / fs
            mod = 0.55 + 0.45 * np.sin(2 * np.pi * 25 * t_loc)
            v_env[s:e] = sp.gain * mod
        elif ph in FRIC_BANDS:
            lo, hi = FRIC_BANDS[ph]
            n_sig = _noise_band(L, lo, hi, rng, fs) * sp.gain
            k = min(int(fs * 0.012), L // 2)
            if k > 0:
                w = np.ones(L); w[:k] = _cosine_ramp(k); w[-k:] = 1.0 - _cosine_ramp(k)
                n_sig *= w
            noise_wav[s:e] += n_sig
        elif ph in STOP_PARAMS:
            clos_ms, burst_ms, lo, hi, is_voiced = STOP_PARAMS[ph]
            total_base = clos_ms + burst_ms
            nc = int(round(L * clos_ms / total_base))
            nb = max(1, L - nc)
            if is_voiced:
                vb_env[s:s + nc] = 0.25
            b_sig = _noise_band(nb, lo, hi, rng, fs) * sp.gain * np.linspace(1.0, 0.1, nb)
            noise_wav[s + nc:s + nc + nb] += b_sig
        elif ph == "tʃ":
            nc = int(round(L * 50.0 / 140.0))
            nf = max(1, L - nc)
            n_sig = _noise_band(nf, 2500, 7000, rng, fs) * sp.gain
            k = min(int(fs * 0.006), nf // 2)
            if k > 0:
                w = np.ones(nf); w[:k] = _cosine_ramp(k); w[-k:] = 1.0 - _cosine_ramp(k)
                n_sig *= w
            noise_wav[s + nc:s + nc + nf] += n_sig

    v_env_s = _envelope_smooth(v_env, win_ms=smooth_env_ms, fs=fs)
    vb_env_s = _envelope_smooth(vb_env, win_ms=6.0, fs=fs)

    # 3. Continuous glottal source + time-varying cascade resonators
    g_src = _glottal_continuous(f0_traj, fs=fs)
    y_voiced_raw = _tv_cascade_resonators(g_src, F, BW, fs=fs, block=16)

    # 25 ms moving-RMS cascade leveling so formant proximity shifts do not cause gain jumps
    win_rms = max(1, int(round(fs * 0.025)))
    sq = y_voiced_raw ** 2
    kernel = np.ones(win_rms) / win_rms
    pad_l = win_rms // 2
    pad_r = win_rms - 1 - pad_l
    local_rms = np.sqrt(np.convolve(np.pad(sq, (pad_l, pad_r), mode="edge"), kernel, mode="valid") + 1e-8)
    y_voiced = (y_voiced_raw / local_rms) * 0.32 * v_env_s

    if np.any(vb_env_s > 1e-6):
        vb_raw = LS.resonator(g_src, 200.0, 80.0, fs=fs)
        vb_raw = vb_raw / (np.max(np.abs(vb_raw)) + 1e-9)
        y_voiced = y_voiced + vb_raw * vb_env_s

    wav = y_voiced + noise_wav
    k_edge = min(int(fs * 0.005), N // 2)
    if k_edge > 0:
        wav[:k_edge] *= _cosine_ramp(k_edge)
        wav[-k_edge:] *= (1.0 - _cosine_ramp(k_edge))

    wav = 0.9 * wav / (np.max(np.abs(wav)) + 1e-9)
    traj = dict(F=F, BW=BW, f0=f0_traj, v_env=v_env_s, noise=noise_wav)
    return wav, segs, traj


def read_coarticulated(
    text: str,
    seseo: bool = LS.SESEO,
    word_pause_ms: float = 0.0,
    default_coart: float = 0.65,
    transition_ms: Optional[float] = None,
    velar_context: bool = True,
    use_obstruent_loci: bool = True,
    seed: int = 0,
):
    """Convenience wrapper: text -> PhonemeSpecs -> (wav, segs, traj)."""
    specs = text_to_specs(
        text, seseo=seseo, word_pause_ms=word_pause_ms,
        default_coart=default_coart, transition_ms=transition_ms,
        velar_context=velar_context,
    )
    return render_specs(specs, seed=seed, use_obstruent_loci=use_obstruent_loci)