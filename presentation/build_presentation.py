"""Build the 6-minute presentation: presentation/Speaking_Machine.pptx

Run first (from the repository root):
    .venv/Scripts/python.exe presentation/extract_figures.py   # notebook figures + tables
    .venv/Scripts/python.exe presentation/make_diagrams.py     # explanatory diagrams
then:
    .venv/Scripts/python.exe presentation/build_presentation.py

Every number on the slides comes from the notebook outputs (figures/*.csv, *.json), from the
synthesizer code (coart_synth.py), or from the sources listed on the "Fuentes" slide.
Speaker notes hold the script and the target time of each slide (total: 6 min).
"""
import json
import sys
from pathlib import Path

import pandas as pd
from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
FIG = HERE / "figures"
OUT = HERE / "Speaking_Machine.pptx"
sys.path.insert(0, str(HERE.parent / "Agent Components"))
import coart_synth as CS  # noqa: E402

# --- Style ----------------------------------------------------------------------------------
FONT, MATH = "Calibri", "Cambria Math"
NAVY, INK, SLATE, MUTED = "1E293B", "334155", "64748B", "94A3B8"
LINE, LIGHT, WHITE = "CBD5E1", "F1F5F9", "FFFFFF"
BLUE, BLUE_L = "0284C7", "E0F2FE"
AMBER, AMBER_L = "D97706", "FEF3C7"
GREEN, GREEN_L = "059669", "D1FAE5"
VIOLET, VIOLET_L = "7C3AED", "EDE9FE"
RED, RED_L = "DC2626", "FEE2E2"
TEAL = "0D9488"
# Loss-term colors = matplotlib default colors of the notebook's validation-components plot
T_DUR, T_F0, T_GAIN, T_COART, T_FORM = "1F77B4", "FF7F0E", "2CA02C", "D62728", "9467BD"

SECTIONS = [("Objetivo", NAVY), ("Piezas", VIOLET), ("Sintetizador", AMBER), ("Datos", GREEN),
            ("Red", BLUE), ("Resultados", TEAL), ("Límites", RED)]
ALIGN = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}
ANCHOR = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}
In = Inches


def rgb(h: str) -> RGBColor:
    return RGBColor.from_string(h)


# --- Low-level helpers ----------------------------------------------------------------------
def _runs(spec):
    """str with **bold** markup, or a list mixing such strings and (text, options) tuples."""
    if isinstance(spec, str):
        return [(p, {"bold": True} if i % 2 else {}) for i, p in enumerate(spec.split("**")) if p]
    out = []
    for r in spec:
        out.extend(_runs(r) if isinstance(r, str) else [r])
    return out


