# TTN keys for the Pi (LoRa, ABP)

Hey Roeland 👋 — these are the keys the Raspberry Pi needs to send data over LoRa to The Things Network (TTN). The device is already registered in TTN, so you only have to paste these into the Pi script.

## 1. Paste these into the Pi script

In the TTN transmitter script from the slides (slide 17), replace the three lines with the zeros (`devaddr`, `nwkey`, `app`) with these:

```python
# TTN Device Address, 4 Bytes, MSB
devaddr = bytearray([0x26, 0x0B, 0x77, 0xE9])

# TTN Network Key (NwkSKey), 16 Bytes, MSB
nwkey = bytearray([0x30, 0x90, 0x38, 0x77, 0x48, 0x0D, 0xBB, 0xCB,
                   0x86, 0xE0, 0x4D, 0x25, 0x05, 0x49, 0x4C, 0xC9])

# TTN Application Key (AppSKey), 16 Bytes, MSB
app = bytearray([0x4E, 0xAC, 0x8B, 0xEB, 0x9A, 0x85, 0x49, 0x82,
                 0x98, 0xD1, 0xB8, 0x18, 0xF1, 0xFC, 0x35, 0x38])
```

Keep `country='EU'` in `TTN(...)` as it is.

## 2. How to pack the sensor data (4 bytes)

TTN decodes the 4 bytes the Pi sends like this, so please send them in exactly this order:

| Bytes | Value | How to encode |
|---|---|---|
| 0–1 | Soil moisture (%) | `int(moisture * 100)` → e.g. 45.67 % becomes 4567 |
| 2–3 | Light (lux, from the BH1750 via BLE) | `int(lux)` → whole number, **no ×100** (lux goes way above 655) |

```python
moist = int(moisture * 100)   # 0–100 % -> 0–10000
lux   = int(lux)              # 0–65535

data[0] = (moist >> 8) & 0xff
data[1] = moist & 0xff
data[2] = (lux >> 8) & 0xff
data[3] = lux & 0xff
```

If you want a different format, tell Mo so the TTN decoder can be changed to match.

## 3. Good to know

- **Where it shows up:** TTN console → cluster **eu1** → application **`wn-lora`** → device **`pi-abp`** → *Live data*. Every packet the gateway receives shows up there as `field1` (moisture) and `field2` (light).
- **You have to be near the lab's LoRa gateway**, otherwise nothing arrives.
- **Restarting the script is fine:** TTN is set to accept the frame counter starting at 0 again.
- **Nothing shows up?** Check the keys for typos, check that SPI is enabled, and check the wiring (CS = D5, IRQ = D6, RST = D4 as in the slides).
- **Don't put these keys anywhere public** (the report, a public repo). This repo is private, so it's fine here.

## Device details (for reference)

| | |
|---|---|
| Network | The Things Network, cluster eu1 |
| Application ID | `wn-lora` (owned by org *WT - Wireless Networks*) |
| End device ID | `pi-abp` |
| Activation | ABP (Activation By Personalization) |
| LoRaWAN version | 1.0.2, RP001 1.0.2 rev B |
| Frequency plan | Europe 863-870 MHz (SF9 for RX2) |
| DevEUI | `70 B3 D5 7E D0 07 A4 D0` (not needed in the script) |
