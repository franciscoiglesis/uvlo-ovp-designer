"""Standard values and input notation. Mantissas are exact integers."""

import re
from decimal import Decimal

from .models import positive

# Standard commercial mantissas, including E192's non-geometric 920.
# Reference: https://www.vishay.com/docs/28372/e-series.pdf
# fmt: off
E24 = (
    100, 110, 120, 130, 150, 160, 180, 200, 220, 240, 270, 300,
    330, 360, 390, 430, 470, 510, 560, 620, 680, 750, 820, 910,
)
E192 = (
    100, 101, 102, 104, 105, 106, 107, 109, 110, 111, 113, 114,
    115, 117, 118, 120, 121, 123, 124, 126, 127, 129, 130, 132,
    133, 135, 137, 138, 140, 142, 143, 145, 147, 149, 150, 152,
    154, 156, 158, 160, 162, 164, 165, 167, 169, 172, 174, 176,
    178, 180, 182, 184, 187, 189, 191, 193, 196, 198, 200, 203,
    205, 208, 210, 213, 215, 218, 221, 223, 226, 229, 232, 234,
    237, 240, 243, 246, 249, 252, 255, 258, 261, 264, 267, 271,
    274, 277, 280, 284, 287, 291, 294, 298, 301, 305, 309, 312,
    316, 320, 324, 328, 332, 336, 340, 344, 348, 352, 357, 361,
    365, 370, 374, 379, 383, 388, 392, 397, 402, 407, 412, 417,
    422, 427, 432, 437, 442, 448, 453, 459, 464, 470, 475, 481,
    487, 493, 499, 505, 511, 517, 523, 530, 536, 542, 549, 556,
    562, 569, 576, 583, 590, 597, 604, 612, 619, 626, 634, 642,
    649, 657, 665, 673, 681, 690, 698, 706, 715, 723, 732, 741,
    750, 759, 768, 777, 787, 796, 806, 816, 825, 835, 845, 856,
    866, 876, 887, 898, 909, 920, 931, 942, 953, 965, 976, 988,
)
# fmt: on
SERIES = {"E24": E24, "E96": E192[::2], "E192": E192}


def values(series: str, minimum: float, maximum: float) -> list[float]:
    if series not in SERIES:
        raise ValueError("Choose E24, E96 or E192.")
    low = Decimal(str(positive(minimum, "Minimum resistance")))
    high = Decimal(str(positive(maximum, "Maximum resistance")))
    if low > high:
        raise ValueError("Minimum resistance exceeds maximum resistance.")
    return [
        float(v)
        for decade in range(low.adjusted(), high.adjusted() + 1)
        for m in SERIES[series]
        if low <= (v := Decimal(m).scaleb(decade - 2)) <= high
    ]


def ohms(text: str) -> float:
    token = text.strip().removesuffix("Ω").strip()
    embedded = re.fullmatch(r"(\d+)([RrKkM])(\d+)", token)
    if embedded:
        whole, unit, digits = embedded.groups()
        token = f"{whole}.{digits}{unit}"
    match = re.fullmatch(r"((?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?)\s*([RrKkM]?)", token)
    if not match:
        raise ValueError(f"Invalid resistance {text!r}. Use ohms, 4k7, 4.7k or 1M.")
    number, unit = match.groups()
    exponent = {"k": 3, "K": 3, "M": 6}.get(unit, 0)
    return positive(float(Decimal(number).scaleb(exponent)), "Resistance")


def format_ohms(value: float) -> str:
    for scale, unit in ((1e6, "M"), (1e3, "k"), (1, "")):
        if value >= scale or scale == 1:
            return f"{value / scale:.7g}{unit}Ω"
