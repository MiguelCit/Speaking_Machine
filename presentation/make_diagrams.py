"""Explanatory figures for the presentation, built from the project's own synthesizer and data.

Unlike extract_figures.py (which copies the notebook figures as they are), these figures
are new illustrations:
    source_filter.png       source x mouth filter = vowel, with the synthesizer's formant values
    coarticulation.png      formant glide between vowels, coart = 0 vs. 0.65 (rendered by coart_synth)
    extraction_example.png  one real recording (P1) with its measured per-phoneme values
    mel_vs_table.png        1 s of the same recording: mel spectrogram (Tacotron 2 target) vs. 10 x 10 table
    waveform_strip.png      decorative waveform of the synthesized test sentence

Usage (from the repository root, after extract_figures.py):
    .venv/Scripts/python.exe presentation/make_diagrams.py
"""
import json
import sys
from pathlib import Path

import librosa
import matplotlib
import numpy as np
import pandas as pd
import soundfile as sf
from scipy.signal import freqz

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "figures"
sys.path.insert(0, str(ROOT / "Agent Components"))
import coart_synth as CS  # noqa: E402

FEATURES = ROOT / "mls_spanish_features_8882" / "phoneme_features.parquet"
AUDIO_DIR = ROOT / "mls_spanish" / "train" / "audio" / "8882" / "10139"
DPI = 200

NAVY, SLATE, GRID = "#1E293B", "#64748B", "#E2E8F0"
BLUE, AMBER, GREEN, VIOLET = "#0284C7", "#D97706", "#059669", "#7C3AED"
VOWEL_A, VOWEL_I = "#EA580C", "#0891B2"
PARAM_COLS = ["dur_ms", "coart_est", "f0_mean_hz", "gain_linear",
              "f1_hz", "bw1_hz", "f2_hz", "bw2_hz", "f3_hz", "bw3_hz"]
PARAM_LABELS = ["dur", "coart", "F0", "gain", "F1", "BW1", "F2", "BW2", "F3", "BW3"]

