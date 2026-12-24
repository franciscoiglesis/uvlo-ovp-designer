"""Core design values in volts, amperes and ohms."""

from dataclasses import dataclass
from typing import NamedTuple


def number(value, label: str) -> float:
    if (
        type(value) not in (float, int)
        or not -1e30 <= value <= 1e30
        or (value != 0 and abs(value) < 1e-30)
    ):
        raise ValueError(f"{label} must be a finite number in engineering range.")
    return value


def positive(value, label: str):
    if number(value, label) <= 0:
        raise ValueError(f"{label} must be positive.")
    return value


def check_supply(vin, tolerance):
    positive(vin, "Supply voltage")
    if not 0 <= number(tolerance, "Tolerance") < 1:
        raise ValueError("Tolerance must be between 0 and 100% (exclusive).")


Fixed = tuple[float | None, float | None, float | None]
AUTO: Fixed = (None, None, None)


class Network(NamedTuple):
    r1: float
    r2: float
    r3: float


@dataclass(frozen=True)
class Band:
    low: float | None
    typ: float
    high: float | None

    @property
    def complete(self):
        return self.low is not None and self.high is not None


@dataclass(frozen=True)
class Profile:
    name: str
    revision: str
    source: str
    uvlo_rise: Band
    uvlo_fall: Band
    ovp_rise: Band
    ovp_fall: Band
    uvlo_leak: Band
    ovp_leak: Band

    def __post_init__(self):
        for value in (self.name, self.revision, self.source):
            if not isinstance(value, str) or not value.strip() or not value.isprintable():
                raise ValueError(
                    "Enter a profile name, revision and source without control characters."
                )
        for key in ("uvlo_rise", "uvlo_fall", "ovp_rise", "ovp_fall", "uvlo_leak", "ovp_leak"):
            ref = getattr(self, key)
            check = number if key.endswith("leak") else positive
            check(ref.typ, key)
            if (ref.low is not None and check(ref.low, key) > ref.typ) or (
                ref.high is not None and check(ref.high, key) < ref.typ
            ):
                raise ValueError(f"{key} requires min ≤ typical ≤ max.")
        if self.uvlo_rise.typ < self.uvlo_fall.typ or self.ovp_rise.typ < self.ovp_fall.typ:
            raise ValueError("Typical rising references must be at least the falling references.")


@dataclass(frozen=True)
class Evaluation:
    network: Network
    uvlo_rise: Band
    uvlo_fall: Band
    ovp_rise: Band
    ovp_fall: Band
    current: float
    power: tuple[float, float, float]
    warnings: tuple[str, ...] = ()

    @property
    def margin(self) -> float | None:
        if self.ovp_fall.low is None or self.uvlo_rise.high is None:
            return None
        return self.ovp_fall.low - self.uvlo_rise.high


@dataclass(frozen=True)
class Design:
    """One input document. Voltages, resistances and currents are in SI units."""

    profile: Profile
    mode: str = "design"
    uvlo: float = 8.5
    ovp: float = 35
    vin: float = 36
    tolerance: float = 0.01
    reverse: bool = True
    series: str = "E96"
    r_min: float = 1000
    r_max: float = 5_000_000
    i_min: float = 20e-6
    i_max: float = 200e-6
    uvlo_min: float | None = None
    uvlo_max: float | None = None
    ovp_min: float | None = None
    ovp_max: float | None = None
    top: int = 20
    fixed: Fixed = AUTO
    current: float | None = None
    uvlo_edge: str = "falling"
    ovp_edge: str = "rising"
    vdd: float | None = None

    @property
    def edges(self) -> tuple[str, str]:
        if self.uvlo_edge not in ("rising", "falling") or self.ovp_edge not in (
            "rising",
            "falling",
        ):
            raise ValueError("Choose rising or falling for each edge.")
        return (
            "uvlo_rise" if self.uvlo_edge == "rising" else "uvlo_fall",
            "ovp_rise" if self.ovp_edge == "rising" else "ovp_fall",
        )

    def selected(self, values: Profile | Evaluation) -> tuple[Band, Band]:
        uv, ov = self.edges
        return getattr(values, uv), getattr(values, ov)

    def errors(self, result: Evaluation) -> tuple[float, float]:
        uv, ov = self.selected(result)
        return uv.typ - self.uvlo, ov.typ - self.ovp


THRESHOLDS = ("uvlo_fall", "uvlo_rise", "ovp_rise", "ovp_fall")


@dataclass(frozen=True)
class Report:
    name: str
    design: Design
    results: list[Evaluation]
