"""Form widgets and file dialog."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Collapsible, Input, Select, Static

from ..models import Band, Design, Profile
from ..presentation import device_details, inputs, scaled_number
from ..profiles import CATALOG, DEFAULT, PARAMETERS, checked, device_for
from ..resistors import SERIES
from ..search import unavailable_limits

LIMITS = {
    "r_min": "Min R (Ω)",
    "r_max": "Max R (Ω)",
    "i_min": "Min I (µA)",
    "i_max": "Max I (µA)",
    "uvlo_min": "UVLO min (V)",
    "uvlo_max": "UVLO max (V)",
    "ovp_min": "OVP min (V)",
    "ovp_max": "OVP max (V)",
    "top": "Results",
}


def field(key, label, value="", hint=""):
    return Horizontal(
        Static(label, classes="caption"),
        Input(value, id=key, placeholder=hint, compact=True),
        classes="field",
    )


def choice(key, label, options, value):
    return Horizontal(
        Static(label, classes="caption"),
        Select(options, id=key, value=value, compact=True, allow_blank=False),
        classes="field",
    )


def string(value, exponent=0):
    if value is None:
        return ""
    if exponent:
        return format(Decimal(str(value)).scaleb(exponent).normalize(), "f")
    return str(value)


class Parameters(VerticalScroll):
    def compose(self) -> ComposeResult:
        yield Static("DESIGN INPUTS", id="form_title", classes="section")
        yield choice("method", "Method", [("Optimize", "design"), ("Ideal", "ideal")], "design")
        edges = [("↓ Falling", "falling"), ("↑ Rising", "rising")]
        yield choice("uvlo_edge", "UVLO edge", edges, "falling")
        yield field("uvlo", "UVLO (V)", "8.5")
        yield choice("ovp_edge", "OVP edge", edges, "rising")
        yield field("ovp", "OVP (V)", "35")
        yield field("vin", "Input (V)", "36")
        yield field("vdd", "VDD (V)", "", "Optional")
        yield field("tolerance", "Tolerance (%)", "1")
        yield choice("series", "Series", [(s, s) for s in SERIES], "E96")
        yield field("current", "Ideal I (µA)", "", "or fix one R")
        yield Static("RESISTORS", id="res_label", classes="section")
        for key in ("r1", "r2", "r3"):
            yield field(key, key.upper() + " (Ω)", "", "Auto")
        yield Checkbox("Reverse polarity", value=True, id="reverse", compact=True)
        with Collapsible(title="Limits & results", id="limits"):
            yield Static(id="limit_note", markup=False)
            for key, label in LIMITS.items():
                yield field(key, label, "", "Off")
        yield Button("Calculate   F5", id="calculate", variant="primary")
        yield Static("Use 39k2, 4.7k or 1M.\nLeave free resistors blank.", id="hint")

    def show_mode(self, mode):
        for key in ("uvlo", "ovp"):
            self.query_one("#" + key).parent.display = mode in ("design", "ideal")
        self.query_one("#method").parent.display = mode in ("design", "ideal")
        self.query_one("#current").parent.display = mode == "ideal"
        self.query_one("#series").parent.display = mode == "design"
        self.query_one("#limits").display = mode == "design"
        self.query_one("#form_title", Static).update(mode.upper() + " INPUTS")
        self.query_one("#res_label", Static).update(
            "MEASURED VALUES" if mode == "evaluate" else "FIXED RESISTORS"
        )
        self.query_one("#hint", Static).update(
            {
                "ideal": "Enter a current or fix one resistor.",
                "evaluate": "Enter all three resistors.",
                "design": "Use 39k2, 4.7k or 1M.\nLeave free resistors blank.",
            }[mode]
        )
        for key in ("r1", "r2", "r3"):
            self.query_one("#" + key, Input).placeholder = (
                "Required" if mode == "evaluate" else "Auto"
            )

    def set_profile(self, profile):
        device = device_for(profile)
        monitor = bool(device and device.separate_supply)
        self.query_one("#vdd").parent.display = monitor
        self.query_one("#vin").parent.query_one(Static).update(
            "VMON (V)" if monitor else "Input (V)"
        )
        self.query_one("#reverse").display = bool(
            device and (device.reverse_r1 or device.recommended_r1)
        )
        self.update_bounds(profile)

    def update_bounds(self, profile):
        design = Design(
            profile,
            uvlo_edge=self.query_one("#uvlo_edge", Select).value,
            ovp_edge=self.query_one("#ovp_edge", Select).value,
        )
        issues = unavailable_limits(design)
        for key in ("uvlo_min", "uvlo_max", "ovp_min", "ovp_max"):
            widget = self.query_one("#" + key, Input)
            # Keep any previous limit editable until the user clears it.
            widget.disabled = key in issues and not widget.value
            widget.placeholder = "Unavailable" if key in issues else "Off"
        note = self.query_one("#limit_note", Static)
        note.display = bool(issues)
        note.update("Estimated or missing limits. Clear affected trip bounds.")

    def load(self, d: Design):
        self.query_one("#uvlo_edge", Select).value = d.uvlo_edge
        self.query_one("#ovp_edge", Select).value = d.ovp_edge
        self.query_one("#method", Select).value = "ideal" if d.mode == "ideal" else "design"
        self.query_one("#series", Select).value = d.series
        self.query_one("#reverse", Checkbox).value = d.reverse
        units = {"i_min": 6, "i_max": 6, "current": 6, "tolerance": 2}
        for key in ("uvlo", "ovp", "vin", "vdd", "tolerance", "current", *LIMITS):
            self.query_one("#" + key, Input).value = string(getattr(d, key), units.get(key, 0))
        for index, resistance in enumerate(d.fixed, 1):
            self.query_one(f"#r{index}", Input).value = string(resistance)

    def value(self, key):
        return self.query_one("#" + key, Input).value.strip()

    def read(self, mode, profile):
        keys = ["vin", "tolerance"]
        if mode in ("design", "ideal"):
            keys += ["uvlo", "ovp"]
        if mode == "design":
            keys.extend(LIMITS)
        if mode == "ideal":
            keys.append("current")
        fields = {k: self.value(k) for k in keys}
        for key in ("uvlo_min", "uvlo_max", "ovp_min", "ovp_max", "current"):
            if not fields.get(key):
                fields.pop(key, None)
        if self.query_one("#vdd").parent.display and self.value("vdd"):
            fields["vdd"] = self.value("vdd")
        for key in ("series", "uvlo_edge", "ovp_edge"):
            fields[key] = self.query_one("#" + key, Select).value
        fields["reverse"] = self.query_one("#reverse", Checkbox).value
        fixed = [self.value(k) or None for k in ("r1", "r2", "r3")]
        return inputs(mode, profile, fields, fixed)


class FileDialog(ModalScreen):
    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, title, placeholder):
        super().__init__()
        self.heading = title
        self.placeholder = placeholder

    def compose(self):
        with Vertical(id="dialog"):
            yield Static(self.heading, classes="section")
            yield Input(placeholder=self.placeholder, id="path")
            yield Static("Enter  Confirm     Esc  Cancel")
            with Horizontal():
                yield Button("Confirm", id="confirm", variant="primary", compact=True)
                yield Button("Cancel", id="cancel", compact=True)

    def on_mount(self):
        self.query_one(Input).focus()

    def on_button_pressed(self, event):
        if event.button.id == "cancel":
            self.dismiss()
        else:
            self.on_input_submitted()

    def on_input_submitted(self):
        path = self.query_one(Input).value.strip()
        if path:
            self.dismiss(Path(path))


class Devices(Vertical):
    """Inspect immutable catalog entries or work on an independent copy."""

    def compose(self):
        options = [
            (f"{d.profile.name}   ·   {d.manufacturer}   ·   {d.category}", d.id)
            for d in CATALOG.values()
        ]
        yield choice(
            "model", "Device", [*options, ("Custom profile", "custom")], DEFAULT.name.lower()
        )
        with Horizontal(id="profile_actions"):
            yield Button("Apply", id="apply_profile", variant="primary", compact=True)
            yield Button("Copy & edit", id="duplicate", compact=True)
            yield Button("Default", id="restore_profile", compact=True)
            yield Button("Open F3", id="open_profile", compact=True)
            yield Button("Save F4", id="save_profile", compact=True)
        with VerticalScroll(id="spec_view"):
            yield Static(id="spec", markup=False)
        with VerticalScroll(id="editor"):
            yield Static(
                "CUSTOM PROFILE   /   Enter typical values. Leave unknown limits blank.",
                classes="section",
            )
            for key in ("name", "revision", "source"):
                yield field(key, key.title())
            with Horizontal(classes="field"):
                yield Static("Comparator", classes="caption")
                for heading in ("Min", "Typical", "Max"):
                    yield Static(heading, classes="column")
            for key in PARAMETERS:
                label = key.replace("_", " ").upper() + (" µA" if key.endswith("leak") else " V")
                with Horizontal(classes="field"):
                    yield Static(label, classes="caption")
                    for attr in ("low", "typ", "high"):
                        yield Input(
                            compact=True,
                            id=f"{key}_{attr}",
                            placeholder="Required" if attr == "typ" else "Unknown",
                        )
            yield Static(
                "Positive current enters the pin. Check supply and pin ratings separately."
            )

    def on_mount(self):
        self.load(DEFAULT)

    @on(Select.Changed, "#model")
    def select_device(self, event):
        if event.value == "custom":
            if not self.query_one("#editor").display:
                self.duplicate()
        else:
            self.load(CATALOG[event.value].profile)

    @on(Button.Pressed, "#duplicate")
    def duplicate(self):
        self.load(replace(self.preview, name=self.preview.name + " copy"))
        self.query_one("#name").focus()

    def load(self, profile):
        device = device_for(profile)
        selector = self.query_one("#model", Select)
        with selector.prevent(Select.Changed):
            selector.value = device.id if device else "custom"
        self.query_one("#spec_view").display = device is not None
        self.query_one("#editor").display = device is None
        self.query_one("#duplicate").disabled = device is None
        if device:
            self.preview = profile
            self.query_one("#spec", Static).update(device_details(device))
            self.query_one("#spec_view").scroll_home(animate=False)
            return
        for key in ("name", "revision", "source"):
            self.query_one("#" + key, Input).value = getattr(profile, key)
        for key in PARAMETERS:
            exponent = 6 if key.endswith("leak") else 0
            for attr in ("low", "typ", "high"):
                value = getattr(getattr(profile, key), attr)
                self.query_one(f"#{key}_{attr}", Input).value = string(value, exponent)

    def read(self):
        if not self.query_one("#editor").display:
            return self.preview
        fields = {
            key: self.query_one("#" + key, Input).value.strip()
            for key in ("name", "revision", "source")
        }
        for key in PARAMETERS:
            exponent = -6 if key.endswith("leak") else 0
            values = []
            for attr in ("low", "typ", "high"):
                entry = self.query_one(f"#{key}_{attr}", Input).value.strip()
                try:
                    values.append(
                        scaled_number(entry, exponent, key) if entry or attr == "typ" else None
                    )
                except ValueError as exc:
                    raise ValueError(f"Enter a number for {key.replace('_', ' ')} {attr}.") from exc
            fields[key] = Band(*values)
        return checked(Profile(**fields))
