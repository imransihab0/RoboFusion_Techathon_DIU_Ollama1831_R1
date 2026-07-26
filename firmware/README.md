# Zone Node Firmware (Track B — Wokwi ESP32)

Each zone node is an ESP32 that reads four sensors, POSTs the **raw** values to
the backend, and drives its buzzer / LEDs / relay from the backend's reply. The
node never decides its own risk state — the backend does (case Test Case 6a).

## Files
| File | Purpose |
|------|---------|
| `zone_node/zone_node.ino` | The firmware. Edit `ZONE_NAME`, `API_KEY`, `BACKEND_URL` per zone. |
| `zone_node/diagram.json`  | Wokwi wiring (flame switch, 2 pots for gas/water, PIR, buzzer, 3 LEDs, relay). |
| `zone_node/wokwi.toml`    | Wokwi VS Code extension config. |
| `zone_node/libraries.txt` | `ArduinoJson` dependency. |

## Sensor mapping (Wokwi stand-ins)
| Real sensor | Wokwi part | Pin | Notes |
|-------------|-----------|-----|-------|
| Flame / fire (digital DO) | slide switch | GPIO4 | slide = sustained flame |
| MQ-2 gas (analog) | potentiometer | GPIO34 (ADC) | turn up = rising gas |
| Water level (analog) | potentiometer | GPIO35 (ADC) | turn up = rising water |
| PIR motion | PIR sensor | GPIO5 | occupancy |
| Buzzer | buzzer | GPIO25 | CRITICAL only |
| Green/Yellow/Red LED | LEDs | GPIO26/27/14 | SAFE/WARNING/CRITICAL |
| Relay (simulated cutoff) | relay module | GPIO32 | CRITICAL only |

## Node-side debounce (so the backend gets clean raw signals)
- **Flame** reported `1` only after 5 consecutive HIGH samples (ignores brief flicker — TC1b/TC1c).
- **Gas** ignored for the first 30 s after boot (sensor warm-up — TC2d).
- **PIR** change only reported if it holds ~1.5 s (flicker/quick re-entry — TC4c).
- Set `gas_online=false` in the payload to demonstrate a disconnected sensor → zone shows **OFFLINE** (TC4d/TC23a).

## Running the demo

### Option A — Wokwi VS Code extension (reaches localhost)
1. Start the backend (`../backend`, see repo README) on your machine.
2. Find your LAN IP (`ipconfig getifaddr en0` on macOS) and set `BACKEND_URL`
   in `zone_node.ino` to `http://<LAN-IP>:8000/api/ingest`.
3. Build the sketch (arduino-cli or PlatformIO) and press **Start Simulation**
   in the Wokwi extension. The ESP32 connects to `Wokwi-GUEST` WiFi.

### Option B — Wokwi web (wokwi.com)
Cloud Wokwi can't see `localhost`, so expose the backend with a tunnel:
```
cloudflared tunnel --url http://localhost:8000     # or: ngrok http 8000
```
Set `BACKEND_URL` to `https://<tunnel-host>/api/ingest`, paste `zone_node.ino`
and `diagram.json` into a new Wokwi project, add `ArduinoJson`, and run.

### Flashing multiple zones
Change the three per-zone constants and run another simulation instance:
| Zone | API_KEY |
|------|---------|
| IoT Lab | `zone-key-iotlab-001` |
| Server Room | `zone-key-serverroom-002` |
| Data Science Lab | `zone-key-datascience-003` |

For the other two zones you can also use `../backend/simulator.py`, which feeds
realistic raw readings straight into the same ingestion endpoint (the case
explicitly allows wiring one zone and simulating the rest).
