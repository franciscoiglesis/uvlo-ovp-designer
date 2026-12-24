from uvlo_ovp.models import Band
from uvlo_ovp.profiles import DEFAULT


def test_v12_characteristics():
    p = DEFAULT
    assert p.uvlo_fall == p.ovp_fall == Band(1.10, 1.17, 1.25)
    assert p.uvlo_rise == Band(1.18, 1.21, 1.28)
    assert p.ovp_rise == Band(1.18, 1.23, 1.28)
    assert p.uvlo_leak == p.ovp_leak == Band(-1e-6, 0, 1e-6)
    assert (p.name, p.revision) == ("MX26631DL", "V12")


def test_network_against_nodal_equations():
    from itertools import product

    import pytest

    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Network

    network = Network(412000, 47500, 16500)
    result = evaluate(network)
    assert result.uvlo_fall.typ == pytest.approx(8.404375 * 1.17 / 1.13)
    assert result.ovp_rise.typ == pytest.approx(35.48363636)
    assert sum(result.power) == pytest.approx(36 * result.current)
    # Independently solve the two-node conductance matrix at VIN = 0 and 1.
    for key in ("uvlo_rise", "uvlo_fall", "ovp_rise", "ovp_fall"):
        reference = getattr(DEFAULT, key)
        trips = []
        for factors in product((0.99, 1.01), repeat=3):
            g1, g2, g3 = [1 / (r * f) for r, f in zip(network, factors, strict=True)]
            determinant = (g1 + g2) * (g2 + g3) - g2**2
            for iu, io in product((-1e-6, 1e-6), repeat=2):
                offset = (-iu * (g2 + g3) - io * g2, -iu * g2 - io * (g1 + g2))
                gain = (g1 * (g2 + g3), g1 * g2)
                tap = int(key.startswith("ovp"))
                for ref in (reference.low, reference.high):
                    trips.append((ref * determinant - offset[tap]) / gain[tap])
        band = getattr(result, key)
        assert (band.low, band.high) == pytest.approx((min(trips), max(trips)))


def test_v12_limits_distinguish_characterization_from_pin_ratings():
    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Network

    def messages(r3, **options):
        return " ".join(evaluate(Network(290000, 60000, r3), tolerance=0, **options).warnings)

    warnings = messages(50000)
    assert "300" in warnings and "leakage" in warnings
    assert "absolute" not in warnings and "OVP pin operating" not in warnings
    assert "300" not in messages(50000, reverse=False)
    assert "OVP pin operating" in messages(60000)
    assert "absolute" in messages(80000)
    assert "supply" in messages(12000, vin=45)
    assert not evaluate(Network(412000, 47500, 16500)).warnings


def test_ideal_current_and_single_fixed_component():
    import pytest

    from uvlo_ovp import electrical

    assert hasattr(electrical, "ideal"), "Missing ideal divider calculation"
    for index in (None, 0, 1, 2):
        fixed = [None] * 3
        if index is not None:
            fixed[index] = 50000
        network = electrical.ideal(
            8.5, 35, DEFAULT, vin=36, current=50e-6 if index is None else None, fixed=tuple(fixed)
        )
        result = electrical.evaluate(network)
        assert (result.uvlo_fall.typ, result.ovp_rise.typ) == pytest.approx((8.5, 35))
        if index is None:
            assert result.current == pytest.approx(50e-6)
        else:
            assert network[index] == 50000
    with pytest.raises(ValueError, match="targets"):
        electrical.ideal(10, 10, DEFAULT, vin=36, current=50e-6)


def test_invalid_model_inputs():
    from dataclasses import replace

    import pytest

    from uvlo_ovp import electrical
    from uvlo_ovp.models import Network

    for opts in (dict(vin=float("nan")), dict(tolerance=1), dict(tolerance=-0.01)):
        with pytest.raises(ValueError):
            electrical.evaluate(Network(412000, 47500, 16500), **opts)
    with pytest.raises(ValueError):
        replace(DEFAULT, uvlo_rise=Band(1.2, 1.18, 1.3))