plt.rcParams.update({
    "font.family": ["Calibri", "DejaVu Sans"],
    "font.size": 11,
    "axes.edgecolor": SLATE,
    "axes.labelcolor": NAVY,
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def save(fig, name: str, transparent: bool = False) -> None:
    fig.savefig(OUT / name, dpi=DPI, bbox_inches="tight", transparent=transparent)
    plt.close(fig)
    print(f"wrote {OUT / name}")


def load_p1():
    phrases = json.loads((OUT / "section8_phrases.json").read_text(encoding="utf-8"))
    utt = phrases[0]["utt_id"]
    df = pd.read_parquet(FEATURES)
    g = df[(df["utt_id"] == utt) & df["qc_pass"]].sort_values("token_idx").reset_index(drop=True)
    wav, sr = sf.read(AUDIO_DIR / f"{utt}.flac", dtype="float32")
    return df, g, wav, sr


# --- 1. Source x filter = vowel -------------------------------------------------------------
def resonator_response(formants, f):
    """Magnitude response of coart_synth's 3-formant cascade (unity gain at 0 Hz)."""
    h = np.ones_like(f, dtype=complex)
    for F, BW in formants:
        r = np.exp(-np.pi * BW / CS.FS)
        B, C = 2 * r * np.cos(2 * np.pi * F / CS.FS), -r * r
        _, hk = freqz([1 - B - C], [1, -B, -C], worN=f, fs=CS.FS)
        h *= hk
    return np.abs(h)


def source_filter() -> None:
    f = np.linspace(20, 4000, 1500)
    harm = np.arange(1, int(4000 / CS.F0_DEFAULT) + 1) * CS.F0_DEFAULT
    # Same glottal filters as coart_synth._glottal_continuous
    _, g1 = freqz([1.0], [1.0, -0.95], worN=harm, fs=CS.FS)
    _, g2 = freqz([1.0, -1.0], [1.0, -0.995], worN=harm, fs=CS.FS)
    src = np.abs(g1 * g2)
    db = lambda x: 20 * np.log10(x / x.max() + 1e-9)  # noqa: E731

    fig = plt.figure(figsize=(7.4, 3.0))
    gs = fig.add_gridspec(2, 3, wspace=0.42, hspace=0.75)
    ax_s, ax_f = fig.add_subplot(gs[:, 0]), fig.add_subplot(gs[:, 1])
    ax_a, ax_i = fig.add_subplot(gs[0, 2]), fig.add_subplot(gs[1, 2])

    ax_s.vlines(harm, -45, db(src), color=NAVY, lw=1.2)
    ax_s.set(title="Fuente: pulsos a 115 Hz", ylim=(-45, 3), xlim=(0, 4000))
    ax_s.set_xlabel("Frecuencia (Hz)")
    ax_s.set_ylabel("Intensidad (dB)")

    for v, col, name in [("a", VOWEL_A, "/a/"), ("i", VOWEL_I, "/i/")]:
        ax_f.plot(f, db(resonator_response(CS.BASE_FORMANTS[v], f)), color=col, lw=2, label=name)
    ax_f.set(title="Filtro: forma de la boca", ylim=(-45, 3), xlim=(0, 4000))
    ax_f.set_xlabel("Frecuencia (Hz)")
    ax_f.legend(frameon=False, loc="upper right")

    for ax, v, col in [(ax_a, "a", VOWEL_A), (ax_i, "i", VOWEL_I)]:
        out = src * resonator_response(CS.BASE_FORMANTS[v], harm)
        ax.vlines(harm, -45, db(out), color=col, lw=1.2)
        for k, (F, _) in enumerate(CS.BASE_FORMANTS[v][:2], 1):
            ax.text(F, 2, f"F{k}", ha="center", va="bottom", fontsize=9, color=col, fontweight="bold")
        ax.set(ylim=(-45, 12), xlim=(0, 4000), yticks=[])
        ax.set_title(f"= vocal /{v}/", color=col, fontweight="bold", pad=4)
    ax_i.set_xlabel("Frecuencia (Hz)")

    for x, sym in [(0.355, "×"), (0.645, "=")]:
        fig.text(x, 0.5, sym, fontsize=22, color=SLATE, ha="center", va="center")
    save(fig, "source_filter.png")


# --- 2. Coarticulation ----------------------------------------------------------------------
def coarticulation() -> None:
    seq, dur = "aio", 160.0
    fig, ax = plt.subplots(figsize=(4.2, 2.3))
    for coart, style, col, lab in [(0.0, "--", SLATE, "coart = 0: salta (entrecortado)"),
                                   (0.65, "-", AMBER, "coart = 0.65: se desliza")]:
        specs = [CS.PhonemeSpec(graph=v, ph=v, duration_ms=dur, coart=coart,
                                formants=tuple((float(F), float(B)) for F, B in CS.BASE_FORMANTS[v]))
                 for v in seq]
        _, _, traj = CS.render_specs(specs)
        t = np.arange(len(traj["F"])) / CS.FS * 1000
        ax.plot(t, traj["F"][:, 1], style, color=col, lw=2.2, label=lab)
        ax.plot(t, traj["F"][:, 0], style, color=col, lw=2.2)
    for k, v in enumerate(seq):
        ax.axvline(k * dur, color=GRID, lw=1, zorder=0)
        ax.text((k + 0.5) * dur, 2450, f"/{v}/", ha="center", fontsize=13, color=NAVY, fontweight="bold")
    ax.text(len(seq) * dur + 6, 1000, "F2", va="center", color=NAVY, fontsize=11)
    ax.text(len(seq) * dur + 6, 520, "F1", va="center", color=NAVY, fontsize=11)
    ax.set(xlim=(0, len(seq) * dur), ylim=(150, 2650), xlabel="Tiempo (ms)", ylabel="Formantes (Hz)")
    # Legend is drawn on the slide (build_presentation.py) so the plot can use the full height
    save(fig, "coarticulation.png")


# --- 3. Feature extraction on a real recording ----------------------------------------------
def extraction_example(g: pd.DataFrame, wav: np.ndarray, sr: int) -> None:
    words = g[g["word"] != "#"].groupby("word_idx")["word"].first()
    target = ["en", "dirección", "de", "su", "galera"]  # last words of P1, all vowels with F0
    w_idx = next(i for i in words.index if list(words.loc[i:].iloc[:len(target)]) == target)
    seg = g[(g["word_idx"] >= w_idx) & (g["word_idx"] < w_idx + len(target))]
    t0, t1 = seg["start_s"].min() - 0.03, seg["end_s"].max() + 0.03
    y = wav[int(t0 * sr):int(t1 * sr)]
    rel = lambda t: t - t0  # noqa: E731

    fig, axes = plt.subplots(3, 1, figsize=(7.6, 4.6), sharex=True,
                             gridspec_kw={"height_ratios": [2.3, 1.1, 0.8], "hspace": 0.12})
    ax_sp, ax_f0, ax_g = axes
    with np.errstate(divide="ignore"):
        ax_sp.specgram(y, NFFT=512, Fs=sr, noverlap=384, cmap="magma")
    ax_sp.set(ylim=(0, 5000), ylabel="Frecuencia (Hz)")
    for r in seg.itertuples():
        a, b = rel(r.start_s), rel(r.end_s)
        for ax in axes:
            ax.axvline(a, color="white" if ax is ax_sp else GRID, lw=0.8, alpha=0.8, zorder=1)
        ax_sp.text(0.5 * (a + b), 5150, r.ph, ha="center", va="bottom", fontsize=11, color=NAVY)
        if not np.isnan(r.f1_hz):
            m0, m1 = a + (b - a) / 3, a + 2 * (b - a) / 3
            for F in (r.f1_hz, r.f2_hz):
                ax_sp.plot([m0, m1], [F, F], color="#22D3EE", lw=3, solid_capstyle="butt")
        if not np.isnan(r.f0_mean_hz):
            ax_f0.plot([a, b], [r.f0_mean_hz] * 2, color=NAVY, lw=2.5, solid_capstyle="butt")
        if r.ph != "#":
            ax_g.bar(a, r.gain_linear, width=b - a, align="edge", color=GREEN, alpha=0.85,
                     edgecolor="white", lw=0.5)
    ax_sp.plot([], [], color="#22D3EE", lw=3, label="F1, F2 medidos (tercio central)")
    ax_sp.legend(loc="upper right", fontsize=9, framealpha=0.85)

    f0, _, _ = librosa.pyin(y, fmin=65, fmax=260, sr=sr, frame_length=512, hop_length=160, center=True)
    tf = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=160)
    ax_f0.plot(tf, f0, ".", color="#94A3B8", ms=3, label="pYIN cada 10 ms")
    ax_f0.plot([], [], color=NAVY, lw=2.5, label="mediana por fonema")
    ax_f0.set(ylim=(70, 175), ylabel="Tono (Hz)")
    ax_f0.legend(loc="upper right", fontsize=9, ncol=2, frameon=False)
    ax_g.set(ylim=(0, 1.35), ylabel="gain", xlim=(0, t1 - t0))
    ax_g.set_xlabel("Tiempo (s)")
    save(fig, "extraction_example.png")


# --- 4. One second of speech: mel spectrogram vs. control table ---------------------------
def mel_vs_table(df: pd.DataFrame, g: pd.DataFrame, wav: np.ndarray, sr: int) -> None:
    best = None
    for i in range(len(g) - 9):
        win = g.iloc[i:i + 10]
        if (win["ph"] == "#").any():
            continue
        span = win["end_s"].max() - win["start_s"].min()
        if best is None or abs(span - 1.0) < abs(best[1] - 1.0):
            best = (i, span)
    win = g.iloc[best[0]:best[0] + 10]
    a, b = win["start_s"].min(), win["end_s"].max()
    y = wav[int(a * sr):int(b * sr)]
    # Tacotron 2 target: 80 mel bands, 50 ms window, 12.5 ms hop, 125-7600 Hz, log compression
    mel = librosa.feature.melspectrogram(y=y, sr=sr, n_fft=800, hop_length=200, win_length=800,
                                         window="hann", n_mels=80, fmin=125, fmax=7600, center=False)
    mel = librosa.power_to_db(mel, ref=np.max, top_db=70)  # log scale; display range only

    q = df[df["qc_pass"]]
    z = (win[PARAM_COLS] - q[PARAM_COLS].mean()) / q[PARAM_COLS].std()
    z = np.clip(z.to_numpy(dtype=float), -2.5, 2.5)

    fig, (ax_m, ax_t) = plt.subplots(1, 2, figsize=(7.2, 3.1), gridspec_kw={"wspace": 0.35})
    ax_m.imshow(mel, origin="lower", aspect="auto", cmap="magma", interpolation="nearest")
    ax_m.set(xticks=[], yticks=[], xlabel=f"{mel.shape[1]} tramas (cada 12.5 ms)", ylabel="80 bandas mel")
    ax_m.set_title(f"Tacotron 2: {mel.shape[0]} × {mel.shape[1]} = {mel.size:,} números",
                   fontsize=12, color=NAVY, fontweight="bold")

    cmap = plt.get_cmap("Purples").copy()
    cmap.set_bad("#F1F5F9")
    ax_t.imshow(np.ma.masked_invalid(z), aspect="auto", cmap=cmap,
                vmin=-2.5, vmax=2.5, interpolation="nearest")
    for r, c in zip(*np.where(np.isnan(z))):
        ax_t.text(c, r, "–", ha="center", va="center", color=SLATE, fontsize=9)
    ax_t.set_xticks(range(10), PARAM_LABELS, rotation=90, fontsize=9)
    ax_t.set_yticks(range(len(win)), list(win["ph"]), fontsize=10)
    ax_t.set_xticks(np.arange(-0.5, 10), minor=True)
    ax_t.set_yticks(np.arange(-0.5, len(win)), minor=True)
    ax_t.grid(which="minor", color="white", lw=1.5)
    ax_t.tick_params(which="minor", length=0)
    ax_t.set_ylabel("10 fonemas")
    ax_t.set_title(f"Este proyecto: {len(win)} × 10 = {z.size} números", fontsize=12, color=VIOLET,
                   fontweight="bold")
    for s in ax_t.spines.values():
        s.set_visible(False)
    fig.suptitle(f"El mismo segundo de voz ({b - a:.2f} s del lector real)", fontsize=11, color=SLATE, y=1.04)
    save(fig, "mel_vs_table.png")
    print(f"   mel_vs_table: {mel.shape} mel cells vs {z.size} table cells, span {b - a:.3f} s")


# --- 5. Decorative waveform -----------------------------------------------------------------
def waveform_strip() -> None:
    y, sr = sf.read(ROOT / "images" / "synthesis_test.wav", dtype="float32")
    fig, ax = plt.subplots(figsize=(12, 1.3))
    ax.plot(np.arange(len(y)) / sr, y, color="#7DD3FC", lw=0.5)
    ax.set_axis_off()
    ax.set_xlim(0, len(y) / sr)
    save(fig, "waveform_strip.png", transparent=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    df, g, wav, sr = load_p1()
    source_filter()
    coarticulation()
    extraction_example(g, wav, sr)
    mel_vs_table(df, g, wav, sr)
    waveform_strip()


if __name__ == "__main__":
    main()
