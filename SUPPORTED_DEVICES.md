# Supported devices

Anything that works in the **Gree+** app (also sold as *EWPE Smart*) can be discovered. What you get, and whether it works today, depends on the device class and on the Wi-Fi module's protocol version. Both are visible in the debug log at startup:

```
CloudDevice initialized: Living room (parent: 9424b8b368bd, child: 7b65b424500000, ver: V1.1.0.0, transport: gateway)
Device version is 20, hid 362001067012+U-W06AV20.bin
```

## Device classes

| Class | How it is recognised | Entities | Status |
|---|---|---|---|
| Split, wall, multi-split and ducted air conditioners / heat pumps | cloud `mid` 10001 and similar | climate, switches (panel light, quiet, fresh air, XFan, health, beeper), sensors (energy, humidity, compressor frequency, and outdoor and compressor temperature where the unit reports them), power-limit select | Supported |
| Commercial unit on its own Wi-Fi module (`Commercial AC…00`) | unit record with `pmac` = module (`mid` 6400 / module `mid` 60) | same as above | Supported (maintainer's own unit). No outdoor temperature: the value these units send to the cloud does not follow the real one ([#23](https://github.com/davo22/homeassistant-gree-cloud/issues/23)). |
| Several indoor units behind one module (multi-head, VRF; Gree+ shows `<unit>@<module>`) | several records with the same `pmac` (`mid` 6000) | one climate per indoor unit | Supported since 1.7.5. Reading and control confirmed on a four-head controller ([#6](https://github.com/davo22/homeassistant-gree-cloud/issues/6)). The VRF system in [#33](https://github.com/davo22/homeassistant-gree-cloud/issues/33) has not reported back yet. |
| Hot water heat pumps (Gree WHIO, Gree HWHP) | `WatTmp` reported (`mid` 910001) | water heater with operation modes, fill level; since 1.8.0 also tank bottom, outdoor, discharge and coil temperatures, binary sensors (compressor, backup heater, outdoor fan, defrost, pump, error, disinfection, holiday mode) and the two timers of the app; switches for holiday mode and disinfection, numbers for their days and hour | Supported. The compressor and timer sensors are not confirmed on a unit yet ([#74](https://github.com/davo22/homeassistant-gree-cloud/issues/74)). |
| Swimming-pool heat pumps | `mid` 9302 | climate (heat / cool / auto, 0.5 °C setpoint), inlet/outlet sensors, pump/compressor/defrost binary sensors, function select | Supported since 1.7.0 ([#48](https://github.com/davo22/homeassistant-gree-cloud/issues/48)) |
| Air-to-water heat pumps (Gree Versati, Arthur Martin) | `mid` 9300, `VersatiSeries` 1 or 7 | thermostat with the unit's modes as presets, hot water entity, setpoints, water temperatures; where the unit reports them also COP, energy today and weather-dependent target; on series 1 run states and switches (quiet, weather-dependent, disinfection, fast hot water) | Supported since 1.8.0 ([#47](https://github.com/davo22/homeassistant-gree-cloud/pull/47), [#75](https://github.com/davo22/homeassistant-gree-cloud/issues/75)). Other Versati model ids are not covered. A series 1 unit only reports when asked the way Gree+ asks; the integration does that with every poll. |

## Wi-Fi modules and protocol versions

The protocol version (`ver`) decides how a module is reached, not the firmware number in its name: U-WB05WR11 V2.10 reports `V3.2.M`.

| Protocol (`ver`) | Modules seen | Transport | Status |
|---|---|---|---|
| V3.2 and newer (`V3.2.M`, `V3.4.M`, `V3.5.M`) | U-WB05RT13 V1.45, U-WB04BRT13 V1.40 / V1.47, U-WB05WR11 V2.10, U-4MWB65VR V2.12, U-WB05_TG V1.14 / V1.20 | cloud MQTT broker | Supported |
| Older than V3.2 (`V2.0.0`, `V1.2.1`, `V1.1.0.0`) | U-WB05RT13 V1.23, U-W06A V20 | legacy gateway (since 1.6.0) | Supported. These modules never join the MQTT broker and were silent before 1.6.0 ([#21](https://github.com/davo22/homeassistant-gree-cloud/issues/21)). |

Known problems:

- **U-QCOM4004C V3.76**: status requests are answered with an empty reply, so the entities stay available but stop updating. Open in [#73](https://github.com/davo22/homeassistant-gree-cloud/issues/73).
- **North America, many units on one account**: one reporter gets an answer from 1 of 20 units. Open in [#42](https://github.com/davo22/homeassistant-gree-cloud/issues/42).

## Models reported working

Collected from issues and pull requests; the last column is where to look for details.

| Model | Type | Module / firmware | Region | Source |
|---|---|---|---|---|
| Gree split | wall split | U-WB05RT13 V1.45, `V3.4.M` | Europe | maintainer, [#50](https://github.com/davo22/homeassistant-gree-cloud/issues/50) |
| Gree Commercial AC, single head | commercial module | U-WB04BRT13 V1.40, `V3.2.M` | Europe | maintainer |
| Gree Clivia R32 | wall split | V2.04 | North America | [#14](https://github.com/davo22/homeassistant-gree-cloud/issues/14) |
| Gree Clivia R22 | wall split | U-4MWB65AR11 V2.04 | — | [#17](https://github.com/davo22/homeassistant-gree-cloud/pull/17) |
| Gree Clivia | wall split | `V3.2.M` | — | [#28](https://github.com/davo22/homeassistant-gree-cloud/pull/28) (outdoor temperature since 1.8.0; humidity control is not implemented, protocol notes in [#26](https://github.com/davo22/homeassistant-gree-cloud/issues/26)) |
| Gree Livo R32 | wall split, built-in Wi-Fi | V2.10 | North America | [#41](https://github.com/davo22/homeassistant-gree-cloud/issues/41) |
| Split unit, `mid` 10001 | wall split | V20.8 / Wi-Fi V2.10 | — | [#28](https://github.com/davo22/homeassistant-gree-cloud/pull/28) (comment) |
| Split unit with power limit | wall split | U-4MWB65VR V2.12, `V3.2.M` | Europe | [#43](https://github.com/davo22/homeassistant-gree-cloud/issues/43) |
| Split units, three | wall split | U-WB05WR11 V2.10, `V3.2.M` | North America | [#66](https://github.com/davo22/homeassistant-gree-cloud/issues/66) (needs 1.7.2) |
| Heiwa Yoko3 (Gree rebrand) | wall split | Wi-Fi V2.12 | Europe | [#19](https://github.com/davo22/homeassistant-gree-cloud/issues/19) |
| Tosot | wall split | — | North America | [#9](https://github.com/davo22/homeassistant-gree-cloud/issues/9) |
| Sinclair ducted with SWC-05W wired controller | ducted, commercial | V1.39, `mid` 6400 | — | [#7](https://github.com/davo22/homeassistant-gree-cloud/issues/7) (0.5 °C steps) |
| Gree commercial units, two | commercial module | U-W05CA V1.40 and U-WB04BRT13 V1.38 | — | [#23](https://github.com/davo22/homeassistant-gree-cloud/issues/23) (the U-W05CA unit reports no room temperature) |
| Gree ducted with XE7C-24/HC wired controller | ducted, commercial | U-WB04BRT13 V1.39 | Australia | [#49](https://github.com/davo22/homeassistant-gree-cloud/issues/49) (needs 1.6.0) |
| Gree GUD35W1/NHA-S, GUD35PS1/A-S with XE7A-24/HC controllers | ducted, commercial | controller fw 1.38 and 1.40 | Europe | [#44](https://github.com/davo22/homeassistant-gree-cloud/issues/44) (needs 1.6.0) |
| Gree units on `V2.0.0` modules, three | wall split | U-WB05RT13 V1.23 | Europe | [#21](https://github.com/davo22/homeassistant-gree-cloud/issues/21) (gateway transport) |
| Gree ERS-AC24KWH-G, four indoor units | multi-head | U-W06A V20, `V1.1.0.0`, `mid` 6000 | Australia | [#6](https://github.com/davo22/homeassistant-gree-cloud/issues/6) (needs 1.7.5) |
| Gree WHIO | hot water heat pump | — | New Zealand | [#3](https://github.com/davo22/homeassistant-gree-cloud/issues/3) |
| Tosot TO-TD270AN | hot water heat pump | — | — | [#3](https://github.com/davo22/homeassistant-gree-cloud/issues/3) (comment) |
| Gree hot water heat pump | hot water heat pump | U-WB04BRT13, `mid` 910001 | — | [#40](https://github.com/davo22/homeassistant-gree-cloud/pull/40) |
| Gree Hombask | hot water heat pump | U-WB04BRT13 V1.47, `V3.2.M` | — | [#74](https://github.com/davo22/homeassistant-gree-cloud/issues/74) |
| Gree GRS-CP11Pd/NbA-K | swimming-pool heat pump | V1.39, `mid` 9302 | Europe | [#48](https://github.com/davo22/homeassistant-gree-cloud/issues/48) |
| Gree Versati / Arthur Martin, series 7 | air-to-water heat pump | `mid` 9300 | Europe | [#47](https://github.com/davo22/homeassistant-gree-cloud/pull/47) |
| Gree Versati 5, series 1 | air-to-water heat pump | `mid` 9300 | Europe | [#75](https://github.com/davo22/homeassistant-gree-cloud/issues/75) |
| Gree Versati IV Monobloc, series 1 | air-to-water heat pump | `mid` 9300 | Europe | [#105](https://github.com/davo22/homeassistant-gree-cloud/pull/105) |

Other brands built on Gree hardware and the Gree+ / EWPE Smart app (Trane, Innova, Cooper & Hunter, Proklima, Tadiran, Heiwa, Ekokai, Lessar, Tosot, Wilfa, Sinclair, Arthur Martin) are expected to work the same way as the Gree unit they are based on. If your model is not in the table and works (or does not), please open an issue with the two log lines above.
