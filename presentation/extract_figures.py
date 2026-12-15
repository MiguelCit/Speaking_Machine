"""Extract the figures and the Section 8.2 summary table saved in the notebook outputs.

The figures are written exactly as the notebook rendered them (no re-plotting).

Usage (from the repository root):
    .venv/Scripts/python.exe presentation/extract_figures.py

Output folder: presentation/figures/
    training_loss.png   Section 6, training and validation loss curves
    synthesis_test.png  Section 7, waveform / F0 / formants of the test sentence
    P1.png, P2.png, P3.png  Section 8.1, real vs. synthesized phrase comparisons
    section7_controls.csv   Section 7, DNN control table (T x 10) of the test sentence
    section8_summary.csv    Section 8.2, per-phrase metrics table
    section8_phrases.json   Section 8, utterance id and transcript of P1..P3
"""
import base64
import io
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "Agent Components" / "iteration2_stage1_fluency_dnn.ipynb"
OUT = Path(__file__).resolve().parent / "figures"

# Cell ids of the notebook cells whose outputs are extracted
CELL_TRAINING = "f0b288be"   # Section 6
CELL_SYNTH_TEST = "33441808"  # Section 7
CELL_PHRASES = "5b9b76a9"     # Section 8 (phrase list)
CELL_COMPARE = "b46c7d3c"     # Section 8.1 (3 figures)
CELL_SUMMARY = "20dc57f0"     # Section 8.2 (summary table)


def cell_outputs(cells: dict, cell_id: str) -> list:
    if cell_id not in cells:
        raise KeyError(f"Cell '{cell_id}' not found in {NOTEBOOK.name}")
    outputs = cells[cell_id].get("outputs", [])
    if not outputs:
        raise RuntimeError(f"Cell '{cell_id}' has no saved outputs. Run the notebook and save it first.")
    return outputs


def pngs(cells: dict, cell_id: str) -> list:
    return [base64.b64decode(o["data"]["image/png"])
            for o in cell_outputs(cells, cell_id) if "image/png" in o.get("data", {})]


def main() -> None:
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cells = {c.get("id"): c for c in nb["cells"]}
    OUT.mkdir(parents=True, exist_ok=True)

    written = {
        "training_loss.png": pngs(cells, CELL_TRAINING)[0],
        "synthesis_test.png": pngs(cells, CELL_SYNTH_TEST)[0],
    }
    compare = pngs(cells, CELL_COMPARE)
    if len(compare) != 3:
        raise RuntimeError(f"Expected 3 comparison figures in Section 8.1, found {len(compare)}")
    written.update({f"P{k}.png": png for k, png in enumerate(compare, 1)})
    for name, data in written.items():
        (OUT / name).write_bytes(data)

    # Section 7 control table (the HTML output that is not the audio player)
    html7 = next("".join(o["data"]["text/html"]) for o in cell_outputs(cells, CELL_SYNTH_TEST)
                 if "text/html" in o.get("data", {}) and "<table" in "".join(o["data"]["text/html"]))
    pd.read_html(io.StringIO(html7), index_col=0)[0].to_csv(OUT / "section7_controls.csv", encoding="utf-8")

    # Section 8.2 table, parsed from the saved HTML output
    html = next("".join(o["data"]["text/html"]) for o in cell_outputs(cells, CELL_SUMMARY)
                if "text/html" in o.get("data", {}))
    rows = re.findall(r"<tr>\s*<th>(.*?)</th>(.*?)</tr>", html, flags=re.S)
    table = {label.strip(): [float(v) for v in re.findall(r"<td>(.*?)</td>", tds)] for label, tds in rows}
    summary = pd.DataFrame(table, index=["P1", "P2", "P3"]).T
    summary.to_csv(OUT / "section8_summary.csv", encoding="utf-8")

    # Phrase ids and transcripts, parsed from the printed phrase list
    text = "".join("".join(o.get("text", "")) for o in cell_outputs(cells, CELL_PHRASES))
    phrases = [{"name": f"P{k}", "utt_id": u, "tokens": int(n), "text": t.strip()}
               for k, u, n, t in re.findall(r"P(\d) \((\S+), (\d+) tokens\): (.*)", text)]
    if len(phrases) != 3:
        raise RuntimeError(f"Expected 3 phrases in Section 8, found {len(phrases)}")
    (OUT / "section8_phrases.json").write_text(json.dumps(phrases, ensure_ascii=False, indent=2), encoding="utf-8")

    for name in [*written, "section7_controls.csv", "section8_summary.csv", "section8_phrases.json"]:
        print(f"wrote {OUT / name}")


if __name__ == "__main__":
    main()
