# ESD protection — USBLC6-4SC6-ES

| Item | Value |
|---|---|
| References | `D5`, `D201` |
| Part | USBLC6-4SC6-ES |
| Package | SOT-23, 6 pin |
| Schematic sheets | Main sheet (`D5`), `sheets/i2c_buffer_v2.kicad_sch` (`D201`) |

## Function

The part protects data lines against electrostatic discharge. It has four protected channels and
a supply pin. Each channel clamps a line to the supply rail or to ground during a discharge
event.

The board uses two of these parts:

| Reference | Protects | Channels used |
|---|---|---|
| `D5` | The USB-C data lines, D+ and D- | 2 of 4 |
| `D201` | The four differential I2C lines to the 8P8C jacks | 4 of 4 |

## Why one part number for both positions

An earlier revision used a two-channel part at `D5` and this four-channel part at `D201`. The
two positions needed different channel counts, so they used different parts.

JLCPCB charges a feeder-loading fee for each unique component in an assembly. Two similar parts
cost two fees. The design changed `D5` to the four-channel part and rewired it to the correct
pinout. The board now carries one ESD part number instead of two.

Two channels on `D5` stay unconnected. This is deliberate. The cost of the unused channels is
lower than the cost of a second feeder.

## Supply pins

Each part needs its supply pin connected, not left floating. The clamp path runs to this pin.

| Reference | Supply | Nearby decoupling |
|---|---|---|
| `D5` | `VUSB` | `C15` (4.7 µF) and `C16` (100 nF) decouple the `VUSB` rail at the connector. |
| `D201` | 3V3_USER | `C203` (100 nF), fitted specifically for this part. |

`C203` was added during a design review. The supply pin of `D201` was floating before that
change. A floating supply pin gives the clamp current nowhere to go, so the protection does not
work. The capacitor gives a low-impedance path during a surge.

## USB-C data lines

The USB-C connector carries the D+ and D- lines to the native USB port of the MCU. The charger's
data pins are not connected.

`D5` protects these lines at the connector. The protection sits between the connector and the
MCU, so it clamps a discharge before it reaches the MCU.

An additional part, `D3`, protects the USB `VBUS` rail. `D3` is a Hongjiacheng H5VND5B (LCSC C20615818)
bidirectional 5 V TVS diode in SOD-523. It protects the power line, not the data lines.
Its datasheet gives VRWM 5 V, breakdown 5.6 V min to 8 V max at 1 mA and a clamp of 15 V at 8 A. The
breakdown minimum is only 0.1 V above 5.5 V, so a charger that sends more than the USB 5.25 V limit
would push `D3` into conduction.

### The star point on D+ and D-

Each data line meets two places at `D5`: the connector and the MCU. A clamp works from one point. If the line branched somewhere else on the
board, a discharge would reach part of the circuit before the clamp saw it.

An earlier revision made that junction with a separate net tie component. The tie carried its own
footprint and its own reference, and the joint sat next to `D5` rather than inside it.

The board now uses `project:USBLC6-4SC6-ES_WIthNetTie`, a local footprint that builds the
junction into the part. Pins 1 and 3 each split into two pads — `1a`/`1b` and
`3a`/`3b` — declared to KiCad as two tie groups:

```
(net_tie_pad_groups "1a,1b" "3a,3b")
```

Each branch lands on its own pad, so the two branches join at the die pin itself. The separate net
tie component is gone. DRC accepts the shorted pads because the footprint declares the groups;
without that declaration it would report the joins as errors.

## Series resistors on the USB data lines

| Reference | Value | Status |
|---|---|---|
| `R7` | 22 Ω | Fitted. In series in the D- line to the MCU. |
| `R8` | 22 Ω | Fitted. In series in the D+ line to the MCU. |

The module manufacturer recommends 22 Ω series resistors on the USB data lines. Both are fitted
(UNI-ROYAL `0603WAF220JT5E`, LCSC `C23345`), so the data lines run through them.

If a build shows signal-integrity problems on the USB port, change the resistor values without a
board change.

## Charger data pins

The charger's `D+` and `D-` pins (`U8` pins 6 and 7) are not connected to anything. The board has
no path from the USB data lines to the charger, so the charger cannot load or disturb USB traffic,
including during firmware flashing. Testing showed that charger detection from the host does not
work on this design, and the design does not need it. See the
[charger notes](bq25798-charger.md#usb-data-line-isolation).
