"""Engineering notation shared by terminal interfaces."""

import re
from decimal import Decimal, DecimalException

from .models import THRESHOLDS, Design, Evaluation, number
from .profiles import PARAMETERS, Device, device_for
from .resistors import format_ohms, ohms


def scaled_number(token: str, exponent: int, label: str) -> float:
    """Shift the decimal point before rounding to a floating-point SI value."""
    try:
        entered = Decimal(token)
        value = float(entered.scaleb(exponent))
    except DecimalException as exc:
        raise ValueError(f"Enter a valid number for {label}.") from exc
    if entered and not value:
        raise ValueError(f"{label} is too small.")
    return number(value, label)


def amperes(token: str) -> float:
    match = re.fullmatch(
        r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s*(uA|µA|μA|mA|A)?", token.strip()
    )
    if not match:
        raise ValueError("Enter a current in µA, for example 50 or 50uA.")
    return scaled_number(match[1], {"A": 0, "mA": -3}.get(match[2], -6), "Current")


def inputs(mode: str, profile, fields: dict, fixed) -> Design:
    """Translate form input to SI once for both interfaces."""
    options = {}
    for key, value in fields.items():
        if value is None:
            continue
        try:
            if key in ("series", "reverse", "uvlo_edge", "ovp_edge"):
                options[key] = value
            elif key in ("r_min", "r_max"):
                options[key] = ohms(value)
            elif key in ("current", "i_min", "i_max"):
                options[key] = amperes(value)
            elif key == "tolerance":
                options[key] = scaled_number(value, -2, "Tolerance")
            elif key == "top":
                options[key] = int(value)
            else:
                options[key] = float(value)
        except ValueError as exc:
            raise ValueError(f"Check {key.replace('_', ' ')}. {exc}") from exc
    return Design(
        profile,
        mode=mode,
        fixed=tuple(ohms(x) if x is not None else None for x in fixed),
        **options,
    )


def network_text(result: Evaluation):
    return "   ".join(f"R{i} {format_ohms(r)}" for i, r in enumerate(result.network, 1))


def volts(value: float | None) -> str:
    return "—" if value is None else f"{value:.3f}"


def details(d: Design, r: Evaluation) -> str:
    lines = [
        network_text(r),
        "",
        "VIN (V)            Min       Typ       Max",
    ]
    for key in THRESHOLDS:
        band = getattr(r, key)
        lines.append(
            f"{key.replace('_', ' ').upper():12}{volts(band.low):>10}{band.typ:10.3f}{volts(band.high):>10}"
        )
    lines.extend(
        (
            "",
            f"Hysteresis   UV {r.uvlo_rise.typ - r.uvlo_fall.typ:.3f} V   OV {r.ovp_rise.typ - r.ovp_fall.typ:.3f} V",
            f"At {d.vin:g} V      {r.current * 1e6:.3f} µA   {sum(r.power) * 1e3:.4f} mW",
            "P1–P3 (mW)   " + "   ".join(f"{x * 1e3:.4f}" for x in r.power),
            f"Total        {format_ohms(sum(r.network))}",
            f"Recovery margin   {volts(r.margin)} V",
        )
    )
    if d.mode != "evaluate":
        u, o = d.errors(r)
        lines.extend(
            (
                f"UVLO error   {u:+.4f} V   ({u / d.uvlo:+.2%})",
                f"OVP error    {o:+.4f} V   ({o / d.ovp:+.2%})",
            )
        )
    lines.extend(f"⚠ {msg}" for msg in r.warnings)
    return "\n".join(lines)


NO_MATCH = "No matches. Check fixed values, reverse protection, current and trip limits, or widen the resistor range."


def headings(d: Design):
    u, o = ("↑" if edge == "rising" else "↓" for edge in (d.uvlo_edge, d.ovp_edge))
    return ("#", "R1", "R2", "R3", f"UVLO {u}", f"OVP {o}", "I (µA)", "Error (V)")


def candidate(rank: int, design: Design, result: Evaluation) -> tuple[str, ...]:
    u, o = (band.typ for band in design.selected(result))
    error = abs(u - design.uvlo) + abs(o - design.ovp)
    return (
        f"{rank}!" if result.warnings else str(rank),
        *map(format_ohms, result.network),
        f"{u:.3f}",
        f"{o:.3f}",
        f"{result.current * 1e6:.2f}",
        "—" if design.mode == "evaluate" else f"{error:.4f}",
    )


def summary(report) -> str:
    d = report.design
    lines = [f"{report.name} · {d.profile.name} {d.profile.revision} · {d.mode}"]
    lines.append(f"Selected edges   UVLO {d.uvlo_edge}   OVP {d.ovp_edge}")
    device = device_for(d.profile)
    if not device:
        lines.append("Custom profile")
    elif device.resistors[0] != "R1":
        lines.append(device.mapping)
    if d.vdd is not None:
        lines.append(f"Monitor VDD {d.vdd:g} V   VMON {d.vin:g} V")
    if d.mode == "ideal":
        lines.append("Ideal ratios are unloaded. Trip errors include typical input bias.")
    if not report.results:
        return "\n".join([*lines, NO_MATCH])
    if len(report.results) > 1:
        rows = [headings(d)] + [candidate(i, d, r) for i, r in enumerate(report.results, 1)]
        widths = [max(map(len, col)) for col in zip(*rows, strict=True)]
        for row in rows:
            lines.append(
                "  ".join(value.rjust(width) for value, width in zip(row, widths, strict=True))
            )
        if any(r.warnings for r in report.results):
            lines.append("! Check warnings for marked rows with --json or --output.")
    lines.append("\n#1  " + details(d, report.results[0]))
    return "\n".join(lines) + "\n"


def device_summary(device: Device) -> str:
    p = device.profile
    top, middle, bottom = device.resistors
    supply = "VDD" if device.separate_supply else device.input_node
    low, high = device.supply
    lines = [
        f"{device.manufacturer} · {p.name} · {device.category}",
        f"{p.revision} · {device.table}",
        f"{device.input_node} ─ {top} ─ {device.uv.name} ─ {middle} ─ {device.ov.name} ─ {bottom} ─ {device.reference}  (datasheet)",
        f"{supply} {low:g}–{high:g} V operating, {device.absolute_max:g} V absolute maximum",
    ]
    if device.resistors[0] != "R1":
        lines.append(device.mapping)
    if device.reverse_r1:
        lines.append(
            f"Reverse polarity requires R1 ≥ {format_ohms(device.reverse_r1)} including tolerance."
        )
    if device.notes:
        lines.append(device.notes)
    return "\n".join(lines)


def device_details(device: Device) -> str:
    lines = [
        device_summary(device),
        device.profile.source,
        "",
        "Pin parameter         Min        Typ        Max    Provenance",
    ]
    for key in PARAMETERS:
        b = getattr(device.profile, key)
        unit, factor = ("nA", 1e9) if key.endswith("leak") else ("V", 1)
        label = key.replace("_", " ").upper() + " " + unit
        lines.append(
            f"{label:<16}{b.low * factor:9g}{b.typ * factor:11g}{b.high * factor:11g}    {device.provenance[key]}"
        )
    for pin in (device.uv, device.ov):
        lines.append(f"{pin.name}   absolute {pin.absolute_min:g} to {pin.absolute_max:g} V")
        for label, span in (
            ("operating", pin.operating),
            ("bias characterized", pin.characterized),
        ):
            if span:
                lower = "max" if span[0] is None else f"{span[0]:g} to"
                lines.append(f"  {label} {lower} {span[1]:g} V")
            elif label == "operating":
                lines.append("  operating range unavailable")
    return "\n".join(lines)
