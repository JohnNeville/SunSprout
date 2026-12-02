---
title: Outdoor assembly checklist
---

# Outdoor assembly checklist

These are build practices for a board that lives outdoors. They are advice, not tested limits of
the design.

## Board

- [ ] Coat the board with a conformal coating. Mask the USB-C port, the battery, Qwiic, 8P8C and
      thermistor connectors, the screw terminal, the three buttons, the solder jumpers and the
      antenna connector.
- [ ] Secure the antenna cable to the enclosure so that it cannot pull or twist the U.FL connector.
      Route it away from the two inductors.

## Enclosure and cables

- [ ] Use a sealed enclosure with a breather vent. A sealed box without one can draw moisture in
      past the cable glands as its temperature changes.
- [ ] Give every cable that enters the box a drip loop.
- [ ] Keep solar wiring apart from sensor cables.

## Satellite cables

- [ ] The differential I2C link is not isolated. Keep each cable inside one local installation,
      and keep it short.
- [ ] With shielded cable, ground the shield at the hub end only: cut `JP13` on the satellite.

## Power

- [ ] Use a battery pack with a built-in protection board (PCM/BMS) that trips on a short circuit at
      about 3 A or less. The hub has only a slow 2 A resettable fuse (`F1`) on the battery input,
      and a bare cell can deliver hundreds of amps into a wet or shorted cable. Bare cells are not
      supported.
- [ ] Check the battery polarity against the silkscreen.
- [ ] Fit the thermistors, or confirm that the cell always stays inside its charging temperature
      range.
- [ ] Check the panel's cold open-circuit voltage. See
      [Connectors](./connectors.md#solar-panel-voltage-and-handling).
- [ ] Cover the panel while you connect it or tighten the screw terminals.
