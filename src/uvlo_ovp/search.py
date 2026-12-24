"""Design workflows and exact branch-and-bound search over sorted catalogs."""

from collections.abc import Callable
from heapq import heappush, heapreplace
from itertools import product
from math import isclose, prod

from .electrical import check_vdd, evaluate, ideal, ov_trip, ratios, thresholds, uv_trip
from .models import Design, Evaluation, Network, Report, check_supply, number, positive
from .profiles import device_for
from .resistors import SERIES, values


class Cancelled(Exception):
    """The caller cancelled an ongoing design."""


def unavailable_limits(d: Design) -> dict[str, str]:
    """Explain which trip bounds the selected references and pin data cannot support."""
    device = device_for(d.profile)
    issues = {}
    for pin, ref in zip(("uvlo", "ovp"), d.selected(d.profile), strict=True):
        bands = (ref, d.profile.uvlo_leak, d.profile.ovp_leak)
        for suffix, field in (("min", "low"), ("max", "high")):
            key = f"{pin}_{suffix}"
            if device and device.estimated_limits:
                issues[key] = (
                    f"{d.profile.name} has estimated bias limits. Clear UVLO and OVP bounds."
                )
            elif any(getattr(b, field) is None for b in bands):
                issues[key] = (
                    f"{pin.upper()} {suffix} unavailable. Clear the bound or complete the profile."
                )
    return issues


def ideal_network(d: Design) -> Network:
    return ideal(
        d.uvlo,
        d.ovp,
        d.profile,
        vin=d.vin,
        current=d.current,
        fixed=d.fixed,
        refs=d.selected(d.profile),
    )


def validate(d: Design):
    check_supply(d.vin, d.tolerance)
    check_vdd(d.profile, d.vdd)
    if type(d.reverse) is not bool or len(d.fixed) != 3:
        raise ValueError("Provide a boolean reverse flag and three resistance slots.")
    for n, r in enumerate(d.fixed, 1):
        if r is not None:
            positive(r, f"R{n}")
    if not isinstance(d.series, str) or d.series not in SERIES:
        raise ValueError("Choose E24, E96 or E192.")
    if positive(d.r_min, "Minimum resistance") > positive(d.r_max, "Maximum resistance"):
        raise ValueError("Minimum resistance exceeds maximum resistance.")
    number(d.i_min, "Minimum current")
    number(d.i_max, "Maximum current")
    positive(d.uvlo, "UVLO target")
    positive(d.ovp, "OVP target")
    if d.current is not None:
        positive(d.current, "Divider current")
    if type(d.top) is not int or d.top <= 0:
        raise ValueError("Results must be a positive integer.")
    for low, high, label in (
        (d.i_min, d.i_max, "Current"),
        (d.uvlo_min, d.uvlo_max, "UVLO"),
        (d.ovp_min, d.ovp_max, "OVP"),
    ):
        if low is not None and number(low, label) < 0:
            raise ValueError(f"{label} minimum must not be negative.")
        if high is not None and number(high, label) < 0:
            raise ValueError(f"{label} maximum must not be negative.")
        if (
            low is not None
            and high is not None
            and low > high
            and not (high == 0 and label == "Current")
        ):
            raise ValueError(f"{label} minimum exceeds maximum.")
    if d.mode == "evaluate":
        d.selected(d.profile)  # Validate the two highlighted events.
        if None in d.fixed:
            raise ValueError("Evaluate needs all three resistors.")
        return
    if d.mode == "ideal":
        ideal_network(d)
        return
    ratios(d.uvlo, d.ovp, d.selected(d.profile))
    if d.mode != "design":
        raise ValueError("Choose design, evaluate or ideal.")
    for key, reason in unavailable_limits(d).items():
        if getattr(d, key) is not None:
            raise ValueError(reason)
    if None not in d.fixed:
        raise ValueError("Use evaluate when all resistors are fixed.")


def within_limits(d: Design, net: Network) -> bool:
    uv, ov = d.selected(d.profile)
    for low, high, ref, trip in (
        (d.uvlo_min, d.uvlo_max, uv, uv_trip),
        (d.ovp_min, d.ovp_max, ov, ov_trip),
    ):
        if low is None and high is None:
            continue
        band = thresholds(net, d.profile, d.tolerance, ref, trip)
        if (low is not None and band.low < low) or (high is not None and band.high > high):
            return False
    return True


