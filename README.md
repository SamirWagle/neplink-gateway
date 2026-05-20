# NepLink Raspberry Pi Gateway

NepLink is a BitChat-style travel safety system for remote trekking areas.
Phones in the field talk to each other over an offline BLE mesh. When an
emergency `!SOS` message reaches the Raspberry Pi gateway near a trail
checkpoint, the Pi forwards it as an SMS through a GSM/3G modem.

This repo contains only the **Raspberry Pi gateway service**. The Android
app and the BLE mesh layer live elsewhere.

## 1. What this gateway does

- Receives BitChat-style text messages from any source (BLE, stdin, or HTTP).
- Detects messages prefixed with `!SOS` (case-insensitive, optional whitespace).
- Parses and validates the JSON payload after the prefix.
- Deduplicates by `sos_id` so a flood of repeats produces one SMS.
- Stores every incident in a local SQLite database.
- Sends a compact SMS (≤ 160 chars) through a GSM/3G modem using AT commands.
- Logs SMS success/failure for travel-agency and rescue-team review.
- Exposes a FastAPI dashboard / simulation API on port 8080.
- Provides simulation endpoints + stdin mode so the Android team can test
  the SOS format right now without any BLE or GSM hardware.

## 2. What this gateway does *not* do (yet)

- It does **not** speak the official BitChat native BLE protocol
  (BLE mesh + Noise XX + custom frames). That work is out of scope for
  the hackathon-day MVP.
- It provides a clean **BitChat-style SOS bridge** at the text-message
  layer: the gateway accepts the same `!SOS {...json...}` strings that
  BitChat clients exchange in chat channels.
- The integration seam for a real BitChat receiver is
  [`src/bitchat_bridge.py`](src/bitchat_bridge.py) (see
  `RealBitchatReceiver`). Plug a BLE listener in there and call
  `dispatch(message_text, source="bitchat-ble")`.

## 3. Hardware assumptions

- Raspberry Pi (any model with USB + Linux).
- GSM/3G USB modem or HAT (e.g. SIM800/SIM7600/Huawei E303).
- SIM card with SMS credit.
- Optional BLE adapter for future native BitChat integration.

The gateway boots cleanly with **none** of the above — `GSM_ENABLED=false`
makes every SMS a logged simulation.

## 4. Installation

```bash
cd neplink_gateway
bash scripts/install.sh
cp .env.example .env
nano .env
```

`scripts/install.sh` creates `.venv`, installs dependencies, and prints
the next steps.

## 5. Run in simulation mode

No GSM modem, no BLE, just the API:

```bash
export SIMULATION_MODE=true
export GSM_ENABLED=false
bash scripts/run_gateway.sh
```

The gateway listens on `http://0.0.0.0:8080`.

## 6. Send a test SOS

In another terminal:

```bash
bash scripts/simulate_bitchat_sos.sh
```

This POSTs a sample `!SOS {...}` message to `/simulate/bitchat-message`.

## 7. Check the API

```bash
curl http://localhost:8080/health
curl http://localhost:8080/status
curl http://localhost:8080/incidents
curl http://localhost:8080/sms-events
curl http://localhost:8080/incidents/sos-001
curl http://localhost:8080/broadcasts
```

## 7a. Push a broadcast to every phone in vicinity

The Pi can announce trail-wide messages — those reach every phone over
two paths in parallel:

- **HTTP poll**: phones on the same WiFi as the Pi poll `/broadcasts`
  every 10 seconds and surface new messages in the chat log.
- **BLE notify** (optional): if `BLE_PERIPHERAL_ENABLED=true`, the Pi
  advertises the NepLink mesh service so phones in BLE range discover
  the Pi as just another mesh peer and receive announcements via Notify.

Send one:

```bash
bash scripts/send_broadcast.sh "Trail closed past Lama Hotel"
bash scripts/send_broadcast.sh "Storm incoming — return to base" URGENT

# Or via curl:
curl -X POST http://localhost:8080/broadcasts \
  -H 'Content-Type: application/json' \
  -H 'Authorization: Bearer your-admin-token' \
  -d '{"text":"Trail clear","sender":"Basecamp","urgency":"INFO"}'
```

Phones in range will display:

```
📢 NepLink Gateway · INFO
Trail closed past Lama Hotel
```

## 8. Android team instructions

The Android app should send a normal BitChat / channel message with this
exact format (text body), and the BLE mesh will eventually deliver it to
a Pi gateway:

