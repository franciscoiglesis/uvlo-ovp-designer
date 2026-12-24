"""Interactive workspace for network design and analysis."""

from importlib.metadata import version

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Checkbox, DataTable, Footer, Input, Select, Static, Tab, Tabs
from textual.worker import get_current_worker

from .. import storage
from ..models import Design
from ..presentation import NO_MATCH, candidate, headings
from ..profiles import DEFAULT, device_for
from ..search import Cancelled, compute
from .analysis import analysis, circuit
from .details import DetailView
from .panels import Devices, FileDialog, Parameters

HELP = """[b]Design[/b]  Optimize ranks commercial parts. Ideal solves unloaded ratios using
one fixed resistor or a current, then evaluates the network including pin bias.
[b]Evaluate[/b]  Enter three resistors to inspect an existing network.
[b]Devices[/b]  Select a model and Apply. Copy & edit creates a custom profile.
F3 and F4 import and export profiles here. Default restores MX26631DL.

[b]Keyboard[/b]  Tab / Shift+Tab move focus. Esc focuses tabs or cancels a search.
F2 focuses results. F3 opens a design. F4 saves inputs. F5 calculates.
F6 exports CSV or JSON. F7 plots all intervals on a common voltage axis.
Space pins a result. Select another and press F8 to compare. Press Space
on the pinned row to unpin. In detail views use ← → to change candidates,
↑ ↓ to scroll and Esc to return. Ctrl+Q exits.

[b]Inputs[/b]  Use V, µA, percent and Ω (4.7k, 39k2 or 1M). Leave free parts blank.
Current bounds use the divider input. Zero disables a current bound.
Each trip bound applies to the selected edge (*) over its modeled interval.
The score sums absolute typical errors in volts. Check all four intervals.

[b]Model[/b]  Input ─ R1 ─ UV ─ R2 ─ OV ─ R3 ─ reference
Check pin names and resistor mapping under Devices. V12 is the MX26631DL
datasheet revision. Window monitors use VMON for the divider and a separate VDD.
Recovery spans maximum UV rising to minimum OV falling. A dash marks missing data.
Verify estimated intervals, device ratings and the physical circuit before use.

UVLO/OVP Designer · Apache License 2.0 · github.com/franciscoiglesis/uvlo-ovp-designer"""


