"""Rule-based letter-to-sound synthesizer (Problem 1). Source-filter, no learning."""
import numpy as np
from scipy.signal import lfilter, butter, sosfilt

FS = 16000
F0 = 115
rng = np.random.default_rng(0)

SESEO = True   # Latin American Spanish: c(e,i), z -> /s/ ph

VOWELS = set("aeiou")
ACCENT = {"á":"a","é":"e","í":"i","ó":"o","ú":"u","ü":"u"}

def g2p(text, seseo=SESEO):
    """Return a list of (grapheme_chunk, phoneme, stressed) tuples. Phoneme '#' = word boundary."""
    text = text.lower().strip()
    out, i, n = [], 0, len(text)
    s_ = "s" if seseo else "θ"

    def prev_char():
        return text[i-1] if i > 0 else " "
    def nxt(k=1):
        return text[i+k] if i+k < n else " "

    while i < n:
        c = text[i]
        stressed = c in "áéíóú"
        base = ACCENT.get(c, c)

        if c == " ":
            out.append((" ", "#", False)); i += 1
        elif base in VOWELS:
            out.append((c, base, stressed)); i += 1
        elif c == "c" and nxt() == "h":
            out.append(("ch", "tʃ", False)); i += 2
        elif c == "c":
            out.append(("c", s_ if nxt() in "eiéí" else "k", False)); i += 1
        elif c == "l" and nxt() == "l":
            out.append(("ll", "ʝ", False)); i += 2
        elif c == "r" and nxt() == "r":
            out.append(("rr", "r", False)); i += 2
        elif c == "r":
            trill = prev_char() in " nls" or i == 0
            out.append(("r", "r" if trill else "ɾ", False)); i += 1
        elif c == "q":
            if nxt() == "u": out.append(("qu", "k", False)); i += 2
            else:            out.append(("q", "k", False)); i += 1
        elif c == "g":
            if nxt() in "eiéí":
                out.append(("g", "x", False)); i += 1
            elif nxt() == "u" and nxt(2) in "eiéí":
                out.append(("gu", "g", False)); i += 2
            else:
                out.append(("g", "g", False)); i += 1
        elif c == "j": out.append(("j", "x", False)); i += 1
        elif c == "h": out.append(("h", "∅", False)); i += 1       # silent
        elif c == "z": out.append(("z", s_, False)); i += 1
        elif c in "vb": out.append((c, "b", False)); i += 1
        elif c == "w": out.append(("w", "u", False)); i += 1
        elif c == "x":
            if prev_char() == " " or i == 0:            # word-initial x -> /s/ (xilófono)
                out.append(("x", "s", False))
            else:                                       # otherwise /ks/ (examen, taxi)
                out.append(("x", "k", False)); out.append(("", "s", False))
            i += 1
        elif c == "y":
            vowel = (nxt() == " " or i == n-1)
            out.append(("y", "i" if vowel else "ʝ", False)); i += 1
        elif c == "ñ": out.append(("ñ", "ɲ", False)); i += 1
        elif c in "pt dfklmnsk":
            out.append((c, c, False)); i += 1
        else:
            i += 1   # punctuation etc.
    return [t for t in out if t[1] != "∅"]


# --- Formant data (Hz): approximate averages for Spanish vowels / sonorants -------------
FORMANTS = {
    "a": [(700, 90), (1220, 110), (2600, 160)],
    "e": [(450, 80), (1900, 110), (2550, 160)],
    "i": [(280, 60), (2250, 110), (2900, 160)],
    "o": [(500, 80), (900, 100),  (2500, 160)],
    "u": [(320, 60), (800, 100),  (2400, 160)],
    "l": [(350, 80), (1250, 120), (2500, 180)],
    "ɾ": [(450, 90), (1400, 120), (2400, 180)],
    "r": [(420, 90), (1400, 120), (2400, 180)],
    "m": [(250, 60), (1100, 200), (2300, 250)],
    "n": [(250, 60), (1500, 200), (2400, 250)],
    "ɲ": [(260, 60), (2100, 200), (2800, 250)],
    "ʝ": [(280, 70), (2200, 120), (2900, 160)],
}

def resonator(x, f, bw, fs=FS):
    r = np.exp(-np.pi * bw / fs)
    B = 2 * r * np.cos(2 * np.pi * f / fs)
    C = -r * r
    A = 1 - B - C
    return lfilter([A], [1, -B, -C], x)

