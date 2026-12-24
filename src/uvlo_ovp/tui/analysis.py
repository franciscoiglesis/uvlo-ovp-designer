"""Terminal schematic and responsive selected-network readout."""

from rich.text import Text

from ..models import THRESHOLDS, Design, Evaluation
from ..presentation import volts
from ..profiles import device_for
from ..resistors import format_ohms

MINT = "bold #55e7c2"
MUTED = "#98b5cb"
GOLD = "#ffcb7c"


def circuit(result: Evaluation | None, compact: bool, profile) -> Text:
    device = device_for(profile)
    uv, ov, ref = (
        (device.uv.name, device.ov.name, device.reference) if device else ("UVLO", "OVP", "GND")
    )
    source = device.input_node if device else "VIN"
    values = list(map(format_ohms, result.network)) if result else ["Auto"] * 3
    if compact:
        parts = values if result else ("R1", "R2", "R3")
        wire = f"{source} ─" + "●".join(f"{part:─^9}" for part in parts) + f"─ {ref}"
        label = " " * (wire.index("●") - 4) + f"{uv:^9} {ov:^9}"
        return Text(wire + "\n" + label, style=GOLD)
    pad = " " * (len(source) + 3)
    boxes = [f" R{i} {value:^9}" for i, value in enumerate(values, 1)]
    top = pad + "     ".join("┌" + "─" * len(box) + "┐" for box in boxes)
    center = f"{source} ──┤" + "├──●──┤".join(boxes) + f"├── {ref}"
    bottom = pad + "  │  ".join("└" + "─" * len(box) + "┘" for box in boxes)
    label = " " * (center.index("●") - 4) + f"{uv:^9}"
    label = label.ljust(center.rindex("●") - 4) + f"{ov:^9}"
    return Text.assemble(
        (top + "\n", MUTED), (center + "\n", GOLD), (bottom + "\n", MUTED), (label, MINT)
    )


def analysis(d: Design, r: Evaluation, compact: bool) -> Text:
    metrics = [
        ("Divider", format_ohms(sum(r.network))),
        (f"I @ {d.vin:g} V", f"{r.current * 1e6:.3f} µA"),
        ("Total power", f"{sum(r.power) * 1e3:.4f} mW"),
        ("P1/2/3 (mW)", " / ".join(f"{x * 1e3:.3g}" for x in r.power)),
    ]
    metrics.append(("Recovery (V)", volts(r.margin)))
    if d.mode != "evaluate":
        uv, ov = d.selected(r)
        for label, typ, target in (
            ("UVLO error", uv.typ, d.uvlo),
            ("OVP error", ov.typ, d.ovp),
        ):
            metrics.append((label, f"{typ - target:+.3f} V  ({(typ - target) / target:+.2%})"))
    bands = [Text("INPUT (V)          Min       Typ       Max", style=MUTED)]
    for key in THRESHOLDS:
        band = getattr(r, key)
        bands.append(
            Text.assemble(
                (
                    f"{key.replace('_', ' ').upper():11}{'*' if key in d.edges else ' '}",
                    MINT if key in d.edges else MUTED,
                ),
                f"{volts(band.low):>10}",
                (f"{band.typ:10.3f}", MINT),
                f"{volts(band.high):>10}",
            )
        )
    bands.append(
        Text(
            f"Hysteresis   UV {r.uvlo_rise.typ - r.uvlo_fall.typ:.3f} V   OV {r.ovp_rise.typ - r.ovp_fall.typ:.3f} V",
            style=MUTED,
        )
    )
    info = [Text.assemble((f"{label:13}", MUTED), value) for label, value in metrics]
    if compact:
        lines = bands + info
    else:
        lines = []
        for i in range(max(len(bands), len(info))):
            line = bands[i] if i < len(bands) else Text()
            if i < len(info):
                line.pad_right(max(0, 42 - len(line)))
                line.append("   │  ", style="#40647c")
                line.append(info[i])
            lines.append(line)
    device = device_for(d.profile)
    if device and device.resistors[0] != "R1":
        lines.append(Text(device.mapping, style=GOLD))
    if d.mode == "ideal":
        lines.append(Text("Unloaded ideal ratios. Trip errors include typical bias.", style=MUTED))
    for warning in r.warnings:
        lines.append(Text("! " + warning, style=GOLD))
    return Text("\n").join(lines)
