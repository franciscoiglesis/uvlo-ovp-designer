import pytest

from uvlo_ovp import resistors


def test_catalog_and_engineering_notation():
    for name, count in (("E24", 24), ("E96", 96), ("E192", 192)):
        decade = resistors.values(name, 100, 999)
        assert len(set(decade)) == count
        assert sorted(decade) == list(decade)
    assert resistors.values("E192", 919, 920) == [920]
    assert resistors.values("E96", 4020, 4020) == [4020]
    assert [resistors.ohms(x) for x in ("4.7k", "4k7", "39k2", "1M", "1.5M", "0R1")] == [
        4700,
        4700,
        39200,
        1000000,
        1500000,
        0.1,
    ]
    for bad in ("", "1m", "0", "inf", "nan", "-1k", "4.7k2"):
        with pytest.raises(ValueError):
            resistors.ohms(bad)


def test_global_ranking_and_fixed_components():
    from itertools import product

    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Design, Network
    from uvlo_ovp.profiles import DEFAULT
    from uvlo_ovp.search import run

    values = [1e4, 1.1e4, 1.2e4, 1.3e4, 1.5e4, 1.6e4, 1.8e4, 2e4]
    for fixed in [
        (None, None, None),
        (17001, None, None),
        (None, 13555, 14555),
        (14000, None, 10000),
        (None, 14000, None),
        (None, None, 9900),
    ]:
        design = Design(
            DEFAULT,
            uvlo=1.85,
            ovp=3.9,
            series="E24",
            reverse=False,
            r_min=1e4,
            r_max=2e4,
            fixed=fixed,
            i_min=0.0007,
            i_max=0.001,
            top=5,
            uvlo_min=1.35,
            uvlo_max=2.6,
            ovp_min=2.5,
            ovp_max=6,
        )
        expected = []
        for components in product(*([r] if r else values for r in fixed)):
            x = evaluate(Network(*components), reverse=False)
            if (
                design.i_min <= x.current <= design.i_max
                and x.uvlo_fall.low >= 1.35
                and x.uvlo_fall.high <= 2.6
                and x.ovp_rise.low >= 2.5
                and x.ovp_rise.high <= 6
            ):
                expected.append(x)
        expected.sort(
            key=lambda x: (
                abs(x.uvlo_fall.typ - design.uvlo) + abs(x.ovp_rise.typ - design.ovp),
                x.current,
                x.network,
            )
        )
        assert len(expected) >= 5
        assert run(design) == expected[:5]


def test_current_constrained_search_and_cancellation():
    from dataclasses import replace

    from uvlo_ovp import search
    from uvlo_ovp.models import Design
    from uvlo_ovp.profiles import DEFAULT

    design = Design(DEFAULT, fixed=(1e6, None, None), i_min=29e-6, i_max=30e-6)
    progress = []
    results = search.run(design, progress=progress.append)
    assert len(results) == 20
    assert all(29e-6 <= r.current <= 30e-6 and r.network.r1 == 1e6 for r in results)
    assert progress == sorted(progress) and progress[-1] == 1
    assert search.run(replace(design, i_min=0.01, i_max=0.02)) == []
    with pytest.raises(search.Cancelled):
        search.run(design, cancelled=lambda: True)


def test_edge_ranking_and_constraints_against_exhaustive_search():
    from dataclasses import replace
    from itertools import product

    from uvlo_ovp.electrical import evaluate
    from uvlo_ovp.models import Band, Design, Network
    from uvlo_ovp.profiles import DEFAULT
    from uvlo_ovp.search import run

    axis = resistors.values("E24", 10_000, 20_000)
    for profile in (
        DEFAULT,
        replace(
            DEFAULT,
            name="Bench",
            uvlo_leak=Band(1e-6, 2e-6, 3e-6),
            ovp_leak=Band(-3e-6, -2e-6, -1e-6),
        ),
    ):
        all_results = [
            evaluate(Network(*values), profile, reverse=False) for values in product(axis, repeat=3)
        ]
        for u, o in product(("rising", "falling"), repeat=2):
            d = Design(
                profile,
                series="E24",
                uvlo=1.85,
                ovp=3.9,
                uvlo_edge=u,
                ovp_edge=o,
                r_min=axis[0],
                r_max=axis[-1],
                i_min=0,
                i_max=0,
                reverse=False,
                uvlo_min=1.55,
                uvlo_max=2.05,
                ovp_min=3.0,
                ovp_max=4.1,
                top=10,
            )
            valid = []
            for r in all_results:
                uv = r.uvlo_rise if u == "rising" else r.uvlo_fall
                ov = r.ovp_rise if o == "rising" else r.ovp_fall
                if 1.55 <= uv.low <= uv.high <= 2.05 and 3 <= ov.low <= ov.high <= 4.1:
                    valid.append((abs(uv.typ - d.uvlo) + abs(ov.typ - d.ovp), r.current, r.network))
            assert len(valid) >= d.top
            assert [r.network for r in run(d)] == [v[2] for v in sorted(valid)[: d.top]]


def test_one_sided_pin_currents_can_make_limits_feasible():
    from dataclasses import replace

    from uvlo_ovp.models import Band, Design
    from uvlo_ovp.profiles import DEFAULT
    from uvlo_ovp.search import run

    for sign, bounds in (
        (-1, dict(uvlo_max=1.8, ovp_max=3.6)),
        (1, dict(uvlo_min=1.75, ovp_min=3.7)),
    ):
        bias = Band(*(sign * 10e-6 for _ in range(3)))
        p = replace(DEFAULT, name="Bias", uvlo_leak=bias, ovp_leak=bias)
        design = Design(p, r_min=1e4, r_max=1e4, tolerance=0, reverse=False, i_max=0, **bounds)
        assert len(run(design)) == 1
