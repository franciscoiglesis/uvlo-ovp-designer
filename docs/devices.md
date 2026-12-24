# Device catalog

Use **Devices** or `uvlo-ovp devices --device MODEL` to inspect pin thresholds, current assumptions and the manufacturer's reference circuit. IDs are case-insensitive. Only the listed models in their externally programmed, single-rail configuration are covered. A shared voltage-divider equation alone cannot establish full device compatibility.

## Manufacturer references

The linked page contains comparator data. The last column gives PDF pages for limits or application examples. Verify the document code because manufacturers can replace files at the same URL.

| Models | Datasheet and electrical table | Ratings and divider |
|---|---|---|
| MX26631DL | Wuxi Maxin Micro [V12, p. 5](https://www.maxinmicro.com/action/download?file=7#page=5) | pp. 2, 14 |
| TPS26600, TPS26601 | TI [SLVSDG2G §7.5, p. 7](https://www.ti.com/lit/ds/symlink/tps2660.pdf#page=7) | pp. 6, 29 |
| TPS26630, TPS26631 | TI [SLVSE94G §6.5, p. 6](https://www.ti.com/lit/ds/symlink/tps2663.pdf#page=6) | pp. 5, 20, 31 |
| TPS25940-Q1 | TI [SLVSDJ0E §7.5, p. 6](https://www.ti.com/lit/ds/symlink/tps25940-q1.pdf#page=6) | pp. 5, 26 |
| TPS25942A, TPS25942L, TPS25944A, TPS25944L | TI [SLVSCE9D §7.5, p. 7](https://www.ti.com/lit/ds/symlink/tps25942a.pdf#page=7) | pp. 6, 30–31 |
| TPS259470A, TPS259474A, TPS259474L | TI [SLVSFC9C §6.5, p. 9](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=9) | pp. 7–8, 44 |
| TPS3700 | TI [SBVS187G §6.5, p. 6](https://www.ti.com/lit/ds/symlink/tps3700.pdf#page=6) | pp. 5, 16–17 |
| TPS3701 | TI [SBVS240C §6.5, p. 5](https://www.ti.com/lit/ds/symlink/tps3701.pdf#page=5) | pp. 4, 13, 16 |
| LTC4365 | Analog Devices [Rev. B, p. 4](https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4365.pdf#page=4) | pp. 2–3, 11–12 |
| LTC4367 | Analog Devices [Rev. D, p. 4](https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4367.pdf#page=4) | pp. 2–3, 12–13 |
| LTC4368 | Analog Devices [Rev. C, p. 4](https://www.analog.com/media/en/technical-documentation/data-sheets/ltc4368.pdf#page=4) | pp. 2–3, 12 |

**Specified** means a table or a custom profile directly supplies the values. **Derived** identifies arithmetic on published parameters. **Estimated** identifies an assumed typical value or limits extended beyond the stated test points. **Unavailable** means at least one endpoint is missing. The application leaves unknown endpoints blank in CSV and uses JSON null. Check the profile source and conditions for each estimate.

## eFuses

- **MX26631DL** uses the [four V12 table entries](electrical-model.md#mx26631dl-comparator-data). V12 is the revision in the PDF footer. The part number is MX26631DL.
- **TPS26600/01** use IN and RTN as the endpoints. Check the 55 V maximum external OVP setting. The TPS26602 clamp configuration is outside the model.
- **TPS26630/31** use IN_SYS and GND. Include the specified +8 nA typical UVLO bias. Grounding OVP selects the factory cutoff and removes the external OVP setting. The fixed cutoff does not constrain the external divider.
- **TPS25940-Q1, TPS25942A/L and TPS25944A/L** use EN/UVLO and OVP. The 18 V operating range of the OVP pin extends beyond its 5 V leakage characterization.
- **TPS259470A and TPS259474A/L** use EN/UVLO and OVLO. Their ±100 nA bias limits are specified. The model assumes zero typical current. Check OVLO characterization between 0.5 and 1.5 V. TI recommends a pull-up of at least 350 kΩ above 5 V or with reverse polarity exposure. This advisory does not exclude candidates.

For reverse protection on MX26631DL and TPS26630/31, the low-tolerance R1 must reach 300 kΩ. For TI eFuses the current advisory uses 20 times the larger single-pin bias magnitude, following the divider discussions linked above. Check external loads separately.

## Window monitors

Use a shared divider from VMON to ground. Set `--vin` to VMON and `--vdd` to the independent monitor supply. Check output behavior separately. Supply ratings apply to VDD. Only the input-pin limits apply to the divider taps.

- **TPS3700** uses INA+ and INB−. Use +1 nA typical on each pin. The ±25 nA and ±15 nA limits come from measurements at 6.5 V and 0.1 V, respectively. The current advisory uses a factor of 100 from p. 16.
- **TPS3701** uses INA and INB. Use +1 nA typical and the wider ±25 nA range from the 6.5 V test point on both pins. Check the long-term accuracy note on p. 4 for pin voltages at or above 2.4 V over ten years at 125 °C. The simulation does not adjust thresholds for aging.

Both monitors estimate bias at the switching points. Full-interval filtering is disabled for these profiles.

## Analog Devices controllers

The LTC4365, LTC4367 and LTC4368 examples number the divider from the ground end. Enter the datasheet's **R3, R2, R1** as the application's **R1, R2, R3**, respectively.

UV falling and OV rising are specified at 492.5 / 500 / 507.5 mV. The hysteresis band is 20 / 25 / 32 mV. Combining independent extrema gives the following conservative recovery references.

| Event | Minimum | Typical | Maximum |
|---|---|---|---|
| UV rising | 492.5 + 20 = 512.5 mV | 500 + 25 = 525 mV | 507.5 + 32 = 539.5 mV |
| OV falling | 492.5 − 32 = 460.5 mV | 500 − 25 = 475 mV | 507.5 − 20 = 487.5 mV |

The model assumes zero typical current. The ±10 nA specification uses 0.5 V at the pins and VIN of 34 V for LTC4365 or 60 V for LTC4367/68. Applying that band across all four events is an estimate. Full-interval filtering is disabled. Check the controller's internal lockout, MOSFETs, delays and any other protection features separately.

## Reproducible checks

All resistance triples below follow application order. These are modeled typical trips with the component values in the application examples. Use the event columns indicated, even if the example targets are rounded.

| Part | R1 / R2 / R3 | UV event | OV event |
|---|---|---|---|
| TPS26600 | 715 kΩ / 20 kΩ / 30.1 kΩ | Rising 18.173 V | Rising 30.248 V |
| TPS26630 | 887 kΩ / 29.4 kΩ / 34 kΩ | Rising 17.996 V | Rising 33.551 V |
| TPS3701 | 2 MΩ / 6.81 kΩ / 30.9 kΩ | Falling 21.618 V | Rising 26.382 V |
| LTC4365 | 2.74 MΩ / 215 kΩ / 84.5 kΩ | Falling 5.074 V | Rising 17.985 V |

For example, [TI's TPS2663 design on p. 31](https://www.ti.com/lit/ds/symlink/tps2663.pdf#page=31) targets 33 V OVP. The listed resistors give 1.2 × 950.4 / 34 V unloaded. Adding 887 kΩ × 8 nA gives 33.551 V.

```sh
uvlo-ovp evaluate --device tps26630 --vin 24 --uvlo-edge rising --r1 887k --r2 29k4 --r3 34k
uvlo-ovp evaluate --device tps3701 --vin 24 --vdd 5 --r1 2M --r2 6k81 --r3 30k9
uvlo-ovp evaluate --device ltc4365 --vin 12 --r1 2.74M --r2 215k --r3 84k5
```