class Designer(App):
    TITLE = "UVLO/OVP Designer"
    CSS_PATH = "styles.tcss"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        ("f1", "help", "Help"),
        ("f2", "results", "Rows"),
        ("f3", "open", "Open"),
        ("f4", "save", "Save"),
        ("f5", "calculate", "Run"),
        ("f6", "export", "Export"),
        ("f7", "plot", "Plot"),
        ("f8", "compare", "Compare"),
        Binding("space", "pin", "Pin", show=False),
        Binding("escape", "cancel", "Cancel", show=False),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]

    def __init__(self):
        super().__init__()
        self.profile = DEFAULT
        self.report = None
        self.pinned = None
        self.calculation = None
        self.last_mode = "design"

    def compose(self) -> ComposeResult:
        with Horizontal(id="brand"):
            yield Static("━●━●━  UVLO/OVP Designer", id="logo")
            yield Static(id="device", markup=False)
            yield Static(f"v{version('uvlo-ovp-designer')}", id="version")
        yield Tabs(
            *(Tab(label, id=label.lower()) for label in ("Design", "Evaluate", "Devices", "Help")),
            id="nav",
        )
        with Horizontal(id="workspace"):
            yield Parameters(id="parameters")
            with Vertical(id="output"):
                with VerticalScroll(id="inspection"):
                    yield Static("NETWORK", id="headline", classes="section", markup=False)
                    yield Static(id="circuit", markup=False)
                    yield Static(id="analysis", markup=False)
                yield Static("CANDIDATES", id="table_title", classes="section")
                yield DataTable(id="results", cursor_type="row", zebra_stripes=True)
        with VerticalScroll(id="help_view"):
            yield Static(HELP)
        yield Devices(id="devices_view")
        yield Static(id="status", markup=False)
        yield Footer(show_command_palette=False, compact=True)

    def on_mount(self):
        self.editor = self.query_one(Devices)
        self.form = self.query_one(Parameters)
        self.table = self.query_one(DataTable)
        self.nav = self.query_one(Tabs)
        self.form.load(Design(DEFAULT))
        self.update_device()
        self.show_workspace()
        self.query_one("#uvlo").focus()
        self.call_after_refresh(self.action_calculate)

    def on_resize(self, event):
        self.set_class(event.size.width < 123, "narrow")
        self.set_class(event.size.height < 32, "short")
        if hasattr(self, "table") and not isinstance(self.screen, (DetailView, FileDialog)):
            if self.report and self.report.results:
                self.inspect_row(self.table.cursor_row)
            else:
                self.query_one("#circuit", Static).update(
                    circuit(None, self.has_class("narrow"), self.profile)
                )

    def status(self, message, *, error=False):
        widget = self.query_one("#status", Static)
        widget.set_class(error, "problem")
        widget.update(message)

    def update_device(self):
        p = self.profile
        model = device_for(p)
        label = p.name
        if not model:
            label += " · Custom"
        elif model.estimated_limits:
            label += " · Estimated intervals"
        elif model.estimated_typical:
            label += " · Estimated typical bias"
        self.query_one("#device", Static).update(label)
        self.form.set_profile(p)

    def mode(self):
        if self.nav.active == "design":
            return self.query_one("#method", Select).value
        return self.nav.active

    def show_workspace(self):
        mode = self.mode()
        workspace = mode not in ("help", "devices")
        self.query_one("#workspace").display = workspace
        self.query_one("#help_view").display = mode == "help"
        self.query_one("#devices_view").display = mode == "devices"
        if not workspace:
            self.stop_search()
        if workspace:
            if self.nav.active != self.last_mode:
                self.reset()
            self.last_mode = self.nav.active
            self.form.show_mode(mode)
            self.status("F5  Calculate   ·   F2  Browse candidates   ·   Esc  Cancel")
        elif mode == "help":
            self.status("Esc  Return to workspace")
            self.query_one("#help_view").focus()
        else:
            self.status("Select a model and Apply   ·   Copy & edit for a custom profile")
            self.query_one("#model").focus()

    def on_tabs_tab_activated(self):
        self.show_workspace()

    @on(Select.Changed)
    @on(Input.Changed)
    @on(Checkbox.Changed)
    def form_changed(self, event):
        if not hasattr(self, "form") or self.form not in event.control.ancestors:
            return
        if event.control.id in (
            "uvlo_edge",
            "ovp_edge",
            "uvlo_min",
            "uvlo_max",
            "ovp_min",
            "ovp_max",
        ):
            self.form.update_bounds(self.profile)
        if event.control.id == "method":
            self.show_workspace()
        self.reset()

    def reset(self):
        self.stop_search()
        self.report = None
        self.pinned = None
        self.table.clear(columns=True)
        self.query_one("#table_title", Static).update("CANDIDATES")
        self.query_one("#headline", Static).update("SHARED DIVIDER")
        self.query_one("#circuit", Static).update(
            circuit(None, self.has_class("narrow"), self.profile)
        )
        self.query_one("#analysis", Static).update(
            "F5  Calculate to inspect trip intervals,\n    divider current and dissipation."
        )
        self.status("Ready   ·   F5  Calculate   ·   F1  Help")

    def stop_search(self):
        if self.calculation is not None:
            self.calculation.cancel()
            self.calculation = None

    def action_help(self):
        self.nav.active = self.last_mode if self.mode() == "help" else "help"

    def action_cancel(self):
        if self.calculation:
            self.stop_search()
            self.status("Calculation cancelled.")
        elif self.mode() in ("help", "devices"):
            self.nav.active = self.last_mode
        else:
            self.nav.focus()

    def action_results(self):
        if self.report and self.report.results:
            self.nav.active = self.last_mode
            self.table.focus()

    @on(Button.Pressed, "#calculate")
    def action_calculate(self):
        mode = self.mode()
        if mode in ("devices", "help"):
            return
        self.reset()
        try:
            d = self.form.read(mode, self.profile)
        except (ValueError, OSError) as exc:
            self.status(str(exc), error=True)
            return
        self.status("Calculating…   ·   Esc  Cancel")
        self.calculation = self.calculate(d)

    @work(thread=True, exclusive=True)
    def calculate(self, design):
        worker = get_current_worker()
        previous = -1

        def progress(fraction):
            nonlocal previous
            current = int(100 * fraction)
            if current != previous and not worker.is_cancelled:
                previous = current
                self.call_from_thread(self.show_progress, worker, current)

        try:
            report = compute(design, progress=progress, cancelled=lambda: worker.is_cancelled)
        except Cancelled:
            return
        except (ValueError, OSError) as exc:
            self.call_from_thread(self.complete, worker, None, str(exc))
        else:
            self.call_from_thread(self.complete, worker, report, None)

    def show_progress(self, worker, percent):
        if worker is self.calculation:
            self.status(f"Calculating   {percent:3}%   ·   Esc  Cancel")

    def complete(self, worker, report, error):
        if worker is not self.calculation:
            return
        self.calculation = None
        if error:
            self.status(error, error=True)
            return
        self.report = report
        self.table.add_columns(*headings(report.design))
        for index, result in enumerate(report.results, 1):
            self.table.add_row(*candidate(index, report.design, result))
        self.table_label()
        if not report.results:
            self.query_one("#analysis", Static).update(NO_MATCH)
            self.status("No matches. Review the limits.", error=True)
            return
        self.inspect_row(0)
        self.table.focus()
        self.status(
            "↑ ↓  Browse   ·   Space  Pin   ·   F7  Plot   ·   F8  Compare"
            if report.design.mode == "design"
            else "F7  Plot intervals   ·   F6  Export   ·   F4  Save design"
        )

    def table_label(self):
        label = f"CANDIDATES   /   {len(self.report.results)}"
        if self.pinned is not None:
            label += f"   ·   Pin #{self.pinned + 1}"
        if any(result.warnings for result in self.report.results):
            label += "   ·   ! Warnings"
        self.query_one("#table_title", Static).update(label)

    def action_pin(self):
        if (
            self.focused is self.table
            and self.report
            and self.report.design.mode == "design"
            and self.report.results
        ):
            row = self.table.cursor_row
            self.pinned = None if self.pinned == row else row
            self.table_label()
            self.status(
                "Pin cleared."
                if self.pinned is None
                else "Select another candidate and press F8 to compare."
            )

    def action_plot(self):
        self.show_details(None)

    def action_compare(self):
        if self.pinned is None:
            self.status("Focus the results with F2 and press Space to pin a candidate.", error=True)
            return
        self.show_details(self.pinned)

    def show_details(self, pinned):
        if self.mode() in ("devices", "help") or not self.report or not self.report.results:
            self.status("Calculate a network in Design or Evaluate first.", error=True)
            return

        def select(row):
            self.table.move_cursor(row=row)
            self.table.focus()
            self.inspect_row(row)

        self.push_screen(DetailView(self.report, self.table.cursor_row, pinned), select)

    def on_data_table_row_highlighted(self, event):
        self.inspect_row(event.cursor_row)

    def inspect_row(self, row):
        report = self.report
        if report is None or not 0 <= row < len(report.results):
            return
        index, r = row + 1, report.results[row]
        compact = self.has_class("narrow")
        text = analysis(report.design, r, compact)
        self.query_one("#headline", Static).update(
            f"{report.name.upper()}    /    {index:02d} OF {len(report.results):02d}    ·    {report.design.series if report.design.mode == 'design' else report.design.mode.upper()}"
        )
        self.query_one("#circuit", Static).update(circuit(r, compact, self.profile))
        self.query_one("#analysis", Static).update(text)
        if r.warnings:
            self.query_one("#headline", Static).update(
                f"{report.name.upper()}   /   {index:02d}   ·   ! {len(r.warnings)} warnings below"
            )

    def dialog(self, title, hint, operation):
        self.stop_search()

        def apply(path):
            if path is None:
                return
            try:
                path = path.expanduser()
            except RuntimeError:
                self.status(
                    "Unknown home directory. Enter a relative or absolute path.", error=True
                )
                return
            try:
                operation(path)
                self.status(f"{title}  ·  {path}")
            except (ValueError, OSError) as exc:
                self.status(str(exc), error=True)

        self.push_screen(FileDialog(title, hint), apply)

    def load(self, path):
        d = storage.load_design(path)
        self.profile = d.profile
        self.editor.load(d.profile)
        self.form.load(d)
        self.update_device()
        self.nav.active = "design" if d.mode == "ideal" else d.mode
        self.reset()
        self.call_after_refresh(self.focus_inputs)

    @on(Button.Pressed, "#apply_profile")
    @on(Button.Pressed, "#restore_profile")
    def apply_profile(self, event):
        try:
            self.profile = DEFAULT if event.button.id == "restore_profile" else self.editor.read()
        except ValueError as exc:
            self.status(str(exc), error=True)
            return
        self.editor.load(self.profile)
        self.update_device()
        self.reset()
        self.nav.active = self.last_mode
        self.call_after_refresh(self.focus_inputs)

    def focus_inputs(self):
        self.query_one("#r1" if self.mode() == "evaluate" else "#uvlo").focus()

    @on(Button.Pressed, "#open_profile")
    def action_open(self):
        if self.mode() == "devices":
            self.dialog(
                "Load profile for review",
                "profile.json",
                lambda path: self.editor.load(storage.load_profile(path)),
            )
            return
        self.dialog("Open design", "design.json", self.load)

    @on(Button.Pressed, "#save_profile")
    def action_save(self):
        if self.mode() == "devices":
            self.dialog(
                "Save profile", "profile.json", lambda path: storage.save(path, self.editor.read())
            )
            return
        if self.mode() == "help":
            self.status("Save a single design from Design or Evaluate.")
            return
        self.dialog(
            "Save design",
            "design.json",
            lambda path: storage.save(path, self.form.read(self.mode(), self.profile)),
        )

    def action_export(self):
        if not self.report:
            self.status("Calculate first, then export results.", error=True)
            return
        self.dialog(
            "Export results",
            "results.csv or results.json",
            lambda path: storage.export(path, self.report),
        )
