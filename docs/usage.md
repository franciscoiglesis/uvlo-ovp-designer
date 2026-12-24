# Using UVLO/OVP Designer

Run `uvlo-ovp` in a UTF-8 terminal of at least 80 columns and 24 lines. The first search uses MX26631DL with UVLO falling at 8.5 V and OVP rising at 35 V. The 36 V input sets the operating point for divider current, power and pin checks.

## Keyboard

| Key | Action |
|---|---|
| Tab / Shift+Tab | Move between controls and scrollable panels |
| Esc | Cancel a calculation, close a dialog, leave Help or Devices, or focus the navigation tabs |
| ← / → | Switch tabs with navigation focused or change candidates in the plot and comparison |
| Enter / Space | Activate a button, select a value or expand limits |
| F1 | Toggle help |
| F2, then ↑ / ↓ | Browse results and update the schematic |
| Space in results | Pin the current candidate, replace the pin or unpin the same row |
| F3 / F4 | Open / save design inputs, or import / export a profile in Devices |
| F5 | Calculate with the current inputs |
| F6 | Export all results to a new .json or .csv file |
| F7 | Toggle the voltage plot |
| F8 | Open or close comparison of the pinned and active rows |
| Ctrl+Q | Exit |

Focus a scrollable panel and use the arrow keys to inspect additional values or warnings. Use horizontal scrolling for wide tables. Relative paths start in the current working directory. File operations refuse to overwrite existing files.

## Workflow

1. **Devices** previews a read-only catalog entry. Check the pin mapping, reference node, ratings and [model assumptions](devices.md). Select **Apply** to activate the displayed profile or **Default** to restore MX26631DL. Switching devices preserves your resistor and voltage inputs. Review them against the new operating range.
2. **Design** lets you choose rising or falling independently for each target. UV falling and OV rising describe shutdown. UV rising and OV falling describe recovery. Selecting both rising or both falling follows one direction of voltage change. The asterisks mark the selected events.
3. **Optimize** searches E24, E96 or E192. Leave free resistors blank. Fix up to two parts, even outside the series. Expand **Limits & results** for current, resistance range, trip bounds and result count. A trip limit applies to the entire selected interval. Clear any previous bounds that need unavailable or estimated endpoints.
4. **Ideal** takes a nominal current or one fixed resistor. It solves unloaded ratios and reports actual modeled errors including typical pin bias.
5. **Evaluate** takes three resistances and reports all four intervals. The chosen edges determine the highlighted events and result columns. No targets are required.

For TPS3700/01, enter the monitored voltage as VMON. VDD is optional. Without VDD, the application warns that supply limits remain unchecked.

### Inspect and compare

The optimizer ranks candidates by the sum of absolute typical voltage errors. Ties favor lower nominal current, then lower R1, R2 and R3. A `!` flags warnings. A dash marks missing or inapplicable values.

In **F7**, each event has its own min–max bar and typical marker. A combined marker means the target and typical share a terminal cell. Read the numerical table for the actual difference. Recovery margin equals minimum OV falling minus maximum UV rising. A nonpositive margin means the modeled intervals leave no common recovery window.

In **F8**, differences equal the active result minus the pinned result, calculated before rounding. Use ← and → to change the active row and ↑ and ↓ to scroll. Editing inputs or starting another search clears the pin. Pinning never changes ranking or exports.

### Custom profiles

Select **Copy & edit** in Devices. Give the profile a distinct name or revision, then enter four reference bands in volts and two signed current bands in µA. Positive current flows into the pin. Typical values are required. Leave unknown extrema blank. Review any estimates copied from a catalog entry before treating them as user specifications. Custom profiles require an independent check of device ratings, protection requirements and input current conditions.

**F3** imports a profile for review. **F4** saves the displayed profile. **Apply** activates it in the session. Saved designs embed the electrical values needed for future calculations.

## Command line

Run `uvlo-ovp --help` or append `--help` to a subcommand. Run the file examples from the source tree in a directory without conflicting output filenames.

```sh
uvlo-ovp devices --device ltc4365
uvlo-ovp devices --json
uvlo-ovp design --series E192 --fix r1=1M --i-min 29uA --i-max 30uA --top 5
uvlo-ovp design --fix r1=412k --fix r3=16k5 --save rail.json
uvlo-ovp open rail.json --json
uvlo-ovp ideal --fix r2=47k --uvlo 8.5 --ovp 35
uvlo-ovp evaluate --device tps26600 --uvlo-edge rising --vin 24 --r1 715k --r2 20k --r3 30k1
uvlo-ovp open examples/design.json --output results.csv
```

| Option | Meaning and default |
|---|---|
| `--device` or `--profile` | Case-insensitive catalog ID (mx26631dl) or a profile JSON path |
| `--uvlo-edge`, `--ovp-edge` | Each accepts rising or falling. Defaults are falling and rising respectively |
| `--uvlo`, `--ovp` | Typical targets in volts, 8.5 and 35 |
| `--vin`, `--vdd` | Divider input in volts, 36. Independent monitor supply in volts, omitted |
| `--tolerance` | Common independent resistor tolerance in percent, 1 |
| `--series`, `--r-min`, `--r-max` | E96, from 1 kΩ to 5 MΩ inclusive for free components |
| `--fix` | One resistor per argument, e.g. `--fix r3=39k2` |
| `--current` | Unloaded divider current for Ideal, in µA |
| `--i-min`, `--i-max` | Nominal divider current bounds, 20 and 200 µA. Zero disables that bound |
| `--uvlo-min`, `--uvlo-max` | Required lower and upper limits of the selected UVLO interval in volts |
| `--ovp-min`, `--ovp-max` | Required lower and upper limits of the selected OVP interval in volts |
| `--no-reverse` | Disable the reverse-polarity R1 check. Independent voltage-based advice remains active |
| `--top` | Maximum matches, 20 |

Use decimal points. Resistances accept ohms, `0R1`, `4k7`, `4.7k`, `39k2`, `1M` or `1.5M`. Uppercase M means mega. Lowercase m is rejected for resistances. Currents accept plain microamps or explicit `uA`, `µA`, `mA` or `A`.

The CLI prints the first candidate's detailed report. `--json` prints all results to stdout. `--output` chooses a format by extension. `--save` writes design inputs. Exit codes are 0 for success, 1 for no matches, 2 for invalid input or file errors and 130 for an interrupted calculation.

## Data files

[Design JSON](../examples/design.json) uses SI units. For example, 1% tolerance is `0.01` and 50 µA is `0.00005`. The three `fixed` entries are R1, R2 and R3 in ohms, with `null` for free parts. Omitted edges default to UVLO falling and OVP rising. A profile stores name, revision, source and six ranges, each with `low`, `typ` and `high` fields in V or A.

The `devices --json` command returns catalog entries. Calculation JSON is a one-element array with `name`, `design` and ranked `results`, plus `device` metadata. The design records `uvlo_edge`, `ovp_edge` and optional `vdd`. CSV contains one row per candidate and includes source, edges, provenance, intervals, margin, current, power and warnings. Spreadsheet-sensitive labels are escaped. No matches produce an empty JSON results list or a CSV row with status `no matches`.

Redirected output and exported files use UTF-8. Run one `design` or `open` invocation for each independent network. Use `--save` to create a file that `open` can read.
