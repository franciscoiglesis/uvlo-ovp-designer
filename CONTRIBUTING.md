# Development

Use Python 3.11 or newer. Create a virtual environment in the checkout.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
uvlo-ovp
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1` in place of the shell activation command.

Run the checks from the repository root.

```sh
ruff check .
ruff format --check .
python -m pytest -q
```

The terminal tests use Textual's headless driver. For layout changes, also try the live terminal at 80×24 and a wide size. Select the second candidate, compare the displayed component values with the row, try a bad input, and verify that recalculation and export still work.

Read the [architecture](docs/architecture.md) and [electrical model](docs/electrical-model.md) before changing search or device data. Include the datasheet revision and page for any new electrical constants. Add a focused test that reproduces each bug before changing the implementation. Update the relevant guide and run the checks above. Maintainers can follow the [release guide](docs/releasing.md) for distribution.
