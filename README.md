# UVLO/OVP Designer

[![CI](https://github.com/franciscoiglesis/uvlo-ovp-designer/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/franciscoiglesis/uvlo-ovp-designer/actions/workflows/ci.yml)
[**Download v1.0.0**](https://github.com/franciscoiglesis/uvlo-ovp-designer/releases/tag/v1.0.0) · Python 3.11+ · Linux, macOS and Windows · [Apache-2.0](LICENSE)

Find three standard resistors for **undervoltage lockout (UVLO)** and **overvoltage protection (OVP)**. Set your shutdown or recovery voltages, compare E24, E96 or E192 dividers, and see how tolerance and input currents affect each switching point.

The interactive terminal and command line share the same solver. All calculations and [18 device profiles](docs/devices.md) work offline.

![The second E96 divider is selected in the terminal. The schematic shows 412 kΩ, 48.7 kΩ and 16.9 kΩ, with trip intervals and power beside the inputs.](docs/workspace.png)

## Install

With [pipx](https://pipx.pypa.io/) and Git installed, run the following commands in a UTF-8 terminal.

```sh
pipx install "git+https://github.com/franciscoiglesis/uvlo-ovp-designer.git@v1.0.0"
uvlo-ovp
```

**Without Git**, download the [wheel](https://github.com/franciscoiglesis/uvlo-ovp-designer/releases/download/v1.0.0/uvlo_ovp_designer-1.0.0-py3-none-any.whl) and run `pipx install ./uvlo_ovp_designer-1.0.0-py3-none-any.whl` in the download directory. For pip, activate a virtual environment and use `python -m pip install ./uvlo_ovp_designer-1.0.0-py3-none-any.whl`.

The [release](https://github.com/franciscoiglesis/uvlo-ovp-designer/releases/tag/v1.0.0) also provides a source distribution and `SHA256SUMS`. Run `uvlo-ovp --version` to check the installation.

## Try a design

Suppose a rail should shut down near **8.5 V falling** and **35 V rising**. The default MX26631DL search uses 1% E96 resistors and calculates divider current at 36 V. The first two candidates nearly tie on typical trip error.

| R1 / R2 / R3 | UVLO falling, typical | OVP rising, typical | OVP rising, maximum | Current at 36 V |
|---|---:|---:|---:|---:|
| 1.37 MΩ / 162 kΩ / 56.2 kΩ | 8.516 V | 34.760 V | 39.808 V | 22.67 µA |
| 412 kΩ / 48.7 kΩ / 16.9 kΩ | 8.518 V | 34.760 V | 37.760 V | 75.38 µA |

If the rail must disconnect by **38 V**, the first divider misses that limit. The second draws more current but stays within the modeled ceiling. Use a limit to screen the entire interval, including reference variation, independent resistor tolerances and current at both pins.

```sh
uvlo-ovp design --uvlo 8.5 --ovp 35 --ovp-max 38 --top 3
```

### In the terminal

1. Start `uvlo-ovp` in an 80 × 24 or larger terminal. The initial search runs automatically.
2. Press **F2**, **Space**, **↓**, then **F8** to compare the two rows above. **Esc** returns to the workspace.
3. Press **F7** to plot all four events. For the second divider the common recovery window extends from 10.005 V to 29.629 V.
4. In **Design**, expand **Limits & results**, enter `38` for **OVP max (V)** and press **F5**. Use **F4** to save the inputs or **F6** to export the results.

![Voltage plot of the second divider with four min–max intervals, typical points, targets and a 19.624 V recovery margin.](docs/plot.png)

Press **F1** for help, **F3** to reopen a design and **Ctrl+Q** to quit. Use **Tab** to move between controls and **Esc** to focus the navigation tabs.

## Check the wiring

The solver models one shared divider with two comparator inputs. R1 always connects to the monitored voltage. The lower end connects to the device reference.

```text
Input ── R1 ──●── R2 ──●── R3 ── Reference
              │        │
             UV       OV
```

Choose **Devices** to inspect the pin names, datasheet revision and operating limits before applying a profile. The catalog includes the MX26631DL, TI TPS266xx and TPS259xx eFuses, TPS3700/01 window monitors and Analog Devices LTC4365/67/68 controllers. See [exact variants and assumptions](docs/devices.md). Use **Copy & edit** for a custom device with the same topology.

- On the MX26631DL, **V12** identifies the [datasheet revision](docs/electrical-model.md#mx26631dl-comparator-data).
- On the LTC controllers, the application's R1, R2 and R3 correspond to datasheet R3, R2 and R1.
- On the TPS3700/01, enter the monitored voltage separately from the monitor supply.

## Command line

```sh
uvlo-ovp devices --device tps26630
uvlo-ovp ideal --uvlo 8.5 --ovp 35 --vin 36 --current 50uA
uvlo-ovp evaluate --r1 412k --r2 48k7 --r3 16k9
uvlo-ovp design --device tps26600 --vin 32 --uvlo 18 --uvlo-edge rising --ovp 30 --top 3
uvlo-ovp design --ovp-max 38 --top 3 --save rail.json --output results.csv
uvlo-ovp open rail.json --json
```

**Ideal** solves the unloaded ratios and reports the shift from typical input bias. **Evaluate** checks three known resistors. **Design** ranks standard values and accepts up to two fixed parts. Use `--json` for scripts or `--help` for options. Saved inputs and exported reports are separate files. Existing files are never overwritten.

## Engineering limits

A `!` marks a result with warnings. Some profiles rely on derived thresholds or estimated input currents. Check the [electrical model](docs/electrical-model.md) and the exact device datasheet before selecting components. The model is static and excludes transients, startup sequencing and thermal behavior. Verify component ratings and test the physical circuit.

## Documentation

[Usage and file formats](docs/usage.md) · [Example design](examples/design.json) · [Architecture and search](docs/architecture.md) · [Development and tests](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Released under the [Apache License, Version 2.0](LICENSE).
