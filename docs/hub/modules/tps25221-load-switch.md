# User-rail load switch — TPS25221

| Item | Value |
|---|---|
| Reference | `U5` |
| Part | Texas Instruments TPS25221DBVR (JLCPCB C470965) |
| Package | SOT-23, 6 pin |
| Schematic sheet | `sheets/TPS63070_PowerRegulation_v2.kicad_sch` |

## Function

The load switch makes the 3V3_USER rail from the 3V3_SYS rail. Firmware controls the switch. The
rail supplies the differential I2C buffer, the `J203` port, the `J7` and `J8` headers, the two RJ45
jacks and the ESD protection part on that side.

The switch also limits the current into the rail. A wet or shorted cable, or a stray jumper on a
header, can no longer pull 3V3_SYS down to the TPS63070 current limit and reset the MCU.

## Why a current-limited switch

The first revision used a TPS22918, which has no current limit. A short on 3V3_USER was limited only
by the TPS63070, at 2 to 3 A. That collapsed 3V3_SYS and reset the MCU. `R23` then turned the rail
off, and firmware turned it back on, so the hub cycled instead of reporting the fault. A resettable
fuse does not fix this, because it trips only after seconds.

The TPS25221 holds the output at a set current and then goes into thermal shutdown if the overload
continues. It has the same SOT-23-6 footprint and the same `IN`, `GND`, `EN` and `OUT` pins as the
TPS22918. Pin 4 is now `FAULT` and pin 5 is now `ILIM`.

| Property | TPS25221 (fitted) | TPS22918 (first revision) |
|---|---|---|
| Current limit | Set by `R26`, about 1.5 A | None |
| Shutdown current, switch off, typical / maximum | 0.02 / 0.5 µA | 0.5 µA typical |
| Quiescent current, switch on, typical / maximum | 75 / 90 µA | 8.3 µA |
| On-resistance, typical / maximum at 25 °C | 70 / 80 mΩ | 53 / 59 mΩ |
| Turn-on time | 0.55 ms typical | Set by `C17` |
| Output discharge | None | 25 Ω, from the `QOD` pin |

Other parts were compared (TPS2553 and its latch-off version, TPS22950C, TPS2051B). The TPS25221 has
the lowest off current of those, costs about $0.25, and needs the smallest layout change. It is an
Extended part at JLCPCB, like the TPS22918 it replaces, so it adds no extra feeder fee.

The extra 70 µA applies only while the rail is on. In deep sleep the rail is off and the 0.02 µA
shutdown current is what counts.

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
(the TPS22918 held it at 0 V with its output discharge; the TPS25221 lets it fall through its loads), so both lines sit low. Firmware that sets up the bus in that state and only then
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
| Value | 36 kΩ, 0603, 1 % |
| Part | UNI-ROYAL 0603WAF3602T5E (JLCPCB C23147, Preferred) |

`R26` goes from the `ILIM` pin to ground. The datasheet gives the nominal threshold as
`IOS = 55960 / RILIM^1.004` (mA, with RILIM in kΩ). A 36 kΩ resistor gives about 1.5 A. The minimum
and maximum equations give 1.40 A to 1.63 A. The datasheet limits RILIM to 20 kΩ to 210 kΩ.

| `R26` | Limit (nominal) |
|---|---|
| 30 kΩ | 1.82 A (datasheet table) |
| 36 kΩ | about 1.5 A |
| 80 kΩ | 0.69 A (datasheet table) |
| 210 kΩ | 0.275 A (datasheet table) |

About 1.5 A matches the rail design figure. The loads measured so far draw about 55 mA, and two
satellites draw about 27 mA each, so there is a large margin for turn-on inrush, cable capacitance
and user header loads. The limit is still low enough for the TPS63070 to hold 3V3_SYS during a
short. At 3.0 V in, 1.63 A (the top of the range) plus 0.3 A for the rest of the board needs at the
input (about 2.5 A), against a minimum converter limit of 3.05 A. With the battery near 2.5 V it comes close to
that limit, so a hard short on a nearly empty battery is the case to test. A larger resistor lowers
the limit and a smaller one raises it. The datasheet maximum is 2.7 A at 20 kΩ.

In a short, the switch sits in constant-current mode and dissipates about 5 W until thermal shutdown
at 165 °C. It then restarts by itself once it has cooled by about 20 °C, and cycles. The TPS25221 does not latch off. This is acceptable for a fault, and it keeps the
rest of the board running.

## Fault pin

The `FAULT` pin (pin 4) is an open-drain output that goes low after 8 ms of over-current or over-
temperature. It is not connected on this board: `U5` pin 4 has a no-connect flag and no MCU pin is
free for it. The pin tolerates being left open. To report faults, wire it to a spare GPIO with a
pull-up to 3V3_SYS in a later revision.

## No output discharge

The TPS22918 discharged the output through its `QOD` pin when the switch turned off. The TPS25221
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
