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

| Item | Value |
|---|---|
| Hold current (25 °C) | 2.0 A |
| Trip current (25 °C) | 3.5 A |
| Maximum voltage | 16 V |
| Maximum fault current | 40 A |
| Maximum time to trip | 1.5 s at 8 A |
| Resistance | 15 mΩ minimum, 80 mΩ maximum after soldering |

The values come from the LUTE 1206L series datasheet (revision 2020).

The board copper and the `J4` connector carry 2 A. The hold current matches that rating.

## What the fuse does not do

`F1` is a backstop. It is not short-circuit protection for a bare cell.

- **It is slow.** The datasheet gives a maximum trip time of 1.5 s at 8 A. The time is longer at lower current. A short circuit on the
  battery path needs a response in microseconds.
- **A bare cell can exceed its rating.** A bare LiFePO4 or 18650 cell can supply more than 40 A
  into a short circuit. The fuse can fail in that case.
- **It does not protect the cell.** It does not stop over-charge or over-discharge.

For these reasons the battery pack must have its own protection board. See
[Battery pack protection](#battery-pack-protection). Bare cells are not supported.

## Side effects

- **Voltage drop.** The fuse adds series resistance, at most 80 mΩ. At 2 A
  this is up to 0.16 V. The charger measures the battery voltage after `F1`. At high charge
  current the cell therefore sits slightly below the set voltage.
- **Hot weather.** The hold current of a PPTC falls as the temperature rises. The datasheet gives
  these values for the 1206L200:

  | Ambient | −40 °C | 0 °C | 25 °C | 40 °C | 60 °C | 70 °C | 85 °C |
  |---|---|---|---|---|---|---|---|
  | Hold current | 2.88 A | 2.34 A | 2.00 A | 1.74 A | 1.42 A | 1.17 A | 0.93 A |

  A board in a hot enclosure can trip `F1` below the 2 A charge limit. In practice the charger
  limits itself first. The thermistor on the pack sets the JEITA thresholds: above `T3`
  (40 °C to 55 °C, programmable) the charger can cut the charge current to 20 % or 40 %, and above
  `T5` it suspends charging. Two cases are not covered. The first is a board that is hotter than
  the cell. The second is a setup with `ts_ignore` enabled or the warm-temperature current set
  to 100 %. In those cases `F1` can trip. This is an acceptable result. A hot board that draws
  more than its derated hold current is a fault, and the fuse removes the load until the board
  cools. Two side effects apply. The battery is disconnected while `F1` is tripped, so the hub
  can lose power if no other source is present. Repeated trips also raise the resistance of the
  fuse a little each time.
- **The gauge.** The fuel gauge measures current in `R404`, on the negative lead. The fuse is in
  the same series loop, so it does not change the current reading.

## Battery pack protection

The pack must have a protection board (PCM/BMS) rated for 3 A to 5 A continuous current.

The trip level must not be low. The hub draws about 2.4 A from a 3.0 V battery for up to 7.5 ms
when the user rail is shorted, until `U5` latches off (see
[the TPS2553 note](tps2553-load-switch.md)), and charging can be set up to 2 A. A pack that trips
at 2 A or below within a few milliseconds would cut the battery and reset the hub before `U5`
acts, or trip during charging. A typical protection board rated for 3 A to 5 A trips on
over-current at about 3.5 A to 7 A after about 10 ms, and on a short circuit at about 10 A to
20 A within a few hundred microseconds. That still clears a dead short on the battery lead far
faster than `F1` can, and it stays out of the way of the user-rail fault. Use one of these:

- **A protected pack** rated for 3 A to 5 A continuous current. Check the datasheet for the
  over-current and short-circuit trip values.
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
- **Its margin is small.** It is rated 2.5 A continuous, with over-current detection from
  2.5 A to 3.5 A after 7.2 ms to 11 ms. A 2.4 A user-rail fault lasting 7.5 ms is close to
  that, so a board rated 3 A or more is a safer choice. `F1` stays in series to limit a
  sustained fault.
- **The over-discharge cut-off is low for LiFePO4.** The board cuts off at 2.0 V. Set the
  firmware to shut the hub down before that voltage.
- **The supplier warns** that it is for people with experience of lithium packs.
- **Status.** The board is a recommendation from its datasheet. No one has tested it with this
  hub.
