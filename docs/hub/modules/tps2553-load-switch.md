# User-rail load switch — TPS2553-1

| Item | Value |
|---|---|
| Reference | `U5` |
| Part | Texas Instruments TPS2553DBVR-1 (JLCPCB C111738) |
| Package | SOT-23, 6 pin |
| Schematic sheet | `sheets/TPS63070_PowerRegulation_v2.kicad_sch` |

## Function

The load switch makes the 3V3_USER rail from the 3V3_SYS rail. Firmware controls the switch. The
rail supplies the differential I2C buffer, the `J203` port, the `J7` and `J8` headers, the two RJ45
jacks and the ESD protection part on that side.

The switch also limits the current into the rail, and it latches off on a sustained overload. A
wet or shorted cable, or a stray jumper on a header, can no longer pull 3V3_SYS down to the
TPS63070 current limit and reset the MCU.

## Why a current-limited, latching switch

The first revision used a TPS22918, which has no current limit. A short on 3V3_USER was limited only
by the TPS63070, at 2 to 3 A. That collapsed 3V3_SYS and reset the MCU. `R23` then turned the rail
off, and firmware turned it back on, so the hub cycled instead of reporting the fault. A resettable
fuse does not fix this, because it trips only after seconds.

The TPS2553-1 holds the output at a set current. If the overload lasts 7.5 ms (typical), it turns
the switch off and keeps it off until `EN` is toggled or the input power is cycled. The plain
TPS2553, and the TPS25221, do not latch. They hold constant current and cycle on and off at the
thermal limit for as long as the fault lasts. A wet cable would then keep dumping heat into the
switch. With the latch-off part it stays off until firmware chooses to retry.

The footprint is the same SOT-23-6 as the TPS22918. Pins 1, 2, 3 and 6 keep their function
(`IN`, `GND`, `EN`, `OUT`). Pin 4 is now `FAULT` and pin 5 is now `ILIM`.

| Property | TPS2553-1 (fitted) | TPS22918 (first revision) |
|---|---|---|
| Current limit | Set by `R26`, about 1.4 A | None |
| On overload | Constant current, then latches off after 7.5 ms | Nothing |
| Shutdown current, switch off, typical / maximum | 0.1 / 1 µA (at 6.5 V in) | 0.5 µA typical |
| Quiescent current, switch on, typical / maximum | 120 / 150 µA at 6.5 V in (about 100 µA at 3.3 V expected) | 8.3 µA |
| On-resistance, typical / maximum at 25 °C | 85 / 95 mΩ | 53 / 59 mΩ |
| Turn-on time | 0.7 ms typical at 2.5 V in | Set by `C17` |
| Output discharge | None | 25 Ω, from the `QOD` pin |
| Reverse-voltage protection | Yes (turns off if `OUT` exceeds `IN` by 135 mV) | No |

It is an Extended part at JLCPCB, like the TPS22918 it replaces, so it adds no extra feeder fee. A
TPS25221 (C470965) was the first replacement drafted. It has the same pinout, a lower off current,
and costs less, but it cycles instead of latching.

The extra supply current applies only while the rail is on. In deep sleep the rail is off and the
shutdown current is what counts. Figures in the table are at 6.5 V in, which is how the datasheet
specifies them. Measure the off current at 3.3 V on the first board.

## Control

| Reference | Value | Function |
|---|---|---|
| `R23` | 100 kΩ | Pull-down on the `EN` pin. |

The `EN` pin connects to GPIO23 on the MCU and to `R23`.

`R23` holds the `EN` pin low while the MCU is in reset. The rail therefore defaults to off at
power-up. Firmware must drive GPIO23 high to enable the rail. This order is deliberate: an
unprogrammed board must not power a bus that nothing controls.

### Firmware must switch the rail on before it sets up the user I2C bus

With the rail off, `R201` and `R202` pull the user bus lines up to a rail that is at or falling toward 0 V
(the TPS22918 held it at 0 V with its output discharge; the TPS2553-1 lets it fall through its loads), so both lines sit low. Firmware that sets up the bus in that state and only then
switches the rail on can find that the chips on the bus do not come up.

This was seen on a prototype waking from deep sleep with a satellite attached. The ESPHome hub
package turned the rail on after it had set up the user bus. On every wake the ADS1115 failed its
setup, which ESPHome treats as permanent for that boot, and the DS2482 1-Wire probe was never read.
No sensor on the satellite reported for the whole awake period, although the same chips answered an
address scan a few seconds later. Switching the rail on first, then setting up the bus, fixed it. The exact mechanism inside the ESP32 I2C driver was not isolated.

