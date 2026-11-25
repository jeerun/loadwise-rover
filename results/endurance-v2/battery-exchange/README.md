# Guided battery exchange at E

A fixed vehicle-bay fixture exchanges the two packs at the registered E dock. Each pack has the production Endurance model's specified mass of 6.00 kg, 385 × 240 × 48 mm enclosure, and 81 mm mounted centre height. An outgoing pack withdraws 460 mm. The twin-pocket shuttle indexes 540 mm to align a separate replacement, which enters the original slot and makes physical contact with its backstop. A powered latch bolt closes behind the replacement. The packs retain their independent names, observed transforms and finite guided degrees of freedom throughout.

The native QNX controller issues one action per 100 Hz observation. The Gazebo host applies bounded force, inspects the original contact stream and returns measured axis positions. The electronics are simulated auxiliary inputs for isolation, continuity and tag recognition. The experiment measures a stationary exchange fixture and its departure permission. [Plan and actuator limits](native/plan.json) · [Physical runs and measured tolerances](report.json)

| Recorded outcome | Correct replacement | Wrong replacement tag |
| --- | --- | --- |
| Incoming pack reaches the physical stop | Yes | Yes |
| Lock and simulated supply reconnect | Yes | Held open and isolated |
| QNX departure decision | Granted at 10.86 s | Denied through the end of the 18 s recording |

The wrong-tag case produced 824 `PACK_ID` holds. The 0.5 ms physics repeat and the 1 ms native run first permitted departure at the same simulation time. A separate guest test held the external client still for 650 ms and observed 13 real QNX timer pulses. Native wire fixtures and recorded physical observations are available for independent checks. [Native audit](native-audit.json) · [Guest timing and protocol fixtures](native-fixtures.json)

```sh
python -m gazebo_bridge.battery_exchange_check --check --negative
python -m runtime.check_battery_interlock --check --negative
```

For fresh acquisition, build the interlock in an activated QNX SDP session using the documented guest adapter and run these commands in the supported Gazebo environment with an unused output directory.

```sh
python -m gazebo_bridge.battery_exchange --out build/exchange-reference
python -m gazebo_bridge.battery_exchange --out build/exchange-fine --step .0005
python -m gazebo_bridge.battery_exchange --out build/exchange-native --owner-config "$LW_OWNER_CONFIG"
python -m gazebo_bridge.battery_exchange --out build/exchange-rejected --owner-config "$LW_OWNER_CONFIG" --wrong-id
```