def _bullet(p, color: str, indent: float) -> None:
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(int(In(indent))))
    pPr.set("indent", str(-int(In(indent))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    etree.SubElement(clr, qn("a:srgbClr")).set("val", color)
    etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
    etree.SubElement(pPr, qn("a:buChar")).set("char", "•")


def fill_text(tf, paras, size=16, color=NAVY, bold=False, italic=False, align="l", font=FONT,
              after=0, spacing=None):
    """paras: one paragraph or a list; each is a str/run list, or a dict(text=..., **overrides)."""
    if not isinstance(paras, list) or (paras and isinstance(paras[0], tuple)):
        paras = [paras]
    for i, para in enumerate(paras):
        o = {}
        if isinstance(para, dict):
            o, para = para, para["text"]
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ALIGN[o.get("align", align)]
        p.space_after = Pt(o.get("after", after))
        if "before" in o:
            p.space_before = Pt(o["before"])
        if o.get("spacing", spacing):
            p.line_spacing = o.get("spacing", spacing)
        psize, pcolor = o.get("size", size), o.get("color", color)
        if o.get("bullet"):
            _bullet(p, o.get("bullet_color", pcolor), o.get("indent", 0.17))
        for text, r_o in _runs(para):
            r = p.add_run()
            r.text = text
            f = r.font
            f.size = Pt(r_o.get("size", psize))
            f.bold = r_o.get("bold", o.get("bold", bold))
            f.italic = r_o.get("italic", o.get("italic", italic))
            f.name = r_o.get("font", o.get("font", font))
            f.color.rgb = rgb(r_o.get("color", pcolor))
            if r_o.get("sub"):
                r._r.get_or_add_rPr().set("baseline", "-25000")


def _frame(tf, anchor, margin, wrap=True):
    tf.word_wrap = wrap
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = In(margin[0])
    tf.margin_top = tf.margin_bottom = In(margin[1])
    tf.vertical_anchor = ANCHOR[anchor]


def tbox(s, x, y, w, h, paras, anchor="t", margin=(0.04, 0.02), **kw):
    tb = s.shapes.add_textbox(In(x), In(y), In(w), In(h))
    _frame(tb.text_frame, anchor, margin)
    fill_text(tb.text_frame, paras, **kw)
    return tb


def shape(s, kind, x, y, w, h, fill=None, line=None, lw=1.0, dash=False, radius=None, paras=None,
          anchor="m", margin=(0.08, 0.04), align="c", **kw):
    sh = s.shapes.add_shape(kind, In(x), In(y), In(w), In(h))
    sh.shadow.inherit = False
    if radius is not None:
        sh.adjustments[0] = radius
    if fill:
        sh.fill.solid()
        sh.fill.fore_color.rgb = rgb(fill)
    else:
        sh.fill.background()
    if line:
        sh.line.color.rgb = rgb(line)
        sh.line.width = Pt(lw)
        if dash:
            sh.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    else:
        sh.line.fill.background()
    if paras is not None:
        _frame(sh.text_frame, anchor, margin)
        fill_text(sh.text_frame, paras, align=align, **kw)
    return sh


def rbox(s, x, y, w, h, radius=0.08, **kw):
    return shape(s, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, radius=radius, **kw)


def rect(s, x, y, w, h, **kw):
    return shape(s, MSO_SHAPE.RECTANGLE, x, y, w, h, **kw)


def circle(s, cx, cy, d, fill, text, size=13, color=WHITE):
    return shape(s, MSO_SHAPE.OVAL, cx - d / 2, cy - d / 2, d, d, fill=fill, paras=text, size=size,
                 color=color, bold=True, margin=(0, 0))


def arrow(s, x1, y1, x2, y2, color=SLATE, lw=1.75, dash=False, head=True):
    c = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, In(x1), In(y1), In(x2), In(y2))
    c.line.color.rgb = rgb(color)
    c.line.width = Pt(lw)
    if dash:
        c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    if head:
        tail = etree.SubElement(c.line._get_or_add_ln(), qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
    return c


def picture(s, path, x, y, w, h, halign="c", valign="t"):
    """Insert an image scaled to fit inside (w, h) without distortion; returns its box."""
    iw, ih = Image.open(path).size
    ar = iw / ih
    pw, ph = (h * ar, h) if w / h > ar else (w, w / ar)
    px = x + {"l": 0, "c": (w - pw) / 2, "r": w - pw}[halign]
    py = y + {"t": 0, "m": (h - ph) / 2, "b": h - ph}[valign]
    s.shapes.add_picture(str(path), In(px), In(py), In(pw), In(ph))
    return px, py, pw, ph


def label(s, x, y, w, text, color=SLATE, size=12):
    """Small uppercase section label."""
    return tbox(s, x, y, w, 0.3, text.upper(), size=size, color=color, bold=True)


def notes(s, text: str) -> None:
    s.notes_slide.notes_text_frame.text = text


# --- Slide frame ----------------------------------------------------------------------------
class Deck:
    def __init__(self):
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = In(13.333), In(7.5)
        self.blank = self.prs.slide_layouts[6]

    def slide(self, section, title, message=None):
        s = self.prs.slides.add_slide(self.blank)
        n = len(self.prs.slides)
        gap, total = 0.05, 12.33
        w = (total - gap * (len(SECTIONS) - 1)) / len(SECTIONS)
        for i, (name, col) in enumerate(SECTIONS):
            on = name == section
            rect(s, 0.5 + i * (w + gap), 0.2, w, 0.24, fill=col if on else "E2E8F0", paras=name,
                 size=10, color=WHITE if on else SLATE, bold=on, margin=(0, 0))
        tbox(s, 0.5, 0.52, 12.33, 0.62, title, size=28, bold=True, anchor="m")
        if message:
            tbox(s, 0.5, 1.12, 12.33, 0.42, message, size=16, color="475569", anchor="m")
        tbox(s, 0.5, 7.08, 6, 0.3, "Speaking Machine · Deep Learning", size=10, color=MUTED)
        tbox(s, 12.33, 7.08, 0.5, 0.3, str(n), size=10, color=MUTED, align="r")
        return s


# --- Data -----------------------------------------------------------------------------------
SUMMARY = pd.read_csv(FIG / "section8_summary.csv", index_col=0)
PHRASES = json.loads((FIG / "section8_phrases.json").read_text(encoding="utf-8"))
CONTROLS = pd.read_csv(FIG / "section7_controls.csv", index_col=0)


def metric(row: str, phrase: str) -> float:
    return float(SUMMARY.loc[row, phrase])


def f0_range_ratio(phrase: str) -> float:
    return metric("F0 range p5-p95 (st), DNN", phrase) / metric("F0 range p5-p95 (st), real", phrase)


# --- Slides ---------------------------------------------------------------------------------
def slide_title(d: Deck):
    s = d.prs.slides.add_slide(d.blank)
    rect(s, 0, 0, 13.333, 7.5, fill=NAVY)
    picture(s, FIG / "waveform_strip.png", 0.5, 4.75, 12.33, 1.4, valign="m")
    tbox(s, 0.8, 1.55, 11.5, 1.2, "Speaking Machine", size=60, bold=True, color=WHITE)
    tbox(s, 0.8, 2.8, 11.5, 0.7, "Una red neuronal que aprende a «tocar» un sintetizador de voz en español",
         size=26, color="BAE6FD")
    for i, (txt, col) in enumerate([("Sintetizador de formantes", AMBER), ("Red BiGRU", BLUE),
                                    ("37 min de audio real", GREEN)]):
        rbox(s, 0.8 + i * 3.05, 3.75, 2.85, 0.5, radius=0.5, fill=col, paras=txt, size=15, color=WHITE,
             bold=True)
    tbox(s, 0.8, 6.45, 11.5, 0.45, "Miguel Ángel Citarella  ·  Deep Learning", size=16, color="CBD5E1")
    notes(s, "⏱ 5 s\n\nSpeaking Machine: enseñar a una máquina a hablar español con muy pocos datos.")


def slide_objective(d: Deck):
    s = d.slide("Objetivo", "Objetivo: que una máquina hable español con pocos datos",
                "La apuesta: el sintetizador pone la física de la voz y la red solo aprende a controlarlo.")
    # Left: objectives
    cards = [
        (1.75, 1.55, NAVY, LIGHT, "Objetivo específico",
         "Enseñar a una máquina a **leer en voz alta**: un **sintetizador** produce la voz y una "
         "**red neuronal** aprende a controlarlo escuchando grabaciones reales."),
        (3.45, 1.75, VIOLET, VIOLET_L, "Objetivo general · hipótesis",
         "Si la red solo predice **10 números por fonema** y el sintetizador hace el resto, debería "
         "aprender con **mucho menos audio** que una TTS neuronal que genera todo el sonido."),
    ]
    for y, h, col, bg, head, body in cards:
        rect(s, 0.5, y, 5.6, h, fill=bg)
        rect(s, 0.5, y, 0.08, h, fill=col)
        label(s, 0.75, y + 0.12, 5.2, head, color=col)
        tbox(s, 0.75, y + 0.45, 5.2, h - 0.5, body, size=15, color=INK)
    y = 5.35
    rect(s, 0.5, y, 5.6, 1.5, fill=AMBER_L)
    rect(s, 0.5, y, 0.08, 1.5, fill=AMBER)
    label(s, 0.75, y + 0.12, 5.2, "Audio disponible para entrenar", color=AMBER)
    full = 3.4
    ours = full * 37.3 / (24.6 * 60)
    tbox(s, 0.75, y + 0.52, 1.35, 0.32, "Tacotron 2 [1]", size=13, color=INK, anchor="m")
    rect(s, 2.15, y + 0.54, full, 0.3, fill=NAVY, paras="24.6 h · 1 voz", size=12, color=WHITE, bold=True,
         align="r", margin=(0.08, 0))
    tbox(s, 0.75, y + 0.95, 1.35, 0.32, "Este proyecto", size=13, color=INK, anchor="m", bold=True)
    rect(s, 2.15, y + 0.97, max(ours, 0.06), 0.3, fill=VIOLET)
    tbox(s, 2.3, y + 0.95, 3.7, 0.34, [("37 min · 1 voz  →  ", {"bold": True}),
                                       ("≈ 40 veces menos", {"bold": True, "color": VIOLET})],
         size=13, color=INK, anchor="m")

    # Right: Tacotron 2 in one line + same second of speech, two representations
    x0, wr = 6.45, 6.38
    label(s, x0, 1.75, wr, "Referencia: Tacotron 2 (Google, 2018) [1]")
    steps = [("Texto", "letras", LIGHT, NAVY), ("Codificador", "conv + BiLSTM", LIGHT, NAVY),
             ("Atención +", "decodif. LSTM", LIGHT, NAVY), ("Mel", "espectrograma", NAVY, WHITE),
             ("WaveNet", "vocoder [2]", LIGHT, NAVY), ("Audio", "", LIGHT, NAVY)]
    gap = 0.14
    bw = (wr - gap * (len(steps) - 1)) / len(steps)
    for i, (a, b, bg, fg) in enumerate(steps):
        bx = x0 + i * (bw + gap)
        rbox(s, bx, 2.08, bw, 0.72, fill=bg, line=LINE if bg == LIGHT else None,
             paras=[{"text": a, "bold": True}, {"text": b, "size": 10}], size=11, color=fg, margin=(0.01, 0.02))
        if i:
            arrow(s, bx - gap + 0.02, 2.44, bx - 0.02, 2.44, color=MUTED, lw=1.5)
    tbox(s, x0, 2.86, wr, 0.34, "Predice el espectrograma completo: 80 bandas cada 12.5 ms.", size=12,
         color=SLATE)
    picture(s, FIG / "mel_vs_table.png", x0, 3.25, wr, 3.45)
    tbox(s, x0, 6.72, wr, 0.3, "Comparación teórica: no se entrenó Tacotron 2 con estos datos.",
         size=11, color=SLATE, italic=True)
    notes(s, "⏱ 35 s\n\n"
          "El objetivo específico fue que una máquina lea texto en español: un sintetizador produce el sonido "
          "y una red aprende a controlarlo con grabaciones reales.\n"
          "La referencia es Tacotron 2, de Google: una red recibe letras y genera el espectrograma completo, "
          "80 bandas cada 12.5 milisegundos, y otra red, WaveNet, lo convierte en audio. Se entrenó con 24.6 "
          "horas de una sola voz.\n"
          "Nuestra hipótesis: si la red solo predice 10 números por fonema, 100 por segundo en lugar de 6,400, "
          "debería bastar mucho menos audio. Aquí usamos 37 minutos, unas 40 veces menos.\n"
          "Es una comparación teórica: no entrenamos Tacotron 2 con estos datos.")


def mini_table(s, x, y, w, h, color, rows=4, cols=10):
    cw, ch = (w - 0.3) / cols, (h - 0.12) / rows
    shades = ["C4B5FD", "A78BFA", "DDD6FE", "8B5CF6", "EDE9FE"]
    for r in range(rows):
        for c in range(cols):
            rect(s, x + 0.15 + c * cw, y + 0.06 + r * ch, cw - 0.025, ch - 0.025,
                 fill=shades[(r * 3 + c * 7) % len(shades)])


def slide_pieces(d: Deck):
    s = d.slide("Piezas", "Cómo encajan las piezas",
                "Una tabla une todo: una fila por fonema y 10 columnas que controlan el sintetizador.")
    label(s, 0.5, 1.72, 6, "Hablar · texto nuevo")
    y1, h = 2.05, 1.25
    top = [(0.5, 1.75, None, NAVY, NAVY, ["**Texto**", {"text": "«El perro que corre…»", "size": 12}]),
           (2.6, 1.85, None, NAVY, NAVY, ["**Fonemas + acento**", {"text": "e l p e* r o k e …", "size": 12}]),
           (4.8, 2.0, BLUE, None, WHITE, [{"text": "Red neuronal", "bold": True, "size": 16},
                                          {"text": "el músico", "size": 12}]),
           (9.5, 2.0, AMBER, None, WHITE, [{"text": "Sintetizador", "bold": True, "size": 16},
                                           {"text": "el instrumento", "size": 12}]),
           (11.85, 0.98, None, NAVY, NAVY, ["**Audio**", {"text": "16 kHz", "size": 12}])]
    for x, w, fill, line, fg, paras in top:
        rbox(s, x, y1, w, h, fill=fill, line=line, lw=1.25, paras=paras, size=14, color=fg)
    rbox(s, 7.15, y1, 2.0, h, fill=VIOLET_L, line=VIOLET, lw=1.5)
    tbox(s, 7.15, y1 + 0.05, 2.0, 0.32, "Tabla T × 10", size=14, bold=True, color=VIOLET, align="c")
    mini_table(s, 7.15, y1 + 0.38, 2.0, 0.82, VIOLET)
    for xa, xb in [(2.25, 2.6), (4.45, 4.8), (6.8, 7.15), (9.15, 9.5), (11.5, 11.85)]:
        arrow(s, xa + 0.02, y1 + h / 2, xb - 0.02, y1 + h / 2, color=SLATE, lw=2)

    label(s, 0.5, 3.88, 6, "Entrenar · audiolibro")
    y2 = 4.2
    rbox(s, 0.5, y2, 1.75, h, line=GREEN, lw=1.25, paras=["**Grabación real**",
                                                          {"text": "un lector leyendo", "size": 12}], size=14)
    rbox(s, 2.6, y2, 1.85, h, fill=GREEN, paras=["**Extracción de features**",
                                                 {"text": "mide cada columna", "size": 12}], size=14, color=WHITE)
    rbox(s, 4.8, y2, 2.0, h, fill=VIOLET_L, line=VIOLET, lw=1.25, dash=True,
         paras=[{"text": "Tabla medida", "bold": True, "color": VIOLET}, {"text": "T × 10: la respuesta", "size": 12}],
         size=14)
    rbox(s, 7.15, y2, 2.0, h, fill=RED_L, line=RED, lw=1.25,
         paras=[{"text": "Pérdida", "bold": True, "color": RED}, {"text": "¿cuánto difieren las dos tablas?",
                                                                  "size": 12}], size=14)
    for xa, xb in [(2.25, 2.6), (4.45, 4.8), (6.8, 7.15)]:
        arrow(s, xa + 0.02, y2 + h / 2, xb - 0.02, y2 + h / 2, color=SLATE, lw=2)
    arrow(s, 8.4, y1 + h + 0.02, 8.4, y2 - 0.02, color=VIOLET, lw=2)
    tbox(s, 8.45, 3.55, 0.95, 0.3, "predicha", size=11, color=VIOLET, italic=True)
    arrow(s, 7.3, y2 - 0.02, 6.65, y1 + h + 0.02, color=RED, lw=2, dash=True)
    tbox(s, 5.0, 3.52, 1.6, 0.3, "ajusta los pesos", size=11, color=RED, italic=True, align="r")
    rbox(s, 9.5, y2, 3.33, h, fill=LIGHT, align="l", anchor="m", margin=(0.15, 0.06),
         paras=[{"text": "**Entrenar:** la red aprende a copiar la tabla medida.", "after": 6},
                "**Hablar:** la red llena la tabla para cualquier texto y el sintetizador la toca."],
         size=13, color=INK)
    for x, bg, col, head, body in [
        (0.5, AMBER_L, AMBER, "Sintetizador = instrumento.", " Reglas matemáticas de la voz; no contiene grabaciones."),
        (6.78, BLUE_L, BLUE, "Red = músico.", " Aprende a «tocarlo» escuchando a un lector real.")]:
        rbox(s, x, 5.85, 6.05, 0.9, fill=bg, align="l", margin=(0.2, 0.05),
             paras=[[(head, {"bold": True, "color": col}), (body, {})]], size=15, color=INK)
    notes(s, "⏱ 15 s\n\n"
          "El sistema tiene dos piezas unidas por una tabla: una fila por fonema y 10 columnas.\n"
          "Para hablar, la red llena la tabla y el sintetizador la toca.\n"
          "Para entrenar, medimos esa misma tabla en grabaciones reales y la red aprende a copiarla.")


def slide_voice(d: Deck):
    s = d.slide("Sintetizador", "Fundamento: la voz es una fuente que pasa por un filtro [7]",
                "La misma vibración de las cuerdas vocales se vuelve «a» o «i» según la forma de la boca.")
    y, h = 1.75, 1.15
    rbox(s, 0.5, y, 1.0, h, line=SLATE, paras=["**Aire**", {"text": "pulmones", "size": 11}], size=13)
    rbox(s, 1.75, y, 2.35, h, fill=NAVY, paras=[{"text": "FUENTE · cuerdas vocales", "bold": True},
                                                {"text": "vibran → pulsos (tono F0)", "size": 12},
                                                {"text": "no vibran → ruido (s, f, j)", "size": 12}],
         size=13, color=WHITE)
    rbox(s, 4.35, y, 1.9, h, fill=AMBER, paras=[{"text": "FILTRO · boca", "bold": True},
                                                {"text": "resonancias = formantes F1 F2 F3", "size": 12}],
         size=13, color=WHITE)
    rbox(s, 6.5, y, 0.6, h, line=SLATE, paras="**Voz**", size=13)
    for xa, xb in [(1.5, 1.75), (4.1, 4.35), (6.25, 6.5)]:
        arrow(s, xa + 0.02, y + h / 2, xb - 0.02, y + h / 2, color=SLATE, lw=2)
    picture(s, FIG / "source_filter.png", 0.5, 3.05, 6.6, 3.2)
    tbox(s, 0.5, 6.35, 6.6, 0.55, [("Valores del sintetizador:  ", {"bold": True}),
                                  ("/a/ F1 700 · F2 1220 Hz", {"color": "EA580C", "bold": True}),
                                  ("   ·   ", {}), ("/i/ F1 280 · F2 2250 Hz", {"color": "0891B2", "bold": True})],
         size=13, color=INK)

    x0, wr = 7.45, 5.38
    label(s, x0, 1.72, wr, "Cada fonema es una receta")
    recipes = [("Vocales", "a e i o u · pulsos + 3 formantes"),
               ("Nasales, líquidas", "m n ñ l · pulsos + formantes, menos volumen"),
               ("Fricativas", "s f j · ruido filtrado (s: 4 a 7.8 kHz)"),
               ("Oclusivas", "p t k b d g · silencio + explosión de ruido"),
               ("Vibrantes", "rr: el volumen pulsa 25 veces/s · r: breve caída")]
    for i, (a, b) in enumerate(recipes):
        yy = 2.05 + i * 0.47
        rbox(s, x0, yy, 1.65, 0.4, fill=AMBER, paras=a, size=12, color=WHITE, bold=True, margin=(0.03, 0))
        tbox(s, x0 + 1.75, yy, wr - 1.75, 0.4, b, size=13, color=INK, anchor="m")
    label(s, x0, 4.48, wr, "Coarticulación: la boca se desliza")
    px, py, pw, ph = picture(s, FIG / "coarticulation.png", x0, 4.8, 3.5, 2.2, halign="l")
    rbox(s, px + pw + 0.1, 4.85, x0 + wr - (px + pw + 0.1), 2.1, fill=AMBER_L, align="l", anchor="m",
         margin=(0.1, 0.05),
         paras=[{"text": "coart", "bold": True},
                {"text": "parte del fonema que se desliza hacia sus vecinos (0 a 1)", "size": 12, "after": 6},
                {"text": "- - -  0: salta", "size": 12, "bold": True, "color": SLATE},
                {"text": "——  0.65: desliza", "size": 12, "bold": True, "color": AMBER}],
         size=13, color=INK)
    notes(s, "⏱ 45 s\n\n"
          "El sintetizador copia cómo hablamos: una fuente y un filtro.\n"
          "Las cuerdas vocales vibran y producen pulsos; cuántos por segundo es el tono. Si no vibran, hay ruido "
          "de aire, como en la s.\n"
          "La garganta y la boca filtran ese sonido: refuerzan ciertas frecuencias, los formantes. Con los mismos "
          "pulsos, la boca abierta da una «a» y la lengua adelante da una «i».\n"
          "Cada tipo de fonema es una receta: vocales con pulsos y tres formantes, fricativas con ruido, "
          "oclusivas con silencio y explosión, la rr con un volumen que pulsa.\n"
          "Como la boca no salta de una posición a otra, el sintetizador desliza los formantes entre fonemas. "
          "Eso es la coarticulación; el parámetro coart dice qué parte del fonema se pasa deslizándose.")


def slide_synth(d: Deck):
    s = d.slide("Sintetizador", "El sintetizador por dentro: de texto a audio",
                "La red entra en un solo punto: la tabla de control de 10 números por fonema.")
    steps = [("1  Texto", "minúsculas, sin puntuación", "CBD5E1", NAVY),
             ("2  Fonemas", "sílabas + acento (22 fonemas)", "CBD5E1", NAVY),
             ("3  Tabla", "T × 10: reglas fijas… o la red", VIOLET, WHITE),
             ("4  Curvas", "cada 1 ms: tono, formantes, volumen", AMBER, WHITE),
             ("5  Fuente", "pulsos o ruido", AMBER, WHITE),
             ("6  Filtro", "3 resonadores → audio", AMBER, WHITE)]
    w, step = 2.22, 2.02
    for i, (a, b, bg, fg) in enumerate(steps):
        kind = MSO_SHAPE.PENTAGON if i == 0 else MSO_SHAPE.CHEVRON
        sh = shape(s, kind, 0.5 + i * step, 1.75, w, 1.15, fill=bg, margin=(0.04, 0.02),
                   paras=[{"text": a, "bold": True, "size": 15, "after": 2}, {"text": b, "size": 11.5}], color=fg)
        sh.adjustments[0] = 0.3
    tbox(s, 0.5, 2.98, 7.0, 0.32, "«camino» → k a m i* n o      (* = vocal tónica)", size=12, color=SLATE)
    tbox(s, 0.5 + 2 * step + 0.2, 2.95, 2.2, 0.32, "↑ aquí entra la red", size=13, color=VIOLET, bold=True)

    # Control panel
    x0, y0 = 0.5, 3.62
    label(s, x0, y0, 7.4, "Panel de control: 10 números por fonema")
    lw_, cw = 1.3, 0.61
    groups = [("Ritmo", 0, 2), ("Melodía", 2, 1), ("Volumen", 3, 1), ("Timbre", 4, 6)]
    for name, c0, n in groups:
        rect(s, x0 + lw_ + c0 * cw + 0.01, y0 + 0.33, n * cw - 0.02, 0.3, fill=NAVY, paras=name, size=10.5,
             color=WHITE, bold=True, margin=(0, 0))
    heads = ["duración", "coart", "F0", "gain", "F1", "BW1", "F2", "BW2", "F3", "BW3"]
    means = [("ms", 0, 1), ("0 a 1", 1, 1), ("Hz", 2, 1), ("0 a 1.25", 3, 1),
             ("resonancias de la boca (Hz) y su ancho", 4, 6)]
    for c, hname in enumerate(heads):
        rect(s, x0 + lw_ + c * cw + 0.01, y0 + 0.66, cw - 0.02, 0.36, fill=LIGHT, paras=hname, size=11,
             color=NAVY, bold=True, margin=(0, 0))
    for txt, c0, n in means:
        tbox(s, x0 + lw_ + c0 * cw, y0 + 1.04, n * cw, 0.3, txt, size=10, color=SLATE, align="c")
    rules = CS.specs_to_matrix(CS.text_to_specs("é"))[0]  # stressed /e/ with the fixed rules
    e_dnn = CONTROLS[(CONTROLS["ph"] == "e") & CONTROLS["stressed"]].iloc[0]
    dnn = [e_dnn[c] for c in CS.MATRIX_COLUMNS]
    fmt = lambda v, c: f"{v:.2f}" if c in (1, 3) else f"{v:.0f}"  # noqa: E731
    for r, (name, vals, bg, col) in enumerate([("Reglas fijas · «e» tónica", rules, WHITE, INK),
                                               ("Red · «e» de «perro»", dnn, BLUE_L, BLUE)]):
        yy = y0 + 1.38 + r * 0.5
        tbox(s, x0, yy, lw_ - 0.05, 0.45, name, size=11, color=col, bold=True, anchor="m")
        for c, v in enumerate(vals):
            rect(s, x0 + lw_ + c * cw + 0.01, yy, cw - 0.02, 0.45, fill=bg, line=LINE, lw=0.5,
                 paras=fmt(v, c), size=13, color=col, bold=r == 1, margin=(0, 0))
    tbox(s, x0, y0 + 2.42, 7.4, 0.55,
         f"La red alarga o acorta cada sonido y mueve el tono: esta «e» dura {dnn[0]:.0f} ms en vez de "
         f"{rules[0]:.0f} y sube a {dnn[2]:.0f} Hz.", size=12, color=SLATE)

    # Output figure (notebook, Section 7)
    x1, w1 = 8.2, 4.63
    label(s, x1, y0, w1, "Salida · «El perro que corre por el camino»")
    _, py, _, ph = picture(s, FIG / "synthesis_test.png", x1, y0 + 0.33, w1, 2.45)
    tbox(s, x1, py + ph + 0.05, w1, 0.55,
         [("Medio: ", {"bold": True}), ("tono en escalones, un valor por fonema. ", {}),
          ("Abajo: ", {"bold": True}), ("formantes que se deslizan.", {})], size=12, color=INK)
    notes(s, "⏱ 55 s\n\n"
          "Por dentro, el sintetizador hace seis pasos. Limpia el texto, lo pasa a fonemas con sílabas y acento, "
          "y llena una tabla de control.\n"
          "Esa tabla es donde entra la red. Sin red se usan reglas fijas: toda vocal tónica dura 170 ms y el tono "
          "es siempre 115 Hz.\n"
          "Luego convierte la tabla en curvas que cambian cada milisegundo, genera la fuente, pulsos o ruido, y "
          "la pasa por tres resonadores.\n"
          "Las 10 perillas son: duración y coart para el ritmo, F0 para la melodía, gain para el volumen y tres "
          "formantes con su ancho de banda para el timbre.\n"
          f"Comparen la «e» de «perro»: la regla da {rules[0]:.0f} ms y {rules[2]:.0f} Hz; la red da "
          f"{dnn[0]:.0f} ms y {dnn[2]:.0f} Hz, porque aprendió que en esa sílaba tónica el tono sube.\n"
          "A la derecha, el resultado del notebook: el tono se mueve, pero en escalones, un valor por fonema; "
          "los formantes sí se deslizan.")


def slide_data(d: Deck):
    s = d.slide("Datos", "Datos: de una grabación real a la tabla medida",
                "Cada columna de la tabla se mide automáticamente en el audio del lector.")
    y = 1.75
    chips = [(3.05, GREEN, WHITE, "Multilingual LibriSpeech (Meta) [3]"),
             (3.05, GREEN_L, INK, "1 lector (8882) · «La Isla del Tesoro»"),
             (2.55, GREEN_L, INK, "150 frases = 37 min · 16 kHz")]
    x = 0.5
    for w, bg, fg, txt in chips:
        rbox(s, x, y, w, 0.55, fill=bg, paras=txt, size=13, color=fg, bold=bg == GREEN, margin=(0.05, 0))
        x += w + 0.12
    wsplit = 12.83 - x
    wtr = wsplit * 128 / 150
    rect(s, x, y, wtr, 0.55, fill=NAVY, paras="128 entrenar · 32 min", size=12, color=WHITE, bold=True,
         margin=(0, 0))
    rect(s, x + wtr, y, wsplit - wtr, 0.55, fill=AMBER, paras="22 validar", size=11, color=WHITE, bold=True,
         margin=(0, 0))

    picture(s, FIG / "extraction_example.png", 0.5, 2.5, 6.75, 4.05, halign="l")
    tbox(s, 0.5, 6.6, 6.75, 0.42, "P1, «en dirección de su galera». Líneas = límites de cada fonema · cian = "
         "formantes · negro = tono · verde = volumen.", size=11, color=SLATE)

    x0, wr = 7.5, 5.33
    steps = [("Alineación forzada · MMS [4]", "marca inicio y fin de cada fonema; un silencio ≥ 50 ms "
              "se vuelve pausa", "duración"),
             ("Tono · pYIN [5], cada 10 ms", "mediana de los cuadros de cada fonema", "F0"),
             ("Energía, cada 10 ms", "relativa a la del lector, en la escala del sintetizador", "gain"),
             ("Formantes · Praat [6]", "tercio central del fonema, donde la boca está estable", "F1–F3\nBW1–3"),
             ("Ajuste de coart", "se prueban 17 valores; gana el que mejor copia la curva real de formantes",
              "coart")]
    for i, (a, b, col) in enumerate(steps):
        yy = 2.5 + i * 0.78
        circle(s, x0 + 0.21, yy + 0.35, 0.42, GREEN, str(i + 1), size=14)
        tbox(s, x0 + 0.5, yy, wr - 1.75, 0.72, [{"text": a, "bold": True, "size": 13},
                                                {"text": b, "size": 11.5, "color": SLATE}],
             color=NAVY, anchor="m")
        arrow(s, x0 + wr - 1.22, yy + 0.35, x0 + wr - 1.08, yy + 0.35, color=VIOLET, lw=1.5)
        rbox(s, x0 + wr - 1.05, yy + 0.08, 1.05, 0.56, fill=VIOLET_L, line=VIOLET, lw=1,
             paras=col, size=12, color=VIOLET, bold=True, margin=(0, 0))
    rbox(s, x0, 6.45, wr, 0.55, fill=AMBER_L, align="l", margin=(0.12, 0.03),
         paras=[("Control de calidad: ", {"bold": True}),
                ("se descartan alineaciones dudosas (< 0.25) y duraciones < 15 ms o > 600 ms → ", {}),
                ("21,617 fonemas", {"bold": True})], size=11.5, color=INK)
    notes(s, "⏱ 60 s\n\n"
          "Los datos son de Multilingual LibriSpeech: un solo lector leyendo «La Isla del Tesoro». Usamos 150 "
          "frases, 37 minutos: 128 para entrenar y 22 ocultas para validar.\n"
          "De cada grabación se mide la tabla de 10 columnas, en cinco pasos.\n"
          "1. Un alineador de Meta marca dónde empieza y termina cada fonema: eso da la duración. Los silencios "
          "de más de 50 ms se vuelven pausas.\n"
          "2. pYIN mide el tono cada 10 ms y se toma la mediana de cada fonema: la línea negra.\n"
          "3. La energía, relativa a la del lector, da el volumen: las barras verdes.\n"
          "4. Praat mide los formantes en el tercio central del fonema, donde la boca está quieta: las marcas cian.\n"
          "5. coart se estima probando 17 valores y quedándonos con el que mejor reproduce cómo se mueven los "
          "formantes reales.\n"
          "Un filtro de calidad descarta alineaciones dudosas y duraciones imposibles: quedan 21,617 fonemas.")


def slide_network(d: Deck):
    s = d.slide("Red", "La red: una BiGRU [8] que lee la frase en ambos sentidos",
                "Cada fonema necesita contexto: antes de una pausa se alarga; al final de la frase el tono baja.")
    rows = [("Salida", "10 números", 1.85, 0.5), ("Lineal", "256 → 10", 2.6, 0.42),
            ("GRU capa 2", "128 → y 128 ←", 3.3, 0.72), ("GRU capa 1", "128 → y 128 ←", 4.35, 0.72),
            ("Entrada", "32 + 5 = 37", 5.4, 0.62), ("Fonema", "", 6.35, 0.45)]
    for name, sub, y, h in rows:
        tbox(s, 0.5, y, 1.6, h, [{"text": name, "bold": True, "size": 13},
                                 {"text": sub, "size": 11, "color": SLATE}] if sub else
             [{"text": name, "bold": True, "size": 13}], color=NAVY, align="r", anchor="m")
    phon = ["a", "m", "i*", "n", "o"]
    cw, gap, x0 = 1.0, 0.26, 2.35
    xs = [x0 + i * (cw + gap) for i in range(len(phon))]
    for i, (x, p) in enumerate(zip(xs, phon)):
        cx = x + cw / 2
        rbox(s, x, 6.35, cw, 0.45, line=AMBER if "*" in p else NAVY, lw=1.5 if "*" in p else 1,
             paras=p, size=15, bold=True, color=AMBER if "*" in p else NAVY)
        rbox(s, x, 5.4, cw, 0.62, fill=LIGHT, line=LINE, paras=[{"text": "ID → 32", "size": 11},
                                                                 {"text": "+ 5 rasgos", "size": 11}], color=INK)
        for yl in (4.35, 3.3):
            rect(s, x, yl, cw, 0.32, fill=BLUE, paras="→", size=13, color=WHITE, bold=True, margin=(0, 0))
            rect(s, x, yl + 0.4, cw, 0.32, fill="7DD3FC", paras="←", size=13, color=NAVY, bold=True, margin=(0, 0))
        rbox(s, x, 2.6, cw, 0.42, fill=BLUE_L, line=LINE, paras="lineal", size=11, color=INK)
        rbox(s, x, 1.85, cw, 0.5, fill=VIOLET, paras="10", size=15, bold=True, color=WHITE)
        for ya, yb in [(6.35, 6.02), (5.4, 5.07), (4.35, 4.02), (3.3, 3.02), (2.6, 2.35)]:
            arrow(s, cx, ya - 0.01, cx, yb + 0.01, color=MUTED, lw=1.25)
        if i < len(phon) - 1:
            for yl in (4.35, 3.3):
                arrow(s, x + cw + 0.02, yl + 0.16, xs[i + 1] - 0.02, yl + 0.16, color=BLUE, lw=1.5)
                arrow(s, xs[i + 1] - 0.02, yl + 0.56, x + cw + 0.02, yl + 0.56, color="38BDF8", lw=1.5)
    tbox(s, x0, 1.55, xs[-1] + cw - x0, 0.3, "un fonema por columna, toda la frase a la vez",
         size=11, color=SLATE, italic=True, align="c")

    xr, wr = 8.55, 4.28
    rect(s, xr, 1.75, wr, 1.95, fill=LIGHT)
    label(s, xr + 0.15, 1.83, wr - 0.3, "Entrada por fonema")
    tbox(s, xr + 0.15, 2.15, wr - 0.3, 1.5,
         [{"text": "**Identidad** → vector de 32 que la red aprende: fonemas parecidos, vectores parecidos",
           "bullet": True, "after": 4},
          {"text": "**5 rasgos:** ¿tónica? ¿vocal? ¿inicio de palabra? ¿fin de palabra? posición en la frase (0 → 1)",
           "bullet": True}], size=12.5, color=INK)
    rect(s, xr, 3.85, wr, 2.2, fill=VIOLET_L)
    label(s, xr + 0.15, 3.93, wr - 0.3, "Salida → unidades del sintetizador", color=VIOLET)
    conv = [("duración", "exp, en escala log → siempre > 0"), ("coart", "sigmoide → entre 0 y 1"),
            ("F0", "semitonos sobre 111.9 Hz (mediana del lector)"), ("gain", "softplus → siempre > 0"),
            ("formantes", "media ± desviación de los datos")]
    for i, (a, b) in enumerate(conv):
        yy = 4.27 + i * 0.35
        tbox(s, xr + 0.15, yy, 1.05, 0.33, a, size=12, bold=True, color=VIOLET, anchor="m")
        tbox(s, xr + 1.2, yy, wr - 1.3, 0.33, b, size=12, color=INK, anchor="m")
    for i, (txt, bg) in enumerate([("428,106 parámetros", NAVY), ("dropout 0.1", SLATE)]):
        rbox(s, xr + i * 2.2, 6.25, 2.08 if i == 0 else 2.08, 0.5, radius=0.5, fill=bg, paras=txt, size=13,
             color=WHITE, bold=True)
    notes(s, "⏱ 30 s\n\n"
          "La red recibe, por cada fonema, su identidad, convertida en un vector de 32 números que aprende sola, "
          "y 5 rasgos: si es tónica, si es vocal, si empieza o termina palabra y su posición en la frase.\n"
          "Usa una GRU bidireccional de dos capas: un lector recorre la frase de izquierda a derecha y otro al "
          "revés, así cada fonema conoce su contexto completo. Por ejemplo, una vocal antes de una pausa se alarga.\n"
          "Una capa lineal entrega 10 números por fonema, y funciones fijas los convierten a unidades válidas "
          "para el sintetizador. En total, 428 mil parámetros.")


def slide_training(d: Deck):
    s = d.slide("Red", "Entrenamiento: comparar la tabla predicha con la medida",
                "Cinco términos, cada uno en la escala en que el oído percibe el error.")
    terms = [("1.0", "dur", T_DUR), ("0.25", "F0", T_F0), ("1.0", "gain", T_GAIN), ("1.0", "coart", T_COART),
             ("0.5", "form", T_FORM)]
    runs = [("L = ", {"bold": True})]
    for i, (lam, sub, col) in enumerate(terms):
        runs += [(("" if i == 0 else "  +  ") + lam + "·", {}), ("L", {"color": col, "bold": True}),
                 (sub, {"color": col, "bold": True, "sub": True})]
    rect(s, 0.5, 1.7, 12.33, 0.72, fill=LIGHT, paras=[runs], size=24, font=MATH, color=NAVY)
    sub = {"sub": True, "size": 13}

    def pair(pre, var, mid, post):
        return [(pre + var, {}), ("red", sub), (mid + var, {}), ("real", sub), (post, {})]

    cards = [("Duración", "1.0", T_DUR, pair("|log ", "d", " − log ", "|"),
              "Error relativo: 20 % de más pesa igual en una «r» corta que en una «a» larga."),
             ("Tono", "0.25", T_F0, pair("|12·log₂(", "f", " / ", ")|"),
              "En semitonos: el oído oye proporciones. Solo fonemas sonoros. λ bajo: sus valores (~3) dominarían."),
             ("Volumen", "1.0", T_GAIN, pair("(", "g", " − ", ")²"),
              "Diferencia directa en la escala del sintetizador (0.05 a 1.25)."),
             ("Coarticulación", "1.0", T_COART, pair("(", "c", " − ", ")²"),
              "Solo donde se pudo estimar: 79 % de vocales, nasales y líquidas."),
             ("Formantes", "0.5", T_FORM, pair("((", "F", " − ", ") / σ)²"),
              "Dividir por σ pone Hz y anchos de banda en la misma escala.")]
    w, gap = 2.35, (12.33 - 5 * 2.35) / 4
    for i, (name, lam, col, formula, why) in enumerate(cards):
        x = 0.5 + i * (w + gap)
        rect(s, x, 2.6, w, 2.15, fill=WHITE, line=LINE)
        rect(s, x, 2.6, w, 0.45, fill=col, paras=f"{name}  ·  λ = {lam}", size=13, color=WHITE, bold=True,
             margin=(0.02, 0))
        tbox(s, x, 3.1, w, 0.5, [formula], size=17, font=MATH, color=NAVY, align="c", anchor="m")
        tbox(s, x + 0.1, 3.62, w - 0.2, 1.1, why, size=12.5, color=INK)
    tbox(s, 0.5, 4.8, 12.33, 0.3, [("red", {"bold": True}), (" = predicho por la red  ·  ", {}),
                                   ("real", {"bold": True}), (" = medido en el audio  ·  cada término es un "
                                                               "promedio sobre los fonemas", {})],
         size=12, color=SLATE, align="c")
    tech = [("AdamW [9]", "lr 0.002 · momento β₁ = 0.9 · weight decay 10⁻⁴", WHITE),
            ("Lotes de 8 frases", "relleno + máscaras: solo se califica lo medido", WHITE),
            ("Dropout 0.1", "entre las 2 capas GRU", WHITE),
            ("Gradient clipping", "norma del gradiente ≤ 1", WHITE),
            ("Mejor época", "40 épocas; se guarda la de menor pérdida de validación: la 9", WHITE),
            ("No se usó", "early stopping ni ajuste de la tasa de aprendizaje", RED_L)]
    label(s, 0.5, 5.2, 12.33, "Optimización y regularización")
    w, gap = 1.95, (12.33 - 6 * 1.95) / 5
    for i, (a, b, bg) in enumerate(tech):
        x = 0.5 + i * (w + gap)
        rbox(s, x, 5.52, w, 1.42, fill=bg, line=LINE if bg == WHITE else RED, anchor="t", margin=(0.1, 0.08),
             paras=[{"text": a, "bold": True, "size": 14, "color": RED if bg == RED_L else NAVY, "after": 3},
                    {"text": b, "size": 12, "color": INK}], align="l")
    notes(s, "⏱ 35 s\n\n"
          "Para entrenar, la pérdida compara la tabla predicha con la medida en cinco términos.\n"
          "La duración se compara en logaritmo, para que el error sea relativo. El tono, en semitonos, porque "
          "el oído percibe proporciones; pesa 0.25 para que no domine. Volumen y coart, con error cuadrático. "
          "Los formantes se dividen por su desviación para que Hz y anchos de banda pesen parecido. Cada término "
          "se calcula solo donde hay medición.\n"
          "Optimizamos con AdamW, en lotes de 8 frases, con dropout y recorte de gradiente, durante 40 épocas, "
          "y nos quedamos con la época de menor error de validación: la 9.")


def phrase_figure_slide(s, k: int, callouts, note: str):
    """Notebook Section 8.1 figure of phrase P{k} with numbered callouts on its 4 panels."""
    px, py, pw, ph = picture(s, FIG / f"P{k}.png", 0.75, 1.7, 7.0, 5.3, halign="l")
    for n, f in enumerate((0.125, 0.37, 0.616, 0.86), 1):
        circle(s, 0.42, py + ph * f, 0.38, TEAL, str(n), size=13)
    x0, wr = 7.95, 4.88
    p = PHRASES[k - 1]
    rect(s, x0, 1.7, wr, 1.5, fill=LIGHT)
    tbox(s, x0 + 0.15, 1.78, wr - 0.3, 1.38,
         [{"text": f"▶  P{k} · notebook, sección 8.1", "bold": True, "color": TEAL, "size": 12, "after": 4},
          {"text": f"«{p['text']}»", "italic": True}], size=13.5, color=INK)
    for n, txt in enumerate(callouts, 1):
        yy = 3.42 + (n - 1) * 0.72
        circle(s, x0 + 0.19, yy + 0.3, 0.38, TEAL, str(n), size=13)
        tbox(s, x0 + 0.5, yy, wr - 0.5, 0.66, txt, size=13, color=INK, anchor="m")
    tbox(s, x0, 6.38, wr, 0.6, note, size=11, color=SLATE)


def phrase_callouts(k: int):
    P = f"P{k}"
    return [f"**Real:** el lector ({metric('Speech length (s), real', P):.2f} s)",
            f"**Sintetizado:** {metric('Speech length (s), DNN', P):.2f} s; pausas en los mismos lugares, timbre artificial",
            f"**Duración por fonema:** r = {metric('Duration r', P):.2f} con el lector",
            f"**Tono por fonema:** r = {metric('F0 r', P):.2f}; rango {metric('F0 range p5-p95 (st), DNN', P):.1f} "
            f"vs {metric('F0 range p5-p95 (st), real', P):.1f} semitonos"]


NOTE_8 = "La red recibe las pausas reales (#) del lector · franjas naranjas = vocales tónicas · r = 1 copia el patrón"


def slide_listen(d: Deck):
    s = d.slide("Resultados", "Escuchemos: lector real vs. nuestra máquina",
                "Frase de validación: la red nunca la escuchó durante el entrenamiento.")
    c = phrase_callouts(1)
    c[2] += "; pausas (#) más cortas"
    phrase_figure_slide(s, 1, c, NOTE_8)
    notes(s, "⏱ 20 s + audio\n\n"
          "Escuchemos una frase que la red nunca vio: primero el lector real, luego nuestra máquina.\n"
          "[Reproducir en el notebook, sección 8.1, P1: real y sintetizado]\n"
          "Arriba, los dos espectrogramas: el ritmo general coincide, 8.6 contra 8.9 segundos.\n"
          "Abajo, fonema por fonema: la duración sigue al lector y el tono tiene la misma forma, pero con menos "
          "rango: la entonación sale más plana.")


def slide_learned(d: Deck):
    s = d.slide("Resultados", "¿Qué aprendió la red?",
                "Aprende el patrón de ritmo y de melodía, pero memoriza pronto y aplana la entonación.")
    label(s, 0.5, 1.72, 7.3, "Curvas de aprendizaje · notebook, sección 6")
    _, py, _, ph = picture(s, FIG / "training_loss.png", 0.5, 2.05, 7.3, 2.6, halign="l")
    obs = [(T_F0, "**Validación:** mínimo en la época 9 (1.575; marca 8 del eje), luego sube hasta 1.74"),
           (T_DUR, "**Entrenamiento:** baja hasta 0.73 → la red memoriza las frases (sobreajuste)"),
           (T_F0, "**Derecha:** el término de tono domina y nunca baja de 3.2 semitonos")]
    for i, (col, txt) in enumerate(obs):
        yy = py + ph + 0.2 + i * 0.55
        circle(s, 0.62, yy + 0.24, 0.2, col, "")
        tbox(s, 0.85, yy, 6.95, 0.5, txt, size=13, color=INK, anchor="m")

    x0, wr = 8.15, 4.68
    label(s, x0, 1.72, wr, "Las 3 frases de validación · sección 8.2")
    lw_, cw = 2.34, (wr - 2.34) / 3
    rect(s, x0, 2.05, lw_, 0.42, fill=NAVY)
    for j in range(3):
        rect(s, x0 + lw_ + j * cw, 2.05, cw, 0.42, fill=NAVY, paras=f"P{j + 1}", size=13, color=WHITE, bold=True,
             margin=(0, 0))

    def grade(v, good, bad, higher=True):
        ok = v >= good if higher else v <= good
        poor = v < bad if higher else v > bad
        return GREEN_L if ok else (RED_L if poor else AMBER_L)

    rows = [("Ritmo: ¿sigue las duraciones? (r)", [metric("Duration r", f"P{j}") for j in (1, 2, 3)],
             lambda v: f"{v:.2f}", lambda v: grade(v, 0.7, 0.4)),
            ("Melodía: ¿sigue el tono? (r)", [metric("F0 r", f"P{j}") for j in (1, 2, 3)],
             lambda v: f"{v:.2f}", lambda v: grade(v, 0.7, 0.4)),
            ("Error medio de tono (semitonos)", [metric("F0 MAE (st)", f"P{j}") for j in (1, 2, 3)],
             lambda v: f"{v:.1f}", lambda v: grade(v, 3.0, 5.0, higher=False)),
            ("Rango de tono: red / real", [f0_range_ratio(f"P{j}") for j in (1, 2, 3)],
             lambda v: f"{100 * v:.0f} %", lambda v: AMBER_L)]
    for i, (name, vals, fmt, color) in enumerate(rows):
        yy = 2.47 + i * 0.58
        rect(s, x0, yy, lw_, 0.58, fill=WHITE, line=LINE, lw=0.5, paras=name, size=12, color=INK, align="l",
             margin=(0.08, 0))
        for j, v in enumerate(vals):
            rect(s, x0 + lw_ + j * cw, yy, cw, 0.58, fill=color(v), line=LINE, lw=0.5, paras=fmt(v), size=15,
                 color=NAVY, bold=True, margin=(0, 0))
    tbox(s, x0, 4.83, wr, 0.3, "r = 1: copia el patrón del lector · r = 0: no mejor que un valor constante",
         size=11, color=SLATE)
    r_lo = min(metric("Duration r", "P1"), metric("F0 r", "P1"), metric("Duration r", "P3"), metric("F0 r", "P3"))
    r_hi = max(metric("Duration r", "P1"), metric("F0 r", "P1"), metric("Duration r", "P3"), metric("F0 r", "P3"))
    ratios = [f0_range_ratio(f"P{j}") for j in (1, 2, 3)]
    take = [(GREEN, "✔", f"Sigue ritmo y melodía: r = {r_lo:.2f} a {r_hi:.2f} en P1 y P3"),
            (RED, "✘", f"Entonación más plana: usa {100 * min(ratios):.0f} a {100 * max(ratios):.0f} % del rango real"),
            (RED, "✘", f"No es estable: en P2 la melodía no coincide (r = {metric('F0 r', 'P2'):.2f})")]
    for i, (col, sym, txt) in enumerate(take):
        yy = 5.25 + i * 0.55
        circle(s, x0 + 0.18, yy + 0.24, 0.34, col, sym, size=12)
        tbox(s, x0 + 0.45, yy, wr - 0.45, 0.5, txt, size=13, color=INK, anchor="m")
    notes(s, "⏱ 25 s\n\n"
          "Las curvas muestran el problema principal: el error de entrenamiento sigue bajando, pero el de "
          "validación toca fondo en la época 9 y luego sube. La red empieza a memorizar.\n"
          "En las tres frases, la red sigue el patrón de ritmo y de melodía, con correlaciones de 0.7 a 0.8 en "
          "P1 y P3, pero usa solo entre 71 y 82 % del rango de tono real. Y en P2 la melodía no coincide.")


def slide_limits(d: Deck):
    s = d.slide("Límites", "Limitaciones: dos techos",
                "Un techo es lo máximo que se puede lograr aunque todo lo demás fuera perfecto.")
    cards = [
        (0.5, AMBER, AMBER_L, "Techo 1 · calidad sonora", "→ el sintetizador",
         "Aunque la red acertara toda la tabla, la voz seguiría sonando artificial.",
         ["Un solo tono por fonema → melodía en escalones",
          "Pulsos perfectos: sin aire ni las irregularidades de una voz real",
          "3 formantes y recetas fijas para las consonantes"],
         ["Tono continuo dentro de cada fonema",
          "Fuente glotal más realista: aspiración y pequeñas variaciones",
          "Más formantes y resonancias nasales",
          "Medirlo: sintetizar con la tabla medida del audio real («oráculo»)"]),
        (7.78, GREEN, GREEN_L, "Techo 2 · precisión prosódica", "→ los datos",
         "La red imita el ritmo y la melodía solo tan bien como lo permiten sus ejemplos.",
         ["128 frases para 428,106 pesos: memoriza desde la época 9",
          "Tono: ≈ 1 semitono de error en frases vistas, ≥ 3.2 en frases nuevas",
          "Mediciones automáticas con ruido: 1 de cada 4 vocales quedó sin tono medido",
          "El texto llega sin puntuación ni pausas"],
         ["Más frases: hay 2,582 grabaciones (11 h) del mismo libro; se usaron 150",
          "Early stopping y más regularización",
          "Entradas más ricas: puntuación, tipo de frase, predecir pausas"]),
    ]
    for x, col, bg, head, who, meaning, why, fix in cards:
        w = 5.05
        rect(s, x, 1.72, w, 4.6, fill=bg)
        rect(s, x, 1.72, w, 0.5, fill=col)
        tbox(s, x + 0.15, 1.72, w - 0.3, 0.5, [[(head, {"bold": True}), ("  " + who, {})]], size=15,
             color=WHITE, anchor="m")
        paras = [{"text": "Qué significa", "bold": True, "color": col, "size": 12},
                 {"text": meaning, "after": 6},
                 {"text": "Por qué", "bold": True, "color": col, "size": 12}]
        paras += [{"text": t, "bullet": True, "bullet_color": col, "after": 2} for t in why]
        paras += [{"text": "Cómo subirlo", "bold": True, "color": col, "size": 12, "before": 6}]
        paras += [{"text": t, "bullet": True, "bullet_color": col, "after": 2} for t in fix]
        tbox(s, x + 0.15, 2.3, w - 0.3, 4.0, paras, size=12.5, color=INK)
    # Ceiling diagram
    xa = 5.85
    arrow(s, xa, 6.15, xa, 1.95, color=SLATE, lw=1.5)
    tbox(s, xa - 0.3, 1.72, 2.0, 0.25, "naturalidad", size=10, color=SLATE, italic=True)
    for y, col, txt in [(2.7, AMBER, "Techo 1\nsintetizador"), (4.9, GREEN, "Techo 2\ndatos")]:
        arrow(s, xa + 0.1, y, 7.6, y, color=col, lw=2.5, dash=True, head=False)
        tbox(s, xa + 0.15, y - 0.62, 1.6, 0.58, txt, size=11, color=col, bold=True, anchor="b")
    circle(s, 6.95, 4.9, 0.26, NAVY, "")
    tbox(s, 6.65, 5.06, 0.6, 0.28, "hoy", size=11, color=NAVY, bold=True, align="c")
    arrow(s, 7.35, 4.8, 7.35, 2.82, color=GREEN, lw=2.5)
    tbox(s, xa + 0.1, 3.4, 1.3, 0.75, "más y mejores datos", size=10.5, color=GREEN, align="r", anchor="m")
    rect(s, 0.5, 6.45, 12.33, 0.52, fill=NAVY,
         paras="Cambiar la red no sube el techo 1. Más y mejores datos suben el techo 2… hasta chocar con el techo 1.",
         size=14, color=WHITE, bold=True)
    notes(s, "⏱ 30 s\n\n"
          "Hay dos techos.\n"
          "El primero es la calidad sonora, y lo pone el sintetizador: aunque la red acertara toda la tabla, "
          "sonaría artificial, porque hay un solo tono por fonema y la fuente es demasiado perfecta. Se sube "
          "mejorando el sintetizador, y se puede medir sintetizando con la tabla medida del audio real.\n"
          "El segundo es la precisión prosódica, y lo ponen los datos: con 128 frases la red memoriza, y las "
          "mediciones automáticas tienen ruido. Se sube con más frases (ya hay 11 horas del mismo libro) y "
          "con entradas más ricas.\n"
          "Cambiar la red no sube el primer techo.")


def slide_ai(d: Deck):
    s = d.slide(None, "Declaración de uso de IA")
    rect(s, 0.5, 1.4, 12.33, 1.0, fill=LIGHT)
    tbox(s, 0.75, 1.4, 11.9, 1.0, [[("Herramienta: ", {"bold": True}),
                                    ("Kiro, asistente de programación con IA (modelo Claude, de Anthropic).", {})]],
         size=18, color=NAVY, anchor="m")
    items = ["Revisar el README contra los resultados del notebook y corregir cifras (mínimo de validación, "
             "frase de prueba).",
             "Discutir y definir la estructura de esta presentación.",
             "Escribir los scripts que extraen las figuras del notebook, generan los diagramas explicativos y "
             "construyen las diapositivas (carpeta presentation/)."]
    label(s, 0.5, 2.7, 12, "Se usó para")
    tbox(s, 0.5, 3.05, 12.33, 2.2, [{"text": t, "bullet": True, "bullet_color": BLUE, "after": 8} for t in items],
         size=17, color=INK)
    rbox(s, 0.5, 5.2, 12.33, 0.75, fill="FEF08A", line=AMBER, align="l", margin=(0.2, 0.05),
         paras="[Completar: uso de IA en el código del sintetizador, el notebook y el README, si aplica]",
         size=16, color=NAVY, bold=True)
    tbox(s, 0.5, 6.2, 12.33, 0.5, "Todas las cifras y gráficas de resultados provienen de la ejecución del notebook.",
         size=15, color=SLATE, italic=True)
    notes(s, "⏱ 5 s\n\nResumir la declaración de uso de IA.")


def slide_sources(d: Deck):
    s = d.slide(None, "Fuentes")
    refs = [
        "[1] Shen, J., Pang, R., Weiss, R. J., et al. (2018). Natural TTS Synthesis by Conditioning WaveNet on "
        "Mel Spectrogram Predictions. ICASSP 2018. arXiv:1712.05884.",
        "[2] van den Oord, A., Dieleman, S., Zen, H., et al. (2016). WaveNet: A Generative Model for Raw Audio. "
        "arXiv:1609.03499.",
        "[3] Pratap, V., Xu, Q., Sriram, A., Synnaeve, G., Collobert, R. (2020). MLS: A Large-Scale Multilingual "
        "Dataset for Speech Research. Interspeech 2020. arXiv:2012.03411. Datos: OpenSLR 94, CC BY 4.0.",
        "[4] Pratap, V., Tjandra, A., Shi, B., et al. (2023). Scaling Speech Technology to 1,000+ Languages. "
        "arXiv:2305.13516. (Alineador MMS, vía torchaudio.)",
        "[5] Mauch, M., Dixon, S. (2014). pYIN: A Fundamental Frequency Estimator Using Probabilistic Threshold "
        "Distributions. ICASSP 2014.",
        "[6] Boersma, P., Weenink, D. Praat: doing phonetics by computer. praat.org · Jadoul, Y., Thompson, B., "
        "de Boer, B. (2018). Introducing Parselmouth: A Python interface to Praat. Journal of Phonetics, 71, 1–15.",
        "[7] Fant, G. (1960). Acoustic Theory of Speech Production. Mouton. (Modelo fuente-filtro.)",
        "[8] Cho, K., van Merriënboer, B., Gulcehre, C., et al. (2014). Learning Phrase Representations using RNN "
        "Encoder–Decoder for Statistical Machine Translation. EMNLP 2014. (GRU.)",
        "[9] Loshchilov, I., Hutter, F. (2019). Decoupled Weight Decay Regularization. ICLR 2019. (AdamW.)",
    ]
    tbox(s, 0.5, 1.35, 12.33, 5.6, [{"text": r, "after": 7} for r in refs], size=13, color=INK)
    tbox(s, 0.5, 6.7, 12.33, 0.35, "Datos de Tacotron 2 (arquitectura, espectrograma mel de 80 bandas cada 12.5 ms, "
         "24.6 h de una voz): secciones 2 y 3.1 de [1].", size=11, color=SLATE, italic=True)
    notes(s, "Fuentes (no se presenta).")


BACKUP_NOTE = {
    2: "El tono medido llega a ~250 Hz (mediana del lector: 112 Hz): cambio de voz o errores de octava de pYIN.",
    3: "La forma del tono coincide, pero la red queda casi siempre por debajo del tono del lector.",
}


def slide_backup(d: Deck, k: int):
    s = d.slide(None, f"Respaldo · frase P{k}", BACKUP_NOTE[k])
    phrase_figure_slide(s, k, phrase_callouts(k), NOTE_8)
    notes(s, f"Respaldo: P{k}. Audio en el notebook, sección 8.1.\n{BACKUP_NOTE[k]}")


def main() -> None:
    d = Deck()
    slide_title(d)
    slide_objective(d)
    slide_pieces(d)
    slide_voice(d)
    slide_synth(d)
    slide_data(d)
    slide_network(d)
    slide_training(d)
    slide_listen(d)
    slide_learned(d)
    slide_limits(d)
    slide_ai(d)
    slide_sources(d)
    slide_backup(d, 2)
    slide_backup(d, 3)
    d.prs.save(OUT)
    print(f"wrote {OUT} ({len(d.prs.slides)} slides)")


if __name__ == "__main__":
    main()