The chips themselves are quick. With the rail off for 1.5 s, each of the four satellite chips
answered a real register read 13 to 16 ms after the rail came on, in ten of ten cycles.

Components that sit on the user bus need to set up after it. Most ESPHome I2C devices do (they set up
at priority 600, after the bus at 700), but the DS2484 1-Wire bridge sets up at priority 999 by
default, before the bus and before the rail. On the satellite test the bridge then reported "1-wire
bus is held low" and found no devices, so no temperature probe was read, while the ADS1115 beside it
worked. Give the bridge a `setup_priority` below 700 (the test used 500, which leaves time for the
satellite to power up) and the Dallas sensors one below that (450).

The hub firmware does this through ESPHome's setup order. The rail switch is `ALWAYS_ON`, so it is
switched on when the switch is set up (priority 800), and the user bus has a later `setup_priority`
of 700 in `sunsprout-hub.yaml`. If you write your own firmware, drive `GPIO23` high before you
initialise the user I2C bus (`GPIO9` and `GPIO10`), and leave at least 20 ms before the first
transfer.

## Current limit — R26

| Item | Value |
|---|---|
| Reference | `R26` |
| Value | 18 kΩ, 0603, 1 % |
| Part | UNI-ROYAL 0603WAF1802T5E (JLCPCB C25810, Basic) |

`R26` goes from the `ILIM` pin to ground. The datasheet gives the threshold as
`IOS = 23950 / RILIM^0.977` (mA, nominal, with RILIM in kΩ). The minimum and maximum use
`25230 / RILIM^1.016` and `22980 / RILIM^0.94`. The datasheet limits RILIM to 15 kΩ to 232 kΩ.

| `R26` | Minimum | Nominal | Maximum |
|---|---|---|---|
| 15 kΩ | 1.61 A | 1.70 A | 1.80 A (datasheet table) |
| 16 kΩ | 1.51 A | 1.60 A | 1.70 A |
| 18 kΩ | 1.34 A | 1.42 A | 1.52 A |
| 20 kΩ | 1.20 A | 1.28 A | 1.38 A (datasheet table) |

18 kΩ is the closest Basic value to the 1.5 A rail design figure, and its maximum stays below
1.55 A. The loads measured so far draw about 55 mA, and two satellites draw about 27 mA each, so
there is a large margin for turn-on inrush, cable capacitance and user header loads. The switch
has a 7.5 ms deglitch, so turn-on into the rail capacitance does not latch it as long as the
inrush stays under the limit. At the 0.7 ms turn-on time the inrush into `C25` (47 µF) is about
0.3 A.

The limit is low enough for the TPS63070 to hold 3V3_SYS during a short. At 3.0 V in, 1.52 A plus
0.3 A for the rest of the board needs about 2.4 A at the input, against a minimum converter limit of
3.05 A. With the battery near 2.5 V it comes close to that limit, so a hard short on a nearly empty
battery is the case to test. A larger resistor lowers the limit and a smaller one raises it.

## Fault pin and firmware retry

The `FAULT` pin (pin 4) is an open-drain output that goes low while the part is latched off. It
drives the `USER_RAIL_FAULT` net to GPIO8 on the MCU. `R24` (100 kΩ) pulls the net up to 3V3_SYS.

The pin goes low 7.5 ms after the overload starts and stays low until the latch is cleared. A
100 kΩ pull-up keeps the drain at 33 µA if it is ever left asserted in sleep. Firmware turns the
rail off before sleep, which clears the fault, so the line is normally high in deep sleep.

Firmware recovers the rail by turning `GPIO23` low and then high again. That clears the latch. If
the short is still there, the switch latches off again after 7.5 ms, so a retry every few seconds to
a minute is cheap. GPIO8 can wake the board from deep sleep (see the ESP32-C5 notes), but a latched
rail only matters while the board is awake and using it.

## No output discharge

The TPS22918 discharged the output through its `QOD` pin when the switch turned off. The TPS2553-1
has no discharge. After turn-off the 3V3_USER rail falls only through its own loads, and the bus
pull-ups `R201` and `R202`. The rail can stay partly charged for a while.

Check these things on the first board:
- The user I2C bus still comes up on every wake, with a satellite attached. The section above
  describes a failure that depended on the rail and the bus lines being low at turn-on.
- 3V3_USER falls to ground after turn-off before the next wake, and the rail does not leak into
  deep sleep.

## Input decoupling

| Reference | Value | Function |
|---|---|---|
| `C19` | 1 µF | Input decoupling at `IN`. |

## Output decoupling

| Reference | Value | Function |
|---|---|---|
| `C18` | 100 nF | Decoupling at `OUT`, on the 3V3_USER rail. |
