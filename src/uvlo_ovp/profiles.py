"""Immutable offline device data. Voltages in V, signed pin currents in A."""

from dataclasses import dataclass, replace
from types import MappingProxyType

from .models import THRESHOLDS, Band, Profile

TI = "Texas Instruments"
ADI = "Analog Devices"
EFUSE = "eFuse"
MONITOR = "Window monitor"
PARAMETERS = (*THRESHOLDS, "uvlo_leak", "ovp_leak")


@dataclass(frozen=True)
class Pin:
    name: str
    operating: tuple[float | None, float] | None
    absolute_max: float
    characterized: tuple[float, float] | None = None
    absolute_min: float = -0.3


@dataclass(frozen=True)
class Device:
    profile: Profile
    manufacturer: str
    category: str
    table: str
    supply: tuple[float, float]
    absolute_max: float
    uv: Pin
    ov: Pin
    input_node: str = "IN"
    reference: str = "GND"
    resistors: tuple[str, str, str] = ("R1", "R2", "R3")
    reverse_r1: float = 0
    recommended_r1: float = 0
    max_ovp: float | None = None
    current_ratio: int = 0
    aging_voltage: float | None = None
    derived_recovery: bool = False
    estimated_typical: bool = False
    estimated_limits: bool = False
    notes: str = ""

    @property
    def id(self) -> str:
        return self.profile.name.lower()

    @property
    def separate_supply(self) -> bool:
        return self.category == MONITOR

    @property
    def mapping(self) -> str:
        return "App R1/R2/R3 = datasheet " + "/".join(self.resistors)

    @property
    def provenance(self) -> dict[str, str]:
        result = dict.fromkeys(PARAMETERS, "Specified")
        if self.derived_recovery:
            result["uvlo_rise"] = result["ovp_fall"] = "Derived"
        if self.estimated_limits or self.estimated_typical:
            result["uvlo_leak"] = result["ovp_leak"] = "Estimated"
        return result


DEFAULT = Profile(
    "MX26631DL",
    "V12",
    "https://www.maxinmicro.com/action/download?file=7#page=5",
    uvlo_rise=Band(1.18, 1.21, 1.28),
    uvlo_fall=Band(1.10, 1.17, 1.25),
    ovp_rise=Band(1.18, 1.23, 1.28),
    ovp_fall=Band(1.10, 1.17, 1.25),
    uvlo_leak=Band(-1e-6, 0, 1e-6),
    ovp_leak=Band(-1e-6, 0, 1e-6),
)


def ti_source(sheet, page):
    return f"https://www.ti.com/lit/ds/symlink/{sheet}.pdf#page={page}"


def variants(device: Device, *names: str):
    """Only share data between variants with identical comparator specifications."""
    yield device
    for name in names:
        yield replace(device, profile=replace(device.profile, name=name))


