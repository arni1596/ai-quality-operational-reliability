"""Redraw assets/study.svg and assets/detail.svg from outputs/monitoring.csv.

The rollout gate is read from outputs/alerts.csv. The script does not rescore messages.
"""

from __future__ import annotations

import csv
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
MONITORING = ROOT / "outputs" / "monitoring.csv"
ALERTS = ROOT / "outputs" / "alerts.csv"

PAPER = "#faf4e9"
INK = "#24183b"
PLUM = "#6438a2"
PEACH = "#fbd2b0"
NIGHT = "#17243a"
SERIF = "Georgia, 'Times New Roman', Times, serif"
SANS = "'Segoe UI', Helvetica, Arial, sans-serif"
ORDER = ("baseline", "holdout", "monitoring", "unlabeled")


def esc(value: str) -> str:
    return escape(str(value), {"'": "&apos;", '"': "&quot;"})


def text(x, y, value, size, fill, font, weight="400", anchor="start", spacing=None, opacity=None):
    extra = ""
    if spacing is not None:
        extra += f' letter-spacing="{spacing}"'
    if opacity is not None:
        extra += f' fill-opacity="{opacity}"'
    return (
        f'<text x="{x}" y="{y}" fill="{fill}" font-family="{font}" font-size="{size}" '
        f'font-weight="{weight}" text-anchor="{anchor}"{extra}>{esc(value)}</text>'
    )


def document(width, height, title, desc, parts):
    body = "\n  ".join(parts)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">\n'
        f"  <title>{esc(title)}</title>\n"
        f"  <desc>{esc(desc)}</desc>\n"
        f'  <rect width="{width}" height="{height}" fill="{PAPER}"/>\n'
        f"  {body}\n"
        f"</svg>\n"
    )


