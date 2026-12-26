# MCU module — ESP32-C5-WROOM-1U

| Item | Value |
|---|---|
| Reference | `U1` |
| Part | Espressif ESP32-C5-WROOM-1U-N16R8-V1.2 |
| Schematic sheet | Main sheet |

## Function

The module holds the MCU, the radio, the flash memory and the PSRAM. It runs the firmware. It
controls the charger, the fuel gauge and the user rail over I2C and GPIO.

## Why this module

The board is a hub for remote sensors. Its main interface is the differential I2C bus. It is not
a general GPIO breakout board, so a large GPIO count is not the deciding requirement.

An earlier design used a larger module from a different family. That module had many more GPIO
pins. Those pins were not load-bearing for this design.

Three properties decided the change:

- **Dual-band Wi-Fi 6 and CAN FD.** These extend what the board can do in the field.
- **PSRAM headroom.** The `N16R8` variant has 16 MB of flash and 8 MB of PSRAM.
- **An exposed U.FL antenna connector.** This was the deciding factor.

### Why the -1U variant

The `-1U` variant brings the antenna connector out on the module itself. The standard variant
has its antenna inside the module shield, with no way to bring it out from the host board.

An outdoor solar installation often needs an external antenna. A module with a sealed internal
antenna cannot meet that need.

## Power

| Reference | Value | Function |
|---|---|---|
| `C1` | 100 nF | High-frequency decoupling, nearest the 3.3 V supply pin. |
| `C26` | 22 µF | Bulk capacitance on the 3.3 V supply pin. |

These two values follow the peripheral schematic in the module datasheet.

The module runs from the always-on 3V3_SYS rail. It therefore stays on while the board charges.

## Reset and boot

| Reference | Value | Function |
|---|---|---|
| `SW1` | — | Reset button. Pulls the `EN` pin low. |
| `R1` | 10 kΩ | Pull-up on the `EN` pin to the 3.3 V rail. |
| `C2` | 1 µF | Filter capacitor on the `EN` pin. |
| `SW2` | — | Boot-mode button. Pulls GPIO28 low. |
| `R2` | 10 kΩ | Pull-up on GPIO28 to the 3.3 V rail. |
| `C21` | 100 nF | Debounce capacitor on GPIO28. Kept small on purpose; see below. |

The `EN` filter uses 10 kΩ with 1 µF. These are the values that the module manufacturer
specifies in its hardware design guidelines. An earlier revision used 100 nF here. The change to
1 µF matched the specified time constant.

Hold GPIO28 low during a reset to enter download mode.

### Why C21 is smaller than C2

At a cold power-up, EN and GPIO28 both charge from 3V3_SYS through 10 kΩ. The chip samples
GPIO28 when EN passes 0.75 × VDD, and the pin must already read high then. With 1 µF on both
pins, GPIO28 led EN by about 2.5 ms, and only because of the internal 45 kΩ pull-up. A 10 %
capacitor mismatch, or cold X5R, could remove that lead and make the chip boot into download
mode. With 100 nF on GPIO28 (time constant about 1 ms) it is high about 12 ms before EN
releases, whatever the tolerances. Espressif's design guidelines for the ESP32-C5 warn against a
large capacitor on GPIO28 for the same reason. `C2` stays at 1 µF, which is the value the
guidelines recommend on `EN`. A 1 ms time constant still debounces SW2, which only matters at
reset.

## Assigned pins

| GPIO | Net | Function |
|---|---|---|
| `EN` | `RESET_NODE` | Reset button `SW1`. |
| GPIO28 | `BTN1_NODE` | Boot-mode button `SW2`. |
| GPIO2 | `SDA_INT` | Internal I2C data, and the fixed `LP_I2C_SDA` pin. `R20` pulls it up with 4.7 kΩ. |
| GPIO3 | `SCL_INT` | Internal I2C clock, and the fixed `LP_I2C_SCL` pin. `R21` pulls it up with 4.7 kΩ. |
| GPIO4 | `FG_ALERT` | Alert output from the fuel gauge. |
| GPIO6 | `LED1_CTRL` | Status LED, through `R3` (330 Ω). |
| GPIO8 | `USER_RAIL_FAULT` | Fault output of the user-rail load switch `U5`. Active low. `R24` pulls it up with 100 kΩ. |
| GPIO9 | `SDA_USER` | User I2C data. `R201` pulls it up with 4.7 kΩ. |
| GPIO10 | `SCL_USER` | User I2C clock. `R202` pulls it up with 4.7 kΩ. |
| GPIO11 | `U0TXD` | Debug console transmit. |
| GPIO12 | `U0RXD` | Debug console receive. |
| GPIO23 | `EN_3V3_USER` | Enables the switched user rail. `R23` pulls it down with 100 kΩ. |
| USB D+, USB D- | `ESP_USB_DP`, `ESP_USB_DN` | Native USB port. |

The alert lines use separate GPIO pins. The charger and the fuel gauge therefore report faults
independently. Firmware does not have to poll both devices to find which one raised an alert.

## Why the internal I2C bus uses GPIO2 and GPIO3

The chip has one general-purpose I2C controller and one low-power controller. Running two I2C
buses at once needs both of them.

The general-purpose controller can be routed to any pin. The low-power controller cannot: it is
tied through the LP IO MUX to GPIO2 for data and GPIO3 for clock. The internal bus therefore
must use those two pins, which leaves the general-purpose controller for the user bus on GPIO9
and GPIO10.

The low-power peripherals stay powered during deep sleep. Placing the charger and fuel gauge on
this bus means their registers remain reachable while the main processor is off.

## Free pins

GPIO0, GPIO1, GPIO5, GPIO7, GPIO24, GPIO25, GPIO26 and GPIO27 have no board function. They go
to the two expansion headers, `J7` and `J8`. The debug UART pins also go to `J8`.

Both headers are DNP. The board ships without them. Solder a header to use these pins.

### Strapping pins

Some free pins are strapping pins. The MCU samples them at reset to select a boot mode. Check
what each strap does before you load it at reset time.

GPIO28 is not a free pin. It drives the boot button `SW2`. Its 10 kΩ pull-up, `R2`, to the 3.3 V
rail reinforces the default state of that strap.

The expansion headers expose several strapping pins. This follows the precedent of the module
manufacturer's own development board, which does the same.

### Reserved pin

GPIO15 is the chip-select line of the in-package PSRAM on this module variant. It is not
available for any other use. The pin is left unconnected on this board.
