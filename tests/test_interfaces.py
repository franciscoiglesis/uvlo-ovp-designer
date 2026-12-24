import csv
import json
from dataclasses import replace

import pytest

from uvlo_ovp import storage
from uvlo_ovp.models import Band, Design
from uvlo_ovp.profiles import DEFAULT


def test_design_and_custom_profile_round_trip(tmp_path):
    profile = replace(DEFAULT, name="Bench", uvlo_fall=Band(1.05, 1.1, 1.15))
    design = Design(profile, fixed=(1e6, None, 39200))
    path = tmp_path / "design.json"
    storage.save(path, design)
    assert storage.load_design(path) == design
    with pytest.raises(FileExistsError):
        storage.save(path, Design(DEFAULT))
    assert storage.load_design(path) == design
    source = tmp_path / "profile.json"
    storage.save(source, profile)
    assert storage.load_profile(source) == profile
    assert DEFAULT.uvlo_fall.typ == 1.17
    for bad in (
        {"fixed": [None]},
        {"series": "E0"},
        {"top": 0},
        {"mode": "ideal"},
        {"i_min": None},
        {"r_min": -1},
        {"mode": "evaluate", "fixed": [412000, 47500, 16500], "ovp_max": "bad"},
        {"mode": "ideal", "current": 50e-6, "uvlo_min": -1},
    ):
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            storage.load_design(path)
    data = json.loads(source.read_text())
    data["name"] = DEFAULT.name
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="revision"):
        storage.load_profile(source)


def test_redirected_catalog_uses_utf8():
    import os
    import subprocess
    import sys

    process = subprocess.run(
        [sys.executable, "-m", "uvlo_ovp", "devices", "--json"],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
    )
    assert process.returncode == 0, process.stderr
    assert len(json.loads(process.stdout.decode("utf-8"))) == 18


def test_single_design_exports(tmp_path):
    from uvlo_ovp.cli import main, parser

    assert "batch" not in parser().format_help()
    for ext in ("csv", "json"):
        target = tmp_path / f"results.{ext}"
        assert main(["design", "--series", "E24", "--top", "2", "--output", str(target)]) == 0
        with target.open(encoding="utf8") as source:
            if ext == "csv":
                rows = list(csv.DictReader(source))
                assert [row["name"] for row in rows] == ["Design", "Design"]
                assert rows[0]["revision"] == "V12"
            else:
                data = json.load(source)
                assert len(data) == 1 and len(data[0]["results"]) == 2
                assert data[0]["design"]["profile"]["source"] == DEFAULT.source
                row = data[0]["results"][0]
                assert row["uvlo_error_v"] == pytest.approx(row["uvlo_fall_typ_v"] - 8.5)
                assert row["power_w"] == pytest.approx(sum(row[f"p{i}_w"] for i in range(1, 4)))
        empty = tmp_path / f"empty.{ext}"
        assert main(["design", "--fix", "r1=1k", "--output", str(empty)]) == 1
        with empty.open(encoding="utf8") as source:
            if ext == "csv":
                assert [row["status"] for row in csv.DictReader(source)] == ["no matches"]
            else:
                assert json.load(source)[0]["results"] == []


