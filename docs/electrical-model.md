# Electrical model

Use a series chain from the monitored input through R1, R2 and R3 to the device reference. VIN below denotes the voltage across the divider. It may be independent of the chip supply. Consult the [device catalog](devices.md) for pin mapping, ratings, test conditions and supported variants. The UVLO input taps the top of R2 and the OVP input taps the top of R3. This model covers externally programmed thresholds only. The MX26631DL can select internal UVLO when its pin is grounded. That configuration and a grounded OVP pin are outside this model.

## MX26631DL comparator data

The default profile follows Wuxi Maxin Micro's [MX26631DL V12 electrical characteristics, page 5](https://www.maxinmicro.com/action/download?file=7#page=5). Verify the revision in the PDF footer because the manufacturer may replace the document at that URL.

| Comparator event | Pin minimum | Typical | Pin maximum | Meaning |
|---|---:|---:|---:|---|
| UVLO falling | 1.10 V | 1.17 V | 1.25 V | Undervoltage shutdown |
| UVLO rising | 1.18 V | 1.21 V | 1.28 V | Undervoltage recovery |
| OVP rising | 1.18 V | 1.23 V | 1.28 V | Overvoltage shutdown |
| OVP falling | 1.10 V | 1.17 V | 1.25 V | Overvoltage recovery |

Both pin leakage specifications are −1 to +1 µA with a typical value of zero. UVLO leakage is characterized over 0–40 V at that pin, OVP over 0–4 V.

**Hysteresis discrepancy.** [Page 14](https://www.maxinmicro.com/action/download?file=7#page=14) quotes 78 mV typical UVLO hysteresis. Subtracting the tabulated typical references gives 40 mV for UVLO and 60 mV for OVP. The application uses the page 5 trip values individually and reports their typical differences referred to VIN. Independent extrema cannot establish guaranteed hysteresis for a particular IC.

## Ideal and nominal calculations

Let A, B and C denote R1, R2 and R3 in ohms, T = A + B + C, and U and O the respective comparator references for the selected edge. With zero leakage the trip voltages are

```text
VIN_U = U × T / (B + C)
VIN_O = O × T / C
```

For an ideal design use u = U / UVLO_target and o = O / OVP_target for the selected edges. Positive resistors require 0 < o < u < 1. The fractions of total resistance are (1 − u, u − o, o). Set T to the specified supply divided by the requested current, or divide the single fixed resistance by its fraction. Ideal then evaluates the unloaded solution with the typical bias currents to report the deviation. Standard-value optimization scores the biased typical trips directly.

At the chosen supply the nominal current is I = VIN / T. Each nominal resistor dissipation is I²R. Power and current are zero-leakage estimates. Check individual working voltages, dissipation ratings and derating separately.

## Loaded thresholds

Use positive Iu and Io for currents entering the UVLO and OVP pins. At the UVLO trip, the current through B is (U + C × Io) / (B + C). Adding Iu gives the current through A. At the OVP trip, the current through C is O / C. The current through B includes Io and the current through A includes both leakages. Consequently

```text
VIN_U = U + A × (Iu + (U + C × Io) / (B + C))
VIN_O = O + A × Iu + (A + B) × (O / C + Io)
```

Evaluate the typical voltage with nominal resistors, the typical reference and the signed typical currents of both pins. An assumed zero current is labeled as an estimate in the catalog.

For each edge, enumerate the eight independent resistor tolerance corners, including tolerances on fixed components. At each corner both leakages and the reference have positive coefficients. Their simultaneous lower and upper endpoints therefore give the extreme thresholds. Take the lowest and highest across the eight corners. A corner of one edge need not coincide with another edge's worst case.

For A = 412 kΩ, B = 47.5 kΩ, C = 16.5 kΩ, ±1% and V12, the modeled falling UVLO interval is 7.528–9.983 V with a typical value of 8.702 V. Rising OVP is 32.528–38.526 V with a typical value of 35.484 V. Higher total resistances reduce nominal consumption but can increase sensitivity to pin leakage.

The recovery window extends from maximum UV rising to minimum OV falling, independently of which edges the designer targets. A zero or negative margin indicates no common recovery window across the modeled corners. This interval alone cannot establish correct sequencing or switching behavior. Missing extrema propagate to the corresponding result and prevent filtering on that bound. Profiles with estimated bias limits allow nominal optimization and report estimated intervals without full-interval filtering.

## Operating checks

For each catalog device the engine checks the relevant operating and absolute limits. The current and power estimates remain unloaded. A typical bias shift above 1% on any event triggers an application advisory. The 1% threshold is a design aid. It does not come from a manufacturer rating.

For MX26631DL, use the following limits from the [recommended conditions and absolute ratings on page 2](https://www.maxinmicro.com/action/download?file=7#page=2).


| Node | Recommended | Absolute rating for steady voltage |
|---|---:|---:|
| IN / IN_SYS | 4.5–40 V | −0.3–60 V |
| UVLO | 0–40 V | −0.3–60 V |
| OVP | 0–5 V | −0.3–5.5 V |

At the entered VIN the tool estimates the pin ranges over the same corners. Incoming current through A is (VIN + (B + C) × Iu + C × Io) / T. The pin voltages are VIN − A × I and C × (I − Iu − Io) respectively. An OVP voltage above 4 V triggers a leakage warning even within its 5 V operating limit. Values beyond characterization are extrapolations. Absolute ratings are stress limits.

When reverse polarity protection is selected, optimization conservatively enforces the [page 14 minimum of 300 kΩ](https://www.maxinmicro.com/action/download?file=7#page=14) between IN_SYS and UVLO at the low tolerance corner. Ideal and evaluation modes warn about violations. The app also flags overlapping recovery intervals and trips outside the recommended supply range. Set explicit interval limits to constrain trips. The divider input is a calculation point.

These checks cannot certify safe operation across ramps, faults, component drift or correlated silicon behavior. Inspect the actual pin voltages, verify the applicable datasheet and test the physical circuit.
