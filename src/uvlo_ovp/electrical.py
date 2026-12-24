"""Analysis of a shared divider. Positive leakage flows into the IC."""

from dataclasses import replace
from itertools import product

from .models import (
    AUTO,
    THRESHOLDS,
    Band,
    Evaluation,
    Fixed,
    Network,
    Profile,
    check_supply,
    positive,
)
from .profiles import DEFAULT, Device, device_for


def corners(network: Network, tolerance: float):
    for f1, f2, f3 in product((1 - tolerance, 1 + tolerance), repeat=3):
        yield network.r1 * f1, network.r2 * f2, network.r3 * f3


def uv_trip(a, b, c, ref, iu, io):
    return ref + a * (iu + (ref + c * io) / (b + c))


def ov_trip(a, b, c, ref, iu, io):
    return ref + a * iu + (a + b) * (ref / c + io)


def thresholds(network: Network, profile: Profile, tolerance: float, ref: Band, trip) -> Band:
    # All three coefficients (Vref, Iu, Io) are positive at every resistor corner.
    iu, io = profile.uvlo_leak, profile.ovp_leak
    bounds = []
    for field, extreme in (("low", min), ("high", max)):
        params = tuple(getattr(item, field) for item in (ref, iu, io))
        bounds.append(
            None
            if None in params
            else extreme(trip(*point, *params) for point in corners(network, tolerance))
        )
    return Band(bounds[0], trip(*network, ref.typ, iu.typ, io.typ), bounds[1])


def check_vdd(profile: Profile, vdd: float | None):
    device = device_for(profile)
    if vdd is not None:
        positive(vdd, "VDD")
        if not device or not device.separate_supply:
            raise ValueError("VDD is only available for window monitors. Use VIN for this device.")
    return device


def evaluate(
    network: Network,
    profile: Profile = DEFAULT,
    *,
    vin=36.0,
    tolerance=0.01,
    reverse=True,
    vdd=None,
) -> Evaluation:
    check_supply(vin, tolerance)
    device = check_vdd(profile, vdd)
    for n, r in enumerate(network, 1):
        positive(r, f"R{n}")
    i = vin / sum(network)
    result = Evaluation(
        network,
        thresholds(network, profile, tolerance, profile.uvlo_rise, uv_trip),
        thresholds(network, profile, tolerance, profile.uvlo_fall, uv_trip),
        thresholds(network, profile, tolerance, profile.ovp_rise, ov_trip),
        thresholds(network, profile, tolerance, profile.ovp_fall, ov_trip),
        i,
        tuple(i * i * r for r in network),
    )
    return replace(
        result, warnings=tuple(warnings(result, profile, device, vin, tolerance, reverse, vdd))
    )


def pin_ranges(network: Network, profile: Profile, vin: float, tolerance: float):
    # Both tap voltages decrease with either signed input current.
    iu, io = profile.uvlo_leak, profile.ovp_leak
    uv, ov = [], []
    for a, b, c in corners(network, tolerance):
        for u, o in ((iu.low, io.low), (iu.high, io.high)):
            current = (vin + (b + c) * u + c * o) / (a + b + c)
            uv.append(vin - a * current)
            ov.append(c * (current - u - o))
    return (min(uv), max(uv)), (min(ov), max(ov))