```
!SOS {"id":"unique-id","lat":28.2111,"lon":85.5667,"alt":3500,"urgency":"CRITICAL","text":"Need help near trail","battery":61,"sender":"android-phone-1"}
```

Required fields: `id`, `lat`, `lon`, `urgency`, `text`.
Optional fields: `alt`, `battery`, `sender`, `timestamp`.
Urgency values: `CRITICAL`, `URGENT`, `STABLE`, `INFO` (unknown → `URGENT`).

While BLE is being wired up, the Android team can hit the gateway directly:

```bash
curl -X POST http://<pi-ip>:8080/simulate/bitchat-message \
  -H 'Content-Type: application/json' \
  -d '{"message":"!SOS {\"id\":\"sos-100\",\"lat\":28.21,\"lon\":85.56,\"urgency\":\"CRITICAL\",\"text\":\"need help\"}"}'
```

Or send the JSON body directly:

```bash
curl -X POST http://<pi-ip>:8080/simulate/sos \
  -H 'Content-Type: application/json' \
  -d '{"id":"sos-101","lat":28.21,"lon":85.56,"urgency":"URGENT","text":"injury, ambulatory"}'
```

## 9. Stdin mode (for piping a BitChat client)

```bash
export STDIN_MODE=true
echo '!SOS {"id":"sos-x","lat":28.0,"lon":85.0,"urgency":"URGENT","text":"hello"}' | bash scripts/run_gateway.sh
```

Or pipe a real BitChat-capable Linux client into the gateway:

```bash
some-bitchat-client --print-channel-msgs | python -m src.main
```

## 10. GSM setup notes

1. Plug the modem in and find its serial device:

   ```bash
   ls /dev/ttyUSB*
   ```

2. Set `GSM_PORT` in `.env` to the right device, and pick the right
   `GSM_BAUD` (115200 is common; some modems prefer 9600).

3. Make sure the `pi` user can access the port:

   ```bash
   sudo usermod -aG dialout pi
   # then re-login
   ```

4. Test the modem path:

   ```bash
   bash scripts/test_gsm.sh
   ```

5. Only set `GSM_ENABLED=true` in `.env` once the test sends a real SMS.

## 11. systemd setup (auto-start on boot)

```bash
sudo cp systemd/neplink-gateway.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable neplink-gateway
sudo systemctl start neplink-gateway
sudo systemctl status neplink-gateway
journalctl -u neplink-gateway -f
```

The unit assumes the project lives at `/home/pi/neplink_gateway`. Edit
`WorkingDirectory`, `EnvironmentFile`, and `ExecStart` if you install
elsewhere.

## 12. Troubleshooting

- **API not reachable** — check the gateway logs (`journalctl -u neplink-gateway -f`),
  confirm `API_HOST=0.0.0.0`, and verify no firewall is blocking 8080.
- **GSM port permission denied** — add the service user to `dialout`:
  `sudo usermod -aG dialout pi`, then re-login or restart the service.
- **Modem not responding** — try a different `GSM_BAUD`, confirm the SIM
  is unlocked (no PIN), and run `scripts/test_gsm.sh` to see the raw
  modem response.
- **Duplicate SOS not sending SMS again** — this is intentional. Look at
  `gateway_events` for `event_type='duplicate_sos'`. To force a resend,
  use a new `id` value.
- **Bad JSON after !SOS** — the gateway logs `invalid_sos` and keeps
  running. Inspect the message payload; the parser requires standard JSON
  (double-quoted strings, no trailing commas).
- **Database locked** — the gateway uses WAL mode; a stuck process is
  rare. If it happens, stop the service, then `rm neplink_gateway.db-wal
  neplink_gateway.db-shm` and restart.

## Project layout

```
neplink_gateway/
├── README.md
├── requirements.txt
├── .env.example
├── src/
│   ├── __init__.py
│   ├── main.py              # entrypoint and central pipeline
│   ├── config.py            # .env / env-var loader
│   ├── models.py            # Pydantic SOS model + API request models
│   ├── bitchat_bridge.py    # stdin bridge + RealBitchatReceiver placeholder
│   ├── sos_parser.py        # !SOS prefix detection, parsing, SMS formatting
│   ├── sms_gateway.py       # AT-command modem driver + simulation
│   ├── storage.py           # SQLite tables and queries
│   ├── api_server.py        # FastAPI app
│   └── logger.py            # console + DB logging
├── scripts/
│   ├── install.sh
│   ├── run_gateway.sh
│   ├── simulate_bitchat_sos.sh
│   └── test_gsm.sh
└── systemd/
    └── neplink-gateway.service
```
