"""Keyboard-driven voltage plot and same-search comparison."""

from rich.text import Text
from textual.containers import Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Static

from ..models import THRESHOLDS, Design, Evaluation, Report
from ..presentation import network_text, volts
from .analysis import GOLD, MINT, MUTED


def plot(d: Design, r: Evaluation, width: int) -> Text:
    """Plot all four events on one linear input-voltage scale."""
    targets = {} if d.mode == "evaluate" else dict(zip(d.edges, (d.uvlo, d.ovp), strict=True))
    events = [(key, getattr(r, key)) for key in THRESHOLDS]
    values = [value for _, b in events for value in (b.low, b.typ, b.high) if value is not None]
    left = min(0, *values)
    right = max(0, *values, *targets.values())
    span = right - left or 1
    steps = max(36, width - 15) // 4 * 4

    def position(value):
        return round((value - left) / span * steps)

    axis = [" "] * (steps + 1)
    for tick in range(5):
        label = f"{left + span * tick / 4:.4g}"
        start = max(0, min(tick * steps // 4 - len(label) // 2, len(axis) - len(label)))
        axis[start : start + len(label)] = label
    lines = [
        Text(network_text(r), style=GOLD),
        Text(""),
        Text("Input (V)    " + "".join(axis), style=MUTED),
        Text("             " + ("┬" + "─" * (steps // 4 - 1)) * 4 + "┬", style=MUTED),
    ]
    table = [Text("Event (V)           Min        Typ        Max     Target", style=MUTED)]
    for key, band in events:
        cells = [" "] * (steps + 1)
        nominal = position(band.typ)
        if band.complete:
            lo, hi = position(band.low), position(band.high)
            cells[lo : hi + 1] = ["━"] * (hi - lo + 1)
            cells[lo], cells[hi] = "╞", "╡"
        cells[nominal] = "●"
        target = targets.get(key)
        if target is not None:
            index = position(target)
            cells[index] = "◉" if index == nominal else "◆"
        name = key.replace("_", " ").upper()
        line = Text(f"{name:<13}", style=MINT if key in d.edges else MUTED)
        line.append("".join(cells), style="#71b8e6")
        line.stylize(MINT, 13 + nominal, 14 + nominal)
        if target is not None:
            line.stylize(GOLD, 13 + index, 14 + index)
        lines.append(line)
        table.append(
            Text(
                f"{name:<12}{volts(band.low):>11}{volts(band.typ):>11}"
                f"{volts(band.high):>11}{volts(target):>11}"
            )
        )
    if r.margin is None:
        lines.append(Text("Recovery window unavailable", style=GOLD))
    elif r.margin <= 0:
        lines.append(Text(f"No common recovery window   ·   margin {r.margin:.3f} V", style=GOLD))
    else:
        start, end = r.uvlo_rise.high, r.ovp_fall.low
        lines.append(
            Text(
                "Recovery     "
                + " " * position(start)
                + "═" * (position(end) - position(start) + 1),
                style=MINT,
            )
        )
        lines.append(Text(f"Recovery     {start:.3f} to {end:.3f} V   ·   margin {r.margin:.3f} V"))
    legend = "● Typical    ╞━╡ Min–max"
    if targets:
        legend += "    ◆ Target    ◉ Same plot position"
    lines.extend([Text(legend, style=MUTED), Text(""), *table])
    lines.extend(Text("! " + warning, style=GOLD) for warning in r.warnings)
    return Text("\n").join(lines)


def comparison(report: Report, pinned: int, active: int) -> Text:
    d = report.design
    a, b = report.results[pinned], report.results[active]
    labels = ("Metric", f"Pinned #{pinned + 1}", f"Active #{active + 1}", "Δ active − pin")
    lines = [Text(f"{labels[0]:<19}{labels[1]:>16}{labels[2]:>16}{labels[3]:>16}", style=MINT)]

    def row(label, x, y, fmt=".4f"):
        delta = "—" if x is None or y is None else format(y - x, "+" + fmt)
        x = "—" if x is None else format(x, fmt)
        y = "—" if y is None else format(y, fmt)
        lines.append(Text.assemble(f"{label:<19}{x:>16}", (f"{y:>16}", MINT), f"{delta:>16}"))

    for i, (x, y) in enumerate(zip(a.network, b.network, strict=True), 1):
        row(f"R{i} (Ω)", x, y, ".8g")
    row("Current (µA)", a.current * 1e6, b.current * 1e6)
    row("Total power (mW)", sum(a.power) * 1e3, sum(b.power) * 1e3)
    for i, (x, y) in enumerate(zip(a.power, b.power, strict=True), 1):
        row(f"P{i} (µW)", x * 1e6, y * 1e6)
    lines.append(Text("Voltages (V)   ·   Δ uses unrounded values", style=MUTED))
    for pin, x, y in zip(("UVLO", "OVP"), d.errors(a), d.errors(b), strict=True):
        row(f"{pin} error", x, y)
    row("Recovery margin", a.margin, b.margin)
    for key in THRESHOLDS:
        first, second = getattr(a, key), getattr(b, key)
        label = key.replace("_", " ").upper()
        for kind, attr in (("min", "low"), ("typ", "typ"), ("max", "high")):
            row(f"{label} {kind}", getattr(first, attr), getattr(second, attr))
    for label, result in ((labels[1], a), (labels[2], b)):
        lines.append(Text(f"{label}   ·   {len(result.warnings)} warnings", style=MUTED))
        lines.extend(Text("! " + warning, style=GOLD) for warning in result.warnings)
    return Text("\n").join(lines)


class DetailView(ModalScreen[int]):
    BINDINGS = [
        ("escape", "close", "Close"),
        ("left", "step(-1)", "Previous"),
        ("right", "step(1)", "Next"),
    ]

    def __init__(self, report: Report, active: int, pinned: int | None = None):
        super().__init__()
        self.report = report
        self.active_row = active
        self.pinned = pinned
        self.shortcut = "f7" if pinned is None else "f8"

    def compose(self):
        with Vertical(id="detail_panel"):
            yield Static(id="detail_title", classes="section", markup=False)
            with VerticalScroll():
                yield Static(id="detail", markup=False)
            yield Static(
                f"← →  Candidate    ↑ ↓  Scroll    {self.shortcut.upper()} / Esc  Close",
                id="detail_keys",
            )

    def on_mount(self):
        self.query_one(VerticalScroll).focus()
        self.refresh_detail()

    def on_resize(self):
        self.call_after_refresh(self.refresh_detail)

    def refresh_detail(self):
        row, d = self.active_row, self.report.design
        if self.pinned is None:
            title = "TRIP INTERVALS"
            content = plot(
                d, self.report.results[row], self.query_one("#detail_panel").content_size.width - 2
            )
        else:
            title = "COMPARISON"
            content = comparison(self.report, self.pinned, row)
        self.query_one("#detail_title", Static).update(
            f"{title}   /   {d.profile.name}   /   #{row + 1}   ·   UV {d.uvlo_edge}   OV {d.ovp_edge}"
        )
        self.query_one("#detail", Static).update(content)

    def action_step(self, delta):
        self.active_row = min(max(0, self.active_row + delta), len(self.report.results) - 1)
        self.refresh_detail()

    def on_key(self, event):
        if event.key == self.shortcut:
            event.stop()
            self.action_close()

    def action_close(self):
        self.dismiss(self.active_row)