def warnings(
    result: Evaluation,
    profile: Profile,
    device: Device | None,
    vin: float,
    tolerance: float,
    reverse: bool,
    vdd: float | None,
):
    if any(not getattr(result, key).complete for key in THRESHOLDS):
        yield "Some interval limits are unavailable. Supply missing reference or bias limits."
    if result.margin is not None and result.margin <= 0:
        yield "UVLO turn-on and OVP recovery intervals leave no common recovery window."
    for key in THRESHOLDS:
        trip = uv_trip if key.startswith("uvlo") else ov_trip
        unloaded = trip(*result.network, getattr(profile, key).typ, 0, 0)
        if abs(getattr(result, key).typ - unloaded) > 0.01 * unloaded:
            yield "Typical input bias shifts a threshold by over 1%. Consider lower resistances."
            break
    if device is None:
        yield "Custom profile. Check pin and supply limits against your device datasheet."
        return

    if device.estimated_limits or device.estimated_typical:
        yield device.notes
    if device.estimated_limits:
        yield "Estimated intervals. Full-interval filtering is unavailable."
    minimum = result.network.r1 * (1 - tolerance)
    if reverse and minimum < device.reverse_r1:
        yield f"Reverse polarity protection requires R1 of at least {device.reverse_r1 / 1000:g} kΩ including tolerance."
    if (reverse or vin > 5) and minimum < device.recommended_r1:
        yield f"TI recommends an EN pull-up of at least {device.recommended_r1 / 1000:g} kΩ above 5 V or for reverse polarity."
    if device.max_ovp and result.ovp_rise.high > device.max_ovp:
        yield f"The OVP rising interval exceeds the {device.max_ovp:g} V external setting limit."
    worst_bias = max(
        abs(x) for band in (profile.uvlo_leak, profile.ovp_leak) for x in (band.low, band.high)
    )
    if result.current < device.current_ratio * worst_bias:
        yield f"Divider current is below {device.current_ratio}× the maximum single-pin bias. Check accuracy."

    supply = vdd if device.separate_supply else vin
    label = "VDD" if device.separate_supply else "supply"
    low, high = device.supply
    if supply is None:
        yield f"VDD not entered. Check the independent {low:g}–{high:g} V monitor supply."
    else:
        if not low <= supply <= high:
            yield f"Outside the {low:g}–{high:g} V recommended {label} range."
        if supply > device.absolute_max:
            yield f"The {label} exceeds the {device.absolute_max:g} V absolute maximum."
    if not device.separate_supply:
        if any(
            getattr(result, key).low < low or getattr(result, key).high > high for key in THRESHOLDS
        ):
            yield f"Trip interval outside {low:g}–{high:g} V. Thresholds are unverified there."

    spans = pin_ranges(result.network, profile, vin, tolerance)
    if device.aging_voltage and any(hi >= device.aging_voltage for _, hi in spans):
        yield (
            f"An input may reach {device.aging_voltage:g} V. Check the accuracy derating "
            "for 10 years at 125°C in the datasheet."
        )
    for pin, (lo, hi) in zip((device.uv, device.ov), spans, strict=True):
        if pin.operating:
            lower, upper = pin.operating
            if hi > upper or (lower is not None and lo < lower):
                maximum = f"{upper:g} V"
                limit = f"max {maximum}" if lower is None else f"{lower:g}–{maximum}"
                yield f"{pin.name} pin operating range exceeded ({limit})."
        if lo < pin.absolute_min or hi > pin.absolute_max:
            yield f"{pin.name} pin voltage outside absolute ratings. Recheck the divider before use."
        if pin.characterized and (lo < pin.characterized[0] or hi > pin.characterized[1]):
            yield f"Unverified leakage outside {pin.name} {pin.characterized[0]:g}–{pin.characterized[1]:g} V at the divider input."


def ratios(uvlo: float, ovp: float, refs: tuple[Band, Band]) -> Network:
    u = refs[0].typ / positive(uvlo, "UVLO target")
    o = refs[1].typ / positive(ovp, "OVP target")
    if not 0 < o < u < 1:
        raise ValueError(
            "Incompatible targets. Raise OVP relative to UVLO and keep UVLO above its reference."
        )
    return Network(1 - u, u - o, o)


def ideal(
    uvlo: float,
    ovp: float,
    profile: Profile,
    *,
    vin: float,
    current: float | None = None,
    fixed: Fixed = AUTO,
    refs: tuple[Band, Band] | None = None,
) -> Network:
    fractions = ratios(uvlo, ovp, refs or (profile.uvlo_fall, profile.ovp_rise))
    if sum(r is not None for r in fixed) + (current is not None) != 1:
        raise ValueError("Ideal mode needs either a divider current or one fixed resistor.")
    if current is not None:
        total = positive(vin, "Supply voltage") / positive(current, "Divider current")
    else:
        index = next(i for i, r in enumerate(fixed) if r is not None)
        total = positive(fixed[index], f"R{index + 1}") / fractions[index]
    return Network(
        *(r if r is not None else total * f for r, f in zip(fixed, fractions, strict=True))
    )