def percent_1(value: Decimal) -> str:
    shown = (value * Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    if shown == shown.to_integral_value():
        return f"{int(shown)}%"
    return f"{shown}%"


def load():
    with MONITORING.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    found = {row["batch"]: row for row in rows}
    if tuple(found) != ORDER:
        raise SystemExit(f"Unexpected monitoring batches: {tuple(found)}")
    with ALERTS.open(encoding="utf-8", newline="") as handle:
        alerts = [row for row in csv.DictReader(handle) if row["alert"] == "recall_below_floor"]
    floors = {row["batch"]: Decimal(row["threshold"]) for row in alerts}
    if floors.get("holdout") != Decimal("0.85") or floors.get("monitoring") != Decimal("0.85"):
        raise SystemExit("85% rollout gate is not in alerts.csv")
    for batch in ("holdout", "monitoring"):
        if Decimal(found[batch]["recall"]) != Decimal(alerts_value(alerts, batch)):
            raise SystemExit(f"{batch} recall does not match alerts.csv")
    recalls = {batch: Decimal(found[batch]["recall"]) for batch in ("baseline", "holdout", "monitoring")}
    if percent_1(recalls["holdout"]) != "71.4%" or recalls["holdout"] != Decimal("0.7143"):
        raise SystemExit("Holdout recall is not 0.7143 / 71.4%")
    if percent_1(recalls["monitoring"]) != "50%" or recalls["monitoring"] != Decimal("0.5"):
        raise SystemExit("Monitoring recall is not 0.5 / 50%")
    if recalls["baseline"] != Decimal("1.0"):
        raise SystemExit("Baseline recall is not 1.0")
    if found["unlabeled"]["recall"] != "":
        raise SystemExit("Unlabeled recall is present; the figure expects it to be blank")
    gate = Decimal("0.85")
    return {"rows": found, "recalls": recalls, "gate": gate}


def alerts_value(alerts, batch):
    matches = [row["value"] for row in alerts if row["batch"] == batch]
    if len(matches) != 1:
        raise SystemExit(f"Expected one recall alert for {batch}")
    return matches[0]


def study(facts):
    title = "Holdout recall 71.4% and monitoring recall 50%"
    desc = (
        "Synthetic messages. Recall moves from 1.0 in baseline to 0.7143 in holdout and 0.5 in monitoring. "
        "Holdout and monitoring are below the 0.85 rollout gate in alerts.csv."
    )
    plot_top = Decimal(250)
    plot_bottom = Decimal(520)
    plot_h = plot_bottom - plot_top
    gate_y = plot_bottom - facts["gate"] * plot_h
    centers = {"baseline": 250, "holdout": 560, "monitoring": 870}
    parts = [
        text(48, 52, "AI QUALITY", 16, PLUM, SANS, spacing="1.8"),
        text(1152, 52, "SYNTHETIC MESSAGES", 16, INK, SANS, anchor="end", opacity="0.72"),
        '<line x1="48" y1="72" x2="1152" y2="72" stroke="#6438a2" stroke-width="1.5"/>',
        text(48, 128, "Both miss the 85% gate", 48, INK, SERIF),
        text(48, 172, "Holdout recall is 71.4%. Monitoring recall is 50%.", 22, INK, SANS),
        f'<line x1="140" y1="{plot_bottom}" x2="1040" y2="{plot_bottom}" stroke="{INK}" stroke-width="1.5"/>',
        f'<line x1="140" y1="{gate_y}" x2="1040" y2="{gate_y}" stroke="{PLUM}" stroke-width="1.5" stroke-dasharray="7 6"/>',
        text(1048, float(gate_y) + 5, "85% gate", 16, PLUM, SANS),
    ]
    for batch, center in centers.items():
        recall = facts["recalls"][batch]
        row = facts["rows"][batch]
        height = (recall * plot_h).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        y = plot_bottom - height
        color = PLUM if recall >= facts["gate"] else NIGHT
        parts.append(f'<rect x="{center - 56}" y="{y}" width="112" height="{height}" fill="{color}"/>')
        parts.append(text(center, y - 14, percent_1(recall), 22, INK, SERIF, anchor="middle"))
        parts.append(text(center, 552, batch.capitalize(), 18, INK, SANS, anchor="middle"))
        parts.append(text(center, 578, f"recall {row['recall']}", 16, INK, SANS, anchor="middle", opacity="0.75"))
        parts.append(
            text(
                center,
                604,
                f"{row['tp']} true positives · {row['fn']} false negatives",
                16,
                INK,
                SANS,
                anchor="middle",
            )
        )
    unlabeled = facts["rows"]["unlabeled"]
    parts.append(
        text(
            48,
            662,
            f"Evaluation path in monitoring.csv: baseline {facts['rows']['baseline']['recall']} → "
            f"holdout {facts['rows']['holdout']['recall']} → monitoring {facts['rows']['monitoring']['recall']}. "
            f"Unlabeled batch: {unlabeled['volume']} messages, recall blank.",
            16,
            INK,
            SANS,
            opacity="0.78",
        )
    )
    parts.append(
        text(
            48,
            698,
            "Sources outputs/monitoring.csv and the 0.85 threshold in outputs/alerts.csv · Synthetic messages",
            16,
            INK,
            SANS,
            opacity="0.72",
        )
    )
    return document(1200, 736, title, desc, parts)


def counted(value, singular):
    number = int(value)
    name = singular if number == 1 else f"{singular}s"
    return f"{number} {name}"


def card_copy(batch, facts):
    row = facts["rows"][batch]
    if batch == "unlabeled":
        return [
            "UNLABELED",
            "No recall",
            "recall blank",
            f"{row['volume']} messages",
            f"{row['labeled']} labeled",
            f"Label coverage {row['label_coverage']}",
            "Recall not scored",
        ]
    recall = facts["recalls"][batch]
    relation = "Meets the 85% gate" if recall >= facts["gate"] else "Misses the 85% gate"
    return [
        batch.upper(),
        percent_1(recall),
        f"recall {row['recall']}",
        f"{row['labeled']} labeled",
        counted(row["tp"], "true positive"),
        counted(row["fn"], "false negative"),
        relation,
    ]


def detail(facts):
    title = "Evaluation path in monitoring.csv"
    desc = (
        "Synthetic messages move from baseline recall 1.0 to holdout 0.7143 and monitoring 0.5. "
        "The unlabeled batch has a blank recall. Holdout and monitoring miss the 0.85 gate."
    )
    parts = [
        text(48, 52, "AI QUALITY", 16, PLUM, SANS, spacing="1.8"),
        text(1152, 52, "SYNTHETIC MESSAGES", 16, INK, SANS, anchor="end", opacity="0.72"),
        '<line x1="48" y1="72" x2="1152" y2="72" stroke="#6438a2" stroke-width="1.5"/>',
        text(48, 124, "The evaluation path", 46, INK, SERIF),
        text(48, 164, "Baseline, holdout, monitoring, then the unlabeled batch.", 20, INK, SANS),
    ]
    width = 249
    gap = 36
    y = 204
    height = 360
    for index, batch in enumerate(ORDER):
        x = 48 + index * (width + gap)
        lines = card_copy(batch, facts)
        if batch == "unlabeled":
            fill, ink, accent = PAPER, INK, PLUM
            stroke = f' stroke="{PLUM}" stroke-width="1.5"'
        elif facts["recalls"][batch] >= facts["gate"]:
            fill, ink, accent = PEACH, INK, PLUM
            stroke = ""
        else:
            fill, ink, accent = NIGHT, PAPER, PEACH
            stroke = ""
        parts.append(f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{fill}"{stroke}/>')
        parts.append(text(x + 24, y + 44, lines[0], 15, accent, SANS, spacing="1.1"))
        parts.append(text(x + 24, y + 108, lines[1], 36, ink, SERIF))
        parts.append(text(x + 24, y + 148, lines[2], 16, ink, SANS, opacity="0.8"))
        for line_index, line in enumerate(lines[3:]):
            parts.append(text(x + 24, y + 200 + line_index * 36, line, 18, ink, SANS))
        if index < len(ORDER) - 1:
            x1 = x + width + 6
            x2 = x + width + gap - 6
            mid = y + height / 2
            parts.append(f'<line x1="{x1}" y1="{mid}" x2="{x2 - 8}" y2="{mid}" stroke="{PLUM}" stroke-width="1.5"/>')
            parts.append(f'<polygon points="{x2 - 8},{mid - 4} {x2},{mid} {x2 - 8},{mid + 4}" fill="{PLUM}"/>')
    parts.append(
        text(
            48,
            620,
            "Source outputs/monitoring.csv · Gate threshold 0.85 from outputs/alerts.csv · Synthetic messages",
            16,
            INK,
            SANS,
            opacity="0.72",
        )
    )
    return document(1200, 664, title, desc, parts)


def main():
    facts = load()
    assets = ROOT / "assets"
    assets.mkdir(exist_ok=True)
    (assets / "study.svg").write_text(study(facts), encoding="utf-8")
    (assets / "detail.svg").write_text(detail(facts), encoding="utf-8")
    for batch in ORDER:
        row = facts["rows"][batch]
        print(
            f"{batch} recall={row['recall'] or 'blank'} labeled={row['labeled']} "
            f"tp={row['tp']} fn={row['fn']} volume={row['volume']}"
        )
    print("gate 0.85 from alerts.csv")
    print(f"sources {MONITORING} {ALERTS}")


if __name__ == "__main__":
    main()