def catalog():
    yield Device(
        DEFAULT,
        "Wuxi Maxin Micro",
        EFUSE,
        "Electrical characteristics p. 5, ratings p. 2, R1 p. 14",
        (4.5, 40),
        60,
        Pin("UVLO", (0, 40), 60, (0, 40)),
        Pin("OVP", (0, 5), 5.5, (0, 4)),
        input_node="IN_SYS",
        reverse_r1=300_000,
        notes="Use the four tabulated trips. The UVLO difference is 40 mV, versus 78 mV on p. 14.",
    )

    leak = Band(-100e-9, 0, 100e-9)
    uv = Pin("UVLO", (0, 60), 62, (0, 60))
    ov = Pin("OVP", (0, 4), 5, (0, 4))
    family = Device(
        Profile(
            "TPS26600",
            "SLVSDG2G",
            ti_source("tps2660", 7),
            Band(1.175, 1.19, 1.225),
            Band(1.08, 1.1, 1.125),
            Band(1.17, 1.19, 1.225),
            Band(1.085, 1.1, 1.125),
            leak,
            leak,
        ),
        TI,
        EFUSE,
        "§7.5 p. 7, ratings p. 6, divider p. 29",
        (4.2, 60),
        62,
        uv,
        ov,
        reference="RTN",
        max_ovp=55,
        current_ratio=20,
        notes="Reference the divider to RTN. The 55 V maximum applies to external OVP.",
    )
    yield from variants(family, "TPS26601")

    rising, falling = Band(1.176, 1.2, 1.224), Band(1.09, 1.122, 1.15)
    family = Device(
        Profile(
            "TPS26630",
            "SLVSE94G",
            ti_source("tps2663", 6),
            rising,
            falling,
            rising,
            falling,
            Band(-150e-9, 8e-9, 150e-9),
            Band(-150e-9, 0, 150e-9),
        ),
        TI,
        EFUSE,
        "§6.5 p. 6, ratings p. 5, R1 p. 20, divider p. 31",
        (4.5, 60),
        67,
        replace(uv, absolute_max=67),
        replace(ov, absolute_max=5.5),
        input_node="IN_SYS",
        reverse_r1=300_000,
        current_ratio=20,
        notes="The factory OVP setting applies only with OVP grounded.",
    )
    yield from variants(family, "TPS26631")

    rising, falling = Band(0.97, 0.99, 1.01), Band(0.9, 0.92, 0.94)
    family = Device(
        Profile(
            "TPS25940-Q1",
            "SLVSDJ0E",
            ti_source("tps25940-q1", 6),
            rising,
            falling,
            rising,
            falling,
            leak,
            leak,
        ),
        TI,
        EFUSE,
        "§7.5 p. 6, ratings p. 5, divider p. 26",
        (2.7, 18),
        20,
        Pin("EN/UVLO", (0, 18), 20, (0, 18)),
        Pin("OVP", (0, 18), 20, (0, 5)),
        current_ratio=20,
    )
    yield family
    yield from variants(
        replace(
            family,
            profile=replace(
                family.profile,
                name="TPS25942A",
                revision="SLVSCE9D",
                source=ti_source("tps25942a", 7),
            ),
            table="§7.5 p. 7, ratings p. 6, divider pp. 30–31",
        ),
        "TPS25942L",
        "TPS25944A",
        "TPS25944L",
    )

    rising, falling = Band(1.183, 1.2, 1.223), Band(1.076, 1.09, 1.116)
    family = Device(
        Profile(
            "TPS259470A",
            "SLVSFC9C",
            ti_source("tps25947", 9),
            rising,
            falling,
            rising,
            falling,
            leak,
            leak,
        ),
        TI,
        EFUSE,
        "§6.5 p. 9, ratings pp. 7–8, divider p. 44",
        (2.7, 23),
        28,
        Pin("EN/UVLO", (None, 5), 6.5),
        Pin("OVLO", (0.5, 1.5), 6.5, (0.5, 1.5)),
        recommended_r1=350_000,
        current_ratio=20,
        estimated_typical=True,
        notes="Typical bias assumed zero within ±100 nA. Check the 350 kΩ pull-up guidance on p. 8.",
    )
    yield from variants(family, "TPS259474A", "TPS259474L")

    rising, falling = Band(0.396, 0.4, 0.404), Band(0.387, 0.3945, 0.4)
    bias = Band(-25e-9, 1e-9, 25e-9)
    yield Device(
        Profile(
            "TPS3700",
            "SBVS187G",
            ti_source("tps3700", 6),
            rising,
            falling,
            rising,
            falling,
            bias,
            Band(-15e-9, 1e-9, 15e-9),
        ),
        TI,
        MONITOR,
        "§6.5 p. 6, ratings p. 5, divider pp. 16–17",
        (1.8, 18),
        20,
        Pin("INA+", (0, 6.5), 7),
        Pin("INB−", (0, 6.5), 7),
        input_node="VMON",
        estimated_limits=True,
        current_ratio=100,
        notes="Estimated bias at trip using INA+ at 6.5 V and INB− at 0.1 V. VDD is independent.",
    )
    trip = Band(0.397, 0.4, 0.403)
    yield Device(
        Profile(
            "TPS3701",
            "SBVS240C",
            ti_source("tps3701", 5),
            Band(0.4, 0.4055, 0.413),
            trip,
            trip,
            falling,
            bias,
            bias,
        ),
        TI,
        MONITOR,
        "§6.5 p. 5, ratings p. 4, divider pp. 13, 16",
        (1.8, 36),
        40,
        Pin("INA", (0, 6.5), 7),
        Pin("INB", (0, 6.5), 7),
        input_node="VMON",
        estimated_limits=True,
        aging_voltage=2.4,
        notes="Estimated bias at trip using the wider ±25 nA envelope at 6.5 V. VDD is independent.",
    )

    trip = Band(0.4925, 0.5, 0.5075)
    leak = Band(-10e-9, 0, 10e-9)
    for model, rev, vmax, absolute, uv_max, ov_max, page in (
        ("LTC4365", "B", 34, 60, 60, 6, 11),
        ("LTC4367", "D", 60, 100, 80, 5, 12),
        ("LTC4368", "C", 60, 100, 80, 20, 12),
    ):
        source = f"https://www.analog.com/media/en/technical-documentation/data-sheets/{model.lower()}.pdf#page=4"
        # Conservative recovery extrema from 20/25/32 mV hysteresis.
        yield Device(
            Profile(
                model,
                f"Rev. {rev}",
                source,
                Band(0.5125, 0.525, 0.5395),
                trip,
                trip,
                Band(0.4605, 0.475, 0.4875),
                leak,
                leak,
            ),
            ADI,
            "Protection controller",
            f"Electrical characteristics pp. 3–4, ratings p. 2, divider p. {page}",
            (2.5, vmax),
            absolute,
            Pin("UV", None, uv_max),
            Pin("OV", None, ov_max),
            input_node="VIN",
            resistors=("R3", "R2", "R1"),
            derived_recovery=True,
            estimated_typical=True,
            estimated_limits=True,
            notes=f"Derived recovery from 20/25/32 mV hysteresis. Assume zero typical bias. "
            f"±10 nA applies at 0.5 V and VIN = {vmax} V. Other conditions are estimates.",
        )


CATALOG = MappingProxyType({device.id: device for device in catalog()})


def lookup(identifier: str) -> Device:
    try:
        return CATALOG[identifier.lower()]
    except KeyError as exc:
        raise ValueError(
            f"Unknown device {identifier!r}. Run 'uvlo-ovp devices' for model IDs."
        ) from exc


def device_for(profile: Profile) -> Device | None:
    """Match all embedded values before applying manufacturer rules."""
    device = CATALOG.get(profile.name.lower())
    return device if device and device.profile == profile else None


def checked(profile: Profile) -> Profile:
    device = CATALOG.get(profile.name.lower())
    if device and device.profile.revision == profile.revision and device.profile != profile:
        raise ValueError(
            f"Use a new name or revision for edited profiles. {device.profile.name} {profile.revision} is reserved."
        )
    return profile
