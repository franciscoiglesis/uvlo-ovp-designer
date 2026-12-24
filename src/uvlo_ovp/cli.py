"""Terminal entry point."""

import argparse
import sys
from dataclasses import asdict
from importlib.metadata import version
from io import TextIOWrapper
from pathlib import Path

from . import storage
from .presentation import device_details, inputs, summary
from .profiles import CATALOG, lookup
from .resistors import SERIES
from .search import compute


def parser():
    root = argparse.ArgumentParser(
        prog="uvlo-ovp",
        description="Design three-resistor UVLO/OVP networks. No arguments opens the TUI.",
    )
    root.add_argument(
        "--version", action="version", version="%(prog)s " + version("uvlo-ovp-designer")
    )
    commands = root.add_subparsers(dest="mode")
    devices = commands.add_parser(
        "devices", help="List supported models and inspect specifications."
    )
    devices.add_argument("--device", help="Show detailed specifications for one device ID.")
    devices.add_argument("--json", action="store_true", help="Print catalog entries as JSON.")
    for mode, help_text in (
        ("design", "Rank standard resistors."),
        ("ideal", "Solve using one fixed component or divider current."),
        ("evaluate", "Evaluate an existing divider."),
        ("open", "Run a saved design."),
    ):
        sub = commands.add_parser(mode, description=help_text, help=help_text)
        if mode == "open":
            sub.add_argument("file", type=Path)
        if mode != "open":
            sub.add_argument("--vin", help="Divider input in V (36). Use VMON for window monitors.")
            sub.add_argument("--vdd", help="Independent monitor supply voltage in V (TPS3700/01).")
            sub.add_argument("--tolerance", help="Resistor tolerance in percent (1).")
            sub.add_argument(
                "--no-reverse",
                dest="reverse",
                action="store_false",
                help="Disable the device reverse-polarity R1 check.",
            )
            choice = sub.add_mutually_exclusive_group()
            choice.add_argument(
                "--device", default="mx26631dl", help="Model ID from devices (mx26631dl)."
            )
            choice.add_argument("--profile", type=Path, help="Custom profile JSON.")
            for pin, edge in (("uvlo", "falling"), ("ovp", "rising")):
                sub.add_argument(
                    f"--{pin}-edge",
                    choices=("rising", "falling"),
                    default=edge,
                    help=f"{pin.upper()} edge ({edge}).",
                )
        if mode in ("design", "ideal"):
            sub.add_argument("--uvlo", help="UVLO target in V (8.5).")
            sub.add_argument("--ovp", help="OVP target in V (35).")
            sub.add_argument(
                "--fix",
                action="append",
                default=[],
                metavar="Rn=VALUE",
                help="Fix a resistor, e.g. r1=1M. Repeat as needed.",
            )
        if mode == "ideal":
            sub.add_argument(
                "--current", help="Divider current in µA, e.g. 50uA. Omit if using --fix."
            )
        if mode == "evaluate":
            for key in ("r1", "r2", "r3"):
                sub.add_argument(
                    "--" + key, required=True, help="Ohms or engineering notation, e.g. 39k2."
                )
        if mode == "design":
            sub.add_argument("--series", choices=SERIES, help="Commercial series (E96).")
            sub.add_argument("--top", help="Number of candidates (20).")
            for edge in ("min", "max"):
                sub.add_argument("--r-" + edge, help=f"Free resistor {edge} in ohms (1k to 5M).")
                sub.add_argument(
                    "--i-" + edge, help=f"Current {edge} in µA (20 to 200, 0 disables)."
                )
                for pin in ("uvlo", "ovp"):
                    sub.add_argument(
                        f"--{pin}-{edge}",
                        help=f"Require {pin.upper()} selected-edge {edge} in V at all corners.",
                    )
        sub.add_argument("--save", type=Path, help="Write inputs to a new .json design file.")
        sub.add_argument("--output", type=Path, help="Export results to a new .csv or .json file.")
        sub.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    return root


def read_design(args):
    if args.mode == "open":
        return storage.load_design(args.file)
    profile = storage.load_profile(args.profile) if args.profile else lookup(args.device).profile
    keys = ("r1", "r2", "r3")
    fixed = [getattr(args, k, None) for k in keys]
    for pair in getattr(args, "fix", []):
        key, _, value = pair.partition("=")
        key = key.lower()
        if key not in keys or not value:
            raise ValueError("Use --fix r1=1M, r2=..., or r3=....")
        idx = keys.index(key)
        if fixed[idx] is not None:
            raise ValueError(f"Provide only one value for {key}.")
        fixed[idx] = value
    skip = {"mode", "file", "save", "output", "json", "fix", "profile", "device", *keys}
    fields = {k: v for k, v in vars(args).items() if k not in skip}
    return inputs(args.mode, profile, fields, fixed)


def show_devices(args):
    devices = [lookup(args.device)] if args.device is not None else list(CATALOG.values())
    if args.json:
        print(
            storage.encode(
                [dict(profile=asdict(d.profile), **storage.metadata(d.profile)) for d in devices]
            ),
            end="",
        )
    elif args.device:
        print(device_details(devices[0]))
    else:
        print(f"{'Model ID':<16} {'Manufacturer':<20} {'Category':<23} Datasheet")
        for d in devices:
            print(f"{d.id:<16} {d.manufacturer:<20} {d.category:<23} {d.profile.revision}")


def main(argv=None):
    # Windows pipes can inherit a legacy code page that cannot represent Ω or arrows.
    if argv is None and isinstance(sys.stdout, TextIOWrapper) and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    args = parser().parse_args(argv)
    if not args.mode:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            print(
                "Interactive terminal required. Use uvlo-ovp --help for commands.", file=sys.stderr
            )
            return 2
        from .tui import Designer

        Designer().run()
        return 0
    try:
        if args.mode == "devices":
            show_devices(args)
            return 0
        report = compute(read_design(args))
        if getattr(args, "save", None):
            storage.save(args.save, report.design)
        if args.output:
            storage.export(args.output, report)
        if args.json:
            print(storage.report_json(report), end="")
        else:
            print(summary(report))
        return 0 if report.results else 1
    except (OSError, ValueError) as exc:
        print(f"uvlo-ovp: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