def test_cli_and_engine_agree(tmp_path, capsys):
    from uvlo_ovp.cli import main

    path = tmp_path / "sample.json"
    assert (
        main(
            [
                "design",
                "--fix",
                "r1=1M",
                "--i-min",
                "29uA",
                "--i-max",
                "30uA",
                "--top",
                "1",
                "--save",
                str(path),
                "--json",
            ]
        )
        == 0
    )
    raw = capsys.readouterr().out
    assert raw.startswith("["), "Expected a JSON report"
    reports = json.loads(raw)
    assert reports[0]["results"][0]["r1_ohm"] == 1e6
    assert main(["open", str(path), "--json"]) == 0
    assert capsys.readouterr().out == raw
    assert main(["evaluate", "--r1", "412k", "--r2", "47.5k", "--r3", "16k5"]) == 0
    output = capsys.readouterr().out
    assert "8.702" in output and "35.484" in output
    assert main(["ideal", "--current", "50uA", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["results"][0]["current_a"] == pytest.approx(50e-6)
    assert main(["design", "--series", "E24", "--top", "3"]) == 0
    summary = capsys.readouterr().out
    assert "Error (V)" in summary and summary.count("UVLO FALL") == 1
    assert main(["design", "--fix", "r1=1k"]) == 1
    assert "No matches" in capsys.readouterr().out
    assert main(["design", "--fix", "r1=NaN"]) == 2
    assert "resistance" in capsys.readouterr().err


def test_current_limits_include_the_exact_operating_point(capsys):
    from uvlo_ovp.cli import main

    for vin, r1, r2, current in (("36", "540k", "65k", "57.6"), ("13.2", "275k", "35k", "40")):
        args = [
            "design",
            "--series",
            "E24",
            "--no-reverse",
            "--vin",
            vin,
            "--fix",
            f"r1={r1}",
            "--fix",
            f"r2={r2}",
            "--r-min",
            "20k",
            "--r-max",
            "20k",
        ]
        assert main([*args, "--i-min", current, "--i-max", current, "--json"]) == 0
        (row,) = json.loads(capsys.readouterr().out)[0]["results"]
        assert row["current_a"] == pytest.approx(float(current) * 1e-6)
        assert main([*args, "--i-min", str(float(current) + 0.000001)]) == 1
        capsys.readouterr()
    assert main(["design", "--i-min", "1e-999", "--top", "1"]) == 2
    assert "current" in capsys.readouterr().err.lower()


def test_device_catalog_and_edge_exports(tmp_path, capsys):
    from uvlo_ovp.cli import main, parser

    assert "devices" in parser().format_help()
    assert main(["devices", "--json"]) == 0
    devices = json.loads(capsys.readouterr().out)
    ids = {item["id"] for item in devices}
    assert ids == set(
        (
            "mx26631dl tps26600 tps26601 tps26630 tps26631 tps25940-q1 "
            "tps25942a tps25942l tps25944a tps25944l tps259470a tps259474a "
            "tps259474l tps3700 tps3701 ltc4365 ltc4367 ltc4368"
        ).split()
    )
    for item in devices:
        p = storage.profile_from(item["profile"])
        assert p.name.lower() == item["id"] and p.source.startswith("https://")
        assert item["table"] and "#page=" in p.source and item["manufacturer"]
        assert set(item["provenance"]) >= {
            "uvlo_rise",
            "uvlo_fall",
            "ovp_rise",
            "ovp_fall",
            "uvlo_leak",
            "ovp_leak",
        }
    assert main(["devices", "--device", "LTC4365"]) == 0
    details = capsys.readouterr().out
    assert "Derived" in details and "R3" in details and "Analog Devices" in details
    assert (
        main(["evaluate", "--device", "ltc4365", "--r1", "2.74M", "--r2", "215k", "--r3", "84k5"])
        == 0
    )
    assert "datasheet R3/R2/R1" in capsys.readouterr().out
    assert main(["devices", "--device", "TPS26602"]) == 2
    assert "devices" in capsys.readouterr().err
    with pytest.raises(SystemExit, match="2"):
        main(["design", "--device", "tps3701", "--profile", "file.json"])
    capsys.readouterr()
    target = tmp_path / "ideal.csv"
    args = "ideal --device TPS26630 --current 50 --uvlo-edge rising --ovp-edge falling".split()
    args.extend(["--output", str(target), "--json"])
    assert main(args) == 0
    (result,) = json.loads(capsys.readouterr().out)
    assert result["device"]["id"] == "tps26630"
    assert result["design"]["uvlo_edge"] == "rising"
    (row,) = result["results"]
    assert row["uvlo_error_v"] == pytest.approx(row["uvlo_rise_typ_v"] - 8.5)
    assert row["ovp_error_v"] == pytest.approx(row["ovp_fall_typ_v"] - 35)
    assert row["uvlo_error_v"] == pytest.approx(8e-9 * row["r1_ohm"])
    with target.open(encoding="utf8") as f:
        (csv_row,) = csv.DictReader(f)
    assert (csv_row["device_id"], csv_row["uvlo_edge"], csv_row["ovp_edge"]) == (
        "tps26630",
        "rising",
        "falling",
    )
    assert csv_row["uvlo_leak_provenance"] == "Specified"
    assert main(["design", "--device", "tps26600", "--uvlo-edge", "rising", "--top", "2"]) == 0
    assert "UVLO ↑" in capsys.readouterr().out


def test_monitor_inputs_and_default_edges(tmp_path, capsys):
    from dataclasses import asdict

    from uvlo_ovp.cli import main

    path = tmp_path / "defaults.json"
    path.write_text(json.dumps({"profile": asdict(DEFAULT), "top": 1}))
    design = storage.load_design(path)
    assert design.profile == DEFAULT and design.edges == ("uvlo_fall", "ovp_rise")
    with pytest.raises(SystemExit, match="0"):
        main(["evaluate", "--help"])
    assert "--vdd" in capsys.readouterr().out
    target = tmp_path / "monitor.json"
    args = "evaluate --device TPS3701 --vin 48 --vdd 5 --r1 2M --r2 6k81 --r3 30k9".split()
    assert main([*args, "--save", str(target), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["design"]["vdd"] == 5 and data[0]["design"]["vin"] == 48
    assert main(["open", str(target), "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == data


def test_missing_limits_do_not_turn_into_guarantees(tmp_path, capsys):
    from uvlo_ovp.cli import main

    path = tmp_path / "unknown.json"
    storage.save(path, replace(DEFAULT, name="Bench", ovp_leak=Band(None, 0, None)))
    args = ["design", "--profile", str(path), "--top", "1"]
    assert main([*args, "--json"]) == 0
    (report,) = json.loads(capsys.readouterr().out)
    (row,) = report["results"]
    assert report["device"]["provenance"]["ovp_leak"] == "Unavailable"
    assert row["uvlo_fall_min_v"] is row["ovp_rise_max_v"] is row["recovery_margin_v"] is None
    assert main(args) == 0
    assert "unavailable" in capsys.readouterr().out.lower()
    assert main([*args, "--ovp-max", "38"]) == 2
    assert "unavailable" in capsys.readouterr().err.lower()