def glottal(n, f0=F0, fs=FS):
    x = np.zeros(n)
    x[::int(fs / f0)] = 1.0
    return lfilter([1], [1, -0.95], x)           # ~ -6 dB/oct tilt of the glottal source

def voiced(n, formants):
    y = glottal(n)
    for f, bw in formants:
        y = resonator(y, f, bw)
    return y / (np.max(np.abs(y)) + 1e-9)

def noise_band(n, lo, hi, fs=FS):
    sos = butter(4, [lo, min(hi, fs/2 - 100)], btype="band", fs=fs, output="sos")
    y = sosfilt(sos, rng.standard_normal(n))
    return y / (np.max(np.abs(y)) + 1e-9)

def fade(y, ms=6):
    k = int(FS * ms / 1000); k = min(k, len(y)//2)
    w = np.ones(len(y)); w[:k] = np.linspace(0, 1, k); w[-k:] = np.linspace(1, 0, k)
    return y * w

def burst_stop(closure_ms, burst_ms, lo, hi, voiced_stop, gain):
    nc, nb = int(FS*closure_ms/1000), int(FS*burst_ms/1000)
    clos = np.zeros(nc)
    if voiced_stop:                                # low-frequency 'voice bar' during closure
        v = voiced(nc, [(200, 80)]) * 0.25
        clos = v
    b = noise_band(nb, lo, hi) * gain * np.linspace(1, 0.1, nb)
    return np.concatenate([clos, b])

def synth(phon, stressed=False):
    d = lambda ms: int(FS * ms / 1000)
    if phon == "#":                                   # word boundary = fixed pause
        return np.zeros(d(140))
    if phon in "aeiou":
        n = d(170 if stressed else 120)
        y = voiced(n, FORMANTS[phon]) * (1.0 if stressed else 0.85)
        return fade(y, 10)
    if phon in ("m", "n", "ɲ", "l", "ʝ"):
        n = d(80); amp = {"m":.45,"n":.45,"ɲ":.45,"l":.55,"ʝ":.5}[phon]
        y = voiced(n, FORMANTS[phon]) * amp
        if phon == "ʝ": y = y + 0.15 * noise_band(n, 2000, 6000)
        return fade(y, 8)
    if phon == "ɾ":                                   # tap: ~25 ms
        y = voiced(d(40), FORMANTS["ɾ"]) * 0.5
        y[d(14):d(26)] *= 0.1
        return fade(y, 4)
    if phon == "r":                                   # trill: ~3 taps at ~25 Hz
        n = d(110)
        y = voiced(n, FORMANTS["r"]) * 0.5
        t = np.arange(n) / FS
        mod = 0.5 * (1 + np.sign(np.sin(2*np.pi*25*t))) * 0.9 + 0.1
        return fade(y * mod, 6)
    if phon == "s":  return fade(noise_band(d(110), 4000, 7800) * 0.55, 10)
    if phon == "θ":  return fade(noise_band(d(110), 1500, 7500) * 0.18, 10)
    if phon == "f":  return fade(noise_band(d(100), 1500, 7500) * 0.18, 10)
    if phon == "x":  return fade(noise_band(d(110), 1200, 3800) * 0.45, 10)
    if phon == "p":  return burst_stop(60, 18, 400, 1500, False, 0.45)
    if phon == "t":  return burst_stop(60, 18, 3000, 6500, False, 0.45)
    if phon == "k":  return burst_stop(60, 25, 1400, 2800, False, 0.50)
    if phon == "b":  return burst_stop(50, 12, 400, 1500, True, 0.30)
    if phon == "d":  return burst_stop(50, 12, 3000, 6500, True, 0.30)
    if phon == "g":  return burst_stop(50, 15, 1400, 2800, True, 0.32)
    if phon == "tʃ": return np.concatenate([np.zeros(d(50)), fade(noise_band(d(90), 2500, 7000) * 0.5, 4)])
    raise ValueError(f"no sound defined for /{phon}/")

def read_letters(text, seseo=SESEO):
    segs, t = [], 0.0
    chunks = []
    for graph, phon, stressed in g2p(text, seseo):
        y = synth(phon, stressed)
        chunks.append(y)
        segs.append(dict(graph=graph, phon=phon, t0=t, t1=t + len(y)/FS))
        t += len(y)/FS
    wav = np.concatenate(chunks)
    wav = 0.9 * wav / (np.max(np.abs(wav)) + 1e-9)
    return wav, segs