def test_signed_bias_and_unloaded_ideal():
    from dataclasses import replace

    import pytest

    from uvlo_ovp.models import Design
    from uvlo_ovp.search import run

    p = replace(
        DEFAULT,
        name="Bench",
        uvlo_leak=Band(1e-9, 8e-9, 150e-9),
        ovp_leak=Band(-100e-9, -20e-9, -5e-9),
    )
    d = Design(p, mode="ideal", uvlo_edge="rising", ovp_edge="falling", current=50e-6)
    (r,) = run(d)
    a, b, c = r.network
    assert (
        p.uvlo_rise.typ * sum(r.network) / (b + c),
        p.ovp_fall.typ * sum(r.network) / c,
    ) == pytest.approx((8.5, 35))
    # Solve KCL independently at each typical input trip.
    g1, g2, g3 = 1 / a, 1 / b, 1 / c
    det = (g1 + g2) * (g2 + g3) - g2**2
    for key in ("uvlo_rise", "uvlo_fall", "ovp_rise", "ovp_fall"):
        trip = getattr(r, key).typ
        rhs1, rhs2 = g1 * trip - p.uvlo_leak.typ, -p.ovp_leak.typ
        pin = (
            (rhs1 * (g2 + g3) + rhs2 * g2)
            if key.startswith("uvlo")
            else (rhs2 * (g1 + g2) + rhs1 * g2)
        )
        assert pin / det == pytest.approx(getattr(p, key).typ)
    assert r.uvlo_rise.typ != pytest.approx(d.uvlo)
    with pytest.raises(ValueError, match="edge"):
        run(replace(d, uvlo_edge="invalid"))


def test_device_examples_and_applicable_limits():
    import pytest

    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Design, Network
    from uvlo_ovp.profiles import lookup
    from uvlo_ovp.search import run

    def model(name):
        return lookup(name).profile

    ti = evaluate(Network(715000, 20000, 30100), model("tps26600"), vin=24)
    assert (ti.uvlo_rise.typ, ti.ovp_rise.typ) == pytest.approx((18.173, 30.248), abs=0.001)
    adi = evaluate(Network(2740000, 215000, 84500), model("ltc4365"), vin=12)
    assert (adi.uvlo_fall.typ, adi.ovp_rise.typ) == pytest.approx((5.074, 17.985), abs=0.001)
    assert "Derived" in " ".join(adi.warnings)
    for part in ("ltc4365", "tps3700", "tps3701"):
        with pytest.raises(ValueError, match="estimated"):
            run(Design(model(part), ovp_max=38))
    net = Network(290000, 50000, 10000)
    for part in ("mx26631dl", "tps26630", "tps26631"):
        assert "300" in " ".join(evaluate(net, model(part)).warnings)
        assert run(Design(model(part), fixed=(net.r1, None, None))) == []
    assert "300" not in " ".join(evaluate(net, model("tps26600")).warnings)
    assert "55 V" in " ".join(evaluate(Network(700000, 50000, 10000), model("tps26601")).warnings)
    assert "recommends an EN pull-up of at least 350" in " ".join(
        evaluate(net, model("tps259474l"), vin=12).warnings
    )
    assert "absolute" in " ".join(evaluate(net, model("tps25942a"), vin=21).warnings)
    assert "bias" in " ".join(evaluate(Network(50e6, 1e6, 1e6), model("tps26630")).warnings)


def test_monitor_supply_is_independent():
    import pytest

    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Network
    from uvlo_ovp.profiles import lookup

    net = Network(2000000, 6810, 30900)
    p = lookup("tps3701").profile
    assert "VDD" in " ".join(evaluate(net, p, vin=48).warnings)
    result = evaluate(net, p, vin=48, vdd=5)
    assert "absolute" not in " ".join(result.warnings)
    assert (result.uvlo_fall.typ, result.ovp_rise.typ) == pytest.approx((21.618, 26.382), abs=0.001)
    assert result.current == pytest.approx(48 / sum(net))
    assert "absolute" in " ".join(evaluate(net, p, vin=12, vdd=42).warnings)
    assert "125°C" in " ".join(evaluate(Network(1e5, 1e5, 1e5), p, vin=5, vdd=3.3).warnings)
    with pytest.raises(ValueError, match="VDD"):
        evaluate(net, DEFAULT, vdd=5)
