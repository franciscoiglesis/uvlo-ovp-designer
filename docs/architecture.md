# Architecture

One Python package serves an interactive Textual application and a scriptable command line. It has no network, account or server dependency at runtime.

```text
                  Offline device catalog or custom profile
                                  │
Textual widgets ─┐                ▼
                 ├─ inputs ──── Design ── compute ──── Report ─┬─ CLI summary
argparse CLI ────┘                ↑          │                 ├─ TUI plot / comparison
                             Design JSON     ├─ ideal ratios   └─ CSV / JSON export
                                             ├─ optimization
                                             └─ evaluation and warnings
```

## Responsibilities

- `models` holds immutable SI inputs, bands and network evaluations. Each design resolves the selected pair of event keys once per operation. The same selection drives validation, target errors, constraints and display.
- `profiles` owns the offline catalog. Each device combines a profile with provenance, wiring, limits and source references. Saved designs keep their embedded profiles. Exact matches recover the catalog rules. Edited profiles are custom and receive generic checks.
- `electrical` computes unloaded ratios, biased switching voltages, corner intervals and warnings. `resistors` handles notation and commercial values. `search` validates a single design, dispatches the requested calculation and ranks eligible networks. These modules are independent of the UI and file system.
- `presentation` converts form and command-line values to SI and formats shared views. `storage` reads and writes local designs and profiles. The [JSON format](usage.md#data-files) wraps one report in a list.
- `cli` handles console commands. The Textual app runs computations in a worker thread and uses cooperative cancellation. A completed worker can update the display only if it is still active. Form changes and new calculations invalidate the displayed report and pin together.
- `tui.panels` separates catalog preview and copy editing from the applied profile. `tui.analysis` renders the selected divider. `tui.details` plots stored intervals and compares two rows in the same report without rerunning the solver or modifying exports.

## Why the search is complete

A nearest-neighbor search around an ideal ratio can overlook every valid pair when a fixed resistor and a narrow current band force the solution away from the target. With R1 = 1 MΩ, 36 V and 29–30 µA, a valid result exists even though a local search may return an empty set.

The optimizer builds one sorted axis per component. A fixed component has one entry. The standard mantissas follow the [Vishay E-series table](https://www.vishay.com/docs/28372/e-series.pdf), including 920 in E192. Decimal scaling protects inclusive catalog boundaries. Calculations then use floating-point SI values.

Each search box spans inclusive ranges of indices. The solver splits the longest axis and visits the more promising half first.

1. Bound current by the smallest and largest total resistance in the box. The inclusive current comparison allows a relative difference of 10⁻¹⁵ for floating-point roundoff. Trip limits use direct comparisons.
2. If both bias intervals contain zero, check necessary conditions for worst-case limits using zero bias and selected tolerance corners. If either interval excludes zero, use the attainable typical voltage ranges to reject infeasible boxes conservatively.
3. Bound typical UV and OV independently. With zero typical bias, UV increases with R1 and decreases with R2 and R3. OV increases with R1 and R2 and decreases with R3. With signed nonzero bias, evaluate the eight vertices of the box. Each equation is linear or a ratio of linear functions in any one resistance with the others fixed. The denominators stay positive, so each coordinate reaches its extrema at endpoints.
4. Add each target's distance to its attainable range. This lower bound equals the actual error at a single network. Once the result heap is full, discard only boxes whose bound strictly exceeds the worst retained score. Keep ties for the current and component tie-breaks.
5. Check loaded intervals exactly at surviving individual networks. Rank by ascending absolute-error sum, nominal current and R1, R2, R3 in order.

Search storage scales with the catalogs, recursion depth and requested result count. Runtime depends on the constraints. Progress includes discarded and inspected combinations.

Tests compare the loaded equations with an independent two-node conductance solution and check all four edge selections against exhaustive small-catalog searches. See the [electrical model](electrical-model.md) for derivations and limitations.