def optimize(d: Design, progress, cancelled) -> list[Network]:
    catalog = values(d.series, d.r_min, d.r_max)
    axes = [[r] if r is not None else catalog for r in d.fixed]
    device = device_for(d.profile)
    if d.reverse and device and device.reverse_r1:
        axes[0] = [a for a in axes[0] if a * (1 - d.tolerance) >= device.reverse_r1]
    if not all(axes):
        return []
    uv, ov = d.selected(d.profile)
    iu, io = d.profile.uvlo_leak, d.profile.ovp_leak
    zero_possible = all(b.complete and b.low <= 0 <= b.high for b in (iu, io))
    best = []
    total = prod(map(len, axes))
    done = visits = 0
    minus, plus = 1 - d.tolerance, 1 + d.tolerance

    def below(x, y):
        # Inclusive current bounds can differ by a few ulps after the sum and division.
        return x < y and not isclose(x, y, rel_tol=1e-15)

    def bound(lo, hi):
        # A box encloses every combination of the three inclusive index ranges.
        a, b, c = (axis[i] for axis, i in zip(axes, lo, strict=True))
        A, B, C = (axis[i] for axis, i in zip(axes, hi, strict=True))
        if (d.i_min and below(d.vin / (a + b + c), d.i_min)) or (
            d.i_max and below(d.i_max, d.vin / (A + B + C))
        ):
            return None
        # Use the zero-current subset only when it belongs to both bias ranges.
        if zero_possible:
            if (
                d.uvlo_min is not None
                and uv_trip(A * minus, b * plus, c * plus, uv.low, 0, 0) < d.uvlo_min
            ):
                return None
            if (
                d.uvlo_max is not None
                and uv_trip(a * plus, B * minus, C * minus, uv.high, 0, 0) > d.uvlo_max
            ):
                return None
            if (
                d.ovp_min is not None
                and ov_trip(A * minus, B * minus, c * plus, ov.low, 0, 0) < d.ovp_min
            ):
                return None
            if (
                d.ovp_max is not None
                and ov_trip(a * plus, b * plus, C * minus, ov.high, 0, 0) > d.ovp_max
            ):
                return None
        # Distance to each nominal voltage interval is a lower bound on
        # absolute error. At a single network this is the exact score.
        if iu.typ or io.typ:
            # Each trip is linear or linear-fractional in each individual
            # resistance. Its extrema are at box vertices even for signed bias.
            uv_values, ov_values = [], []
            for x, y, z in product((a, A), (b, B), (c, C)):
                uv_values.append(uv_trip(x, y, z, uv.typ, iu.typ, io.typ))
                ov_values.append(ov_trip(x, y, z, ov.typ, iu.typ, io.typ))
            if not zero_possible and (
                (d.uvlo_min is not None and max(uv_values) < d.uvlo_min)
                or (d.uvlo_max is not None and min(uv_values) > d.uvlo_max)
                or (d.ovp_min is not None and max(ov_values) < d.ovp_min)
                or (d.ovp_max is not None and min(ov_values) > d.ovp_max)
            ):
                return None
            u = max(0, min(uv_values) - d.uvlo, d.uvlo - max(uv_values))
            o = max(0, min(ov_values) - d.ovp, d.ovp - max(ov_values))
            return u + o
        u = max(0, uv_trip(a, B, C, uv.typ, 0, 0) - d.uvlo, d.uvlo - uv_trip(A, b, c, uv.typ, 0, 0))
        o = max(0, ov_trip(a, b, C, ov.typ, 0, 0) - d.ovp, d.ovp - ov_trip(A, B, c, ov.typ, 0, 0))
        return u + o

    def visit(lo, hi, score):
        nonlocal done, visits
        visits += 1
        if visits % 512 == 1:
            if cancelled and cancelled():
                raise Cancelled
            if progress:
                progress(done / total)
        lengths = [end - start + 1 for start, end in zip(lo, hi, strict=True)]
        if score is None or (len(best) == d.top and score > -best[0][0]):
            done += prod(lengths)
            return
        if lo == hi:
            done += 1
            net = Network(*(axis[i] for axis, i in zip(axes, lo, strict=True)))
            if not within_limits(d, net):
                return
            item = (-score, -d.vin / sum(net), tuple(-r for r in net), net)
            if len(best) < d.top:
                heappush(best, item)
            elif item > best[0]:
                heapreplace(best, item)
            return
        axis = lengths.index(max(lengths))
        middle = (lo[axis] + hi[axis]) // 2
        left, right = hi.copy(), lo.copy()
        left[axis], right[axis] = middle, middle + 1
        first, second = bound(lo, left), bound(right, hi)
        if second is not None and (first is None or second < first):
            visit(right, hi, second)
            visit(lo, left, first)
        else:
            visit(lo, left, first)
            visit(right, hi, second)

    lo, hi = [0] * 3, [len(axis) - 1 for axis in axes]
    visit(lo, hi, bound(lo, hi))
    return [item[-1] for item in sorted(best, reverse=True)]


def run(
    design: Design,
    *,
    progress: Callable[[float], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> list[Evaluation]:
    validate(design)
    if cancelled and cancelled():
        raise Cancelled
    if design.mode == "evaluate":
        networks = [Network(*design.fixed)]
    elif design.mode == "ideal":
        networks = [ideal_network(design)]
    else:
        networks = optimize(design, progress, cancelled)
    results = [
        evaluate(
            net,
            design.profile,
            vin=design.vin,
            tolerance=design.tolerance,
            reverse=design.reverse,
            vdd=design.vdd,
        )
        for net in networks
    ]
    if progress:
        progress(1.0)
    return results


def compute(design: Design, *, progress=None, cancelled=None) -> Report:
    return Report("Design", design, run(design, progress=progress, cancelled=cancelled))
