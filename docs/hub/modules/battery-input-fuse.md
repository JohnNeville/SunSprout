# Battery input fuse — F1

| Item | Value |
|---|---|
| Reference | `F1` |
| Part | 1206L200/16NR (LUTE, LCSC C22374899) |
| Package | 1206 |
| Schematic sheet | Main sheet |

## Function

`F1` is a resettable fuse (PPTC). It sits in series with the positive pin of the battery
connector `J4`. It is the first part on the battery path, before the reverse-polarity FET `Q1`.

| Item | Value | Source |
|---|---|---|
| Hold current | 2 A | LCSC listing |
| Trip current | 3.5 A | LCSC listing |
| Maximum voltage | 16 V | LCSC listing |
| Maximum fault current | 40 A | LCSC listing |

The board copper and the `J4` connector carry 2 A. The hold current matches that rating.

## What the fuse does not do

`F1` is a backstop. It is not short-circuit protection for a bare cell.

- **It is slow.** A PPTC takes seconds to trip at its trip current. A short circuit on the
  battery path needs a response in microseconds.
- **A bare cell can exceed its rating.** A bare LiFePO4 or 18650 cell can supply more than 40 A
  into a short circuit. The fuse can fail in that case.
- **It does not protect the cell.** It does not stop over-charge or over-discharge.

For these reasons the battery pack must have its own protection board. See
[Battery pack protection](#battery-pack-protection). Bare cells are not supported.

## Side effects

- **Voltage drop.** The fuse adds series resistance, at most 80 mΩ per the LCSC listing. At 2 A
  this is up to 0.16 V. The charger measures the battery voltage after `F1`. At high charge
  current the cell therefore sits slightly below the set voltage.
- **Hot weather.** The hold current of a PPTC falls as the temperature rises. A board in a hot
  enclosure can trip `F1` below 2 A. Check the derating curve in the datasheet for your
  enclosure.
- **The gauge.** The fuel gauge measures current in `R404`, on the negative lead. The fuse is in
  the same series loop, so it does not change the current reading.

## Battery pack protection

The pack must have a protection board (PCM/BMS). The board must trip on a short circuit at
about 3 A or less. Use one of these:

- **A protected pack** with a short-circuit trip of about 3 A or less. Most protected 18650
  packs trip at 5 A to 10 A. Read the datasheet before you buy.
- **An inline protection board** between a raw cell and `J4`. For a single LiFePO4 cell, the
  BatterySpace PCB-LFP2.5AS1 (product 6086, about 3 USD) is one example. Its datasheet gives:

  | Item | Value |
  |---|---|
  | Over-charge detection | 3.90 V ± 0.025 V (release 3.80 V) |
  | Over-discharge detection | 2.0 V ± 0.05 V (release 2.3 V) |
  | Continuous current | 2.5 A |
  | Over-current detection | 2.5 A to 3.5 A, after 7.2 ms to 11 ms |
  | Short-circuit delay | 100 µs to 500 µs |
  | Resistance | 50 mΩ or less |
  | Dimensions | 21 mm diameter, 4 mm thick |
  | Protection IC and FET | S-8261ACEMD-G4ET2G (Seiko), AO8810 (Alpha and Omega) |

Notes on the inline board:

- **It is a bare disc.** The supplier does not document the pads. Solder it between the
  cell negative terminal and the pack negative lead (`B-` to `P-`). Confirm the pad
  names with a meter before you connect a cell.
- **Its trip current is above the board rating.** The over-current detection ranges up to 3.5 A.
  `F1` stays in series to limit a sustained fault.
- **The over-discharge cut-off is low for LiFePO4.** The board cuts off at 2.0 V. Set the
  firmware to shut the hub down before that voltage.
- **The supplier warns** that it is for people with experience of lithium packs.
- **Status.** The board is a recommendation from its datasheet. No one has tested it with this
  hub.
