"""Local JSON documents and single-design exports."""

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .models import THRESHOLDS, Band, Design, Evaluation, Profile, Report
from .profiles import DEFAULT, PARAMETERS, checked, device_for
from .search import validate


def encode(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def save(path: Path, document: Profile | Design):
    if path.suffix.lower() != ".json":
        raise ValueError("Use a .json file for designs and profiles.")
    if isinstance(document, Design):
        validate(document)
    data = encode(asdict(document))
    with path.open("x", encoding="utf-8") as out:
        out.write(data)


def profile_from(data) -> Profile:
    try:
        fields = dict(data)
        for key in PARAMETERS:
            fields[key] = Band(**fields[key])
        return checked(Profile(**fields))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Invalid profile fields. Check {exc}") from exc


def load_profile(path: Path) -> Profile:
    return profile_from(json.loads(path.read_text(encoding="utf-8-sig")))


def load_design(path: Path) -> Design:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON design object.")
    try:
        if "fixed" in data:
            if not isinstance(data["fixed"], list):
                raise ValueError("Use a three-element fixed resistor array.")
            data["fixed"] = tuple(data["fixed"])
        data["profile"] = profile_from(data["profile"]) if "profile" in data else DEFAULT
        design = Design(**data)
        validate(design)
        return design
    except TypeError as exc:
        raise ValueError(f"Invalid design fields. Check {exc}") from exc


def metadata(profile: Profile) -> dict:
    device = device_for(profile)
    if device is None:
        return dict(
            id="custom",
            manufacturer="",
            category="Custom",
            table="",
            provenance={
                key: "Specified" if getattr(profile, key).complete else "Unavailable"
                for key in PARAMETERS
            },
        )
    data = asdict(device)
    del data["profile"]
    return dict(id=device.id, provenance=device.provenance, **data)


def record(d: Design, r: Evaluation) -> dict:
    row = {f"r{i}_ohm": res for i, res in enumerate(r.network, 1)}
    for key in THRESHOLDS:
        band = getattr(r, key)
        row.update({f"{key}_min_v": band.low, f"{key}_typ_v": band.typ, f"{key}_max_v": band.high})
    row.update(
        total_ohm=sum(r.network),
        recovery_margin_v=r.margin,
        current_a=r.current,
        power_w=sum(r.power),
        p1_w=r.power[0],
        p2_w=r.power[1],
        p3_w=r.power[2],
        uvlo_hysteresis_v=r.uvlo_rise.typ - r.uvlo_fall.typ,
        ovp_hysteresis_v=r.ovp_rise.typ - r.ovp_fall.typ,
        warnings=" ".join(r.warnings),
    )
    if d.mode != "evaluate":
        u, o = d.errors(r)
        row.update(
            uvlo_error_v=u,
            ovp_error_v=o,
            uvlo_error_pct=u / d.uvlo * 100,
            ovp_error_pct=o / d.ovp * 100,
            score_v=abs(u) + abs(o),
        )
    return row


def report_json(report: Report) -> str:
    # Each calculation returns a one-element array for script consumers.
    return encode(
        [
            dict(
                name=report.name,
                design=asdict(report.design),
                device=metadata(report.design.profile),
                results=[record(report.design, x) for x in report.results],
            )
        ]
    )


def csv_rows(report: Report):
    d = report.design
    info = metadata(d.profile)
    base = dict(
        name=report.name,
        mode=d.mode,
        device=d.profile.name,
        device_id=info["id"],
        manufacturer=info["manufacturer"],
        table=info["table"],
        uvlo_edge=d.uvlo_edge,
        ovp_edge=d.ovp_edge,
        **{f"{key}_provenance": value for key, value in info["provenance"].items()},
        revision=d.profile.revision,
        source=d.profile.source,
        vin_v=d.vin,
        vdd_v=d.vdd,
        tolerance=d.tolerance,
    )
    if d.mode != "evaluate":
        base.update(uvlo_target_v=d.uvlo, ovp_target_v=d.ovp)
    for rank, x in enumerate(report.results, 1):
        yield dict(base, rank=rank, status="ok", **record(d, x))
    if not report.results:
        yield dict(base, rank="", status="no matches")


def export(path: Path, report: Report):
    suffix = path.suffix.lower()
    if suffix not in (".json", ".csv"):
        raise ValueError("Choose a .csv or .json results file.")
    with path.open("x", encoding="utf-8", newline="") as target:
        if suffix == ".json":
            target.write(report_json(report))
        else:
            rows = list(csv_rows(report))
            writer = csv.DictWriter(
                target, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
            )
            writer.writeheader()
            for row in rows:
                # Spreadsheet programs may interpret untrusted labels as formulas.
                for key in ("name", "device", "revision", "source"):
                    if row[key].lstrip().startswith(("=", "+", "-", "@")):
                        row[key] = "'" + row[key]
                writer.writerow(row)
