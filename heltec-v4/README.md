# Heltec V4: brug van BLE naar LoRaWAN

```
Pico W (code.py) --BLE (GATT)--> Heltec WiFi LoRa 32 V4 --LoRaWAN--> gateway --> TTN (wn-lora) --> ThingSpeak
```

De Heltec V4 doet het werk van de Raspberry Pi met de RFM95W. Hij verbindt over BLE met de Pico (`PicoLux`), leest de lux en het bodemvocht en zendt ze om de 3 minuten uit over LoRaWAN (ABP, EU868, SF7). BLE en de LoRa-radio (SX1262) zitten op hetzelfde bord, dus er zijn geen losse draden nodig. De code is MicroPython.

## Bestanden

| Bestand | Wat |
|---|---|
| `main.py` | de brug zelf; start vanzelf als de V4 stroom krijgt |
| `ble_gatt.py` | GATT-client: zoekt de Pico op naam, verbindt en leest de kenmerken |
| `payload.py` | zet de meetwaarden in 8 bytes |
| `lorawan.py` | maakt het LoRaWAN-bericht: versleutelen met de AppSKey, kop, MIC met de NwkSKey |
| `sx1262.py` | stuurt de LoRa-radio van de V4 aan |
| `config_voorbeeld.py` | de instellingen; kopieer naar `config.py` en vul de sleutels in |
| `ttn_decoder.js` | payload formatter voor TTN |
| `test_ble.py` | vindt de V4 de Pico? Leest één keer en zendt niets uit |

## Installeren

1. Zet MicroPython op de V4: firmware `ESP32_GENERIC_S3` (wij gebruiken v1.29.0) van micropython.org. Met esptool: `erase-flash` en daarna `write-flash 0 <firmware>.bin` met `--chip esp32s3`. De V4 gaat via USB-C vanzelf in uploadmodus.
2. Kopieer `config_voorbeeld.py` naar `config.py` en vul `DEVADDR`, `NWKSKEY` en `APPSKEY` in. `config.py` gaat niet op GitHub.
3. Zet `main.py`, `ble_gatt.py`, `payload.py`, `lorawan.py`, `sx1262.py` en `config.py` op de V4 (Thonny: rechtsklik op het bestand, "Upload to /").
4. Schroef de antenne op de LoRa-aansluiting voor de V4 zendt (zie verder).
5. Druk op RST. In de Shell verschijnt `Brug gestart`, dan `Verbonden met PicoLux` en daarna om de 3 minuten een regel `LoRa ... op 868.1 MHz`.

Eerst alleen BLE testen, zonder iets uit te zenden: `test_ble.py` uitvoeren in Thonny.

## Wat de brug van de Pico verwacht

De Pico draait `code.py` uit de hoofdmap van de repo. De brug zoekt de naam `PicoLux` en leest de kenmerken op UUID.

| | UUID | Inhoud |
|---|---|---|
| Service | `12345678-1234-5678-1234-56789abcdef0` | |
| Lux | `12345678-1234-5678-1234-56789abcdef1` | tekst, bv. `b"123.3"` |
| Bodemvocht | `12345678-1234-5678-1234-56789abcdef2` | tekst in %, bv. `b"45.3"` |

De Pico adverteert alleen als er niemand mee verbonden is. Hangt nRF Connect op een gsm aan de Pico, dan vindt de V4 hem niet. Verbreek eerst die verbinding.

## Het LoRa-bericht

8 bytes, big-endian:

| Bytes | Waarde | Veld in TTN en ThingSpeak |
|---|---|---|
| 0-1 | bodemvocht in %, x100 | `field1` |
| 2-3 | licht in lux | `field2` |
| 4-5 | temperatuur in °C, x100 (int16) | `field3` |
| 6-7 | luchtdruk in hPa, x10 | `field4` |

De eerste 4 bytes zijn hetzelfde als bij de Pi (verslag, 4.3). Bytes 4-7 zijn voor een BME280; met de Pico van `code.py` staan daar `7FFF` en `FFFF` ("geen waarde") en slaat de decoder ze over. In ThingSpeak komen dus `field1` en `field2` binnen, zoals afgesproken.

## The Things Network

Application `wn-lora`, end device `esp32-abp`: ABP, frequentieplan Europe 863-870 MHz, LoRaWAN 1.0.2, "Resets frame counters" aan. De decoder (`ttn_decoder.js`) staat op het device zelf.

## Goed om te weten

- **Antenne.** De V4 heeft twee aansluitingen: één voor LoRa en één voor 2,4 GHz. Op de verkeerde komt er bijna niets uit. De antenne uit het doosje van de V4 hoort op de LoRa-aansluiting.
- **Zendvermogen.** In Europa mag op 868 MHz hoogstens 14 dBm. Na de SX1262 zit op de V4.3 nog een versterkerchip (KCT8103L, ongeveer 13 dB); `sx1262.py` rekent dat om en weigert meer dan 14 dBm. Een V4.2 heeft een andere versterkerchip: daarvoor klopt het zenden niet.
- **Fair use.** TTN vraagt hoogstens 30 s zendtijd per dag per toestel. Eén bericht op SF7 duurt ongeveer 63 ms. Daarom `INTERVAL_S = 180`; voor een korte demo mag het lager.
- **ThingSpeak** aanvaardt hoogstens één update per 15 s.

## Getest (7/12)

| Wat | Stand |
|---|---|
| Pico leest, V4 ontvangt over BLE en zendt over LoRaWAN | werkt |
| Bericht ontvangen door een tweede radio (RFM95): CRC, adres en MIC juist | werkt |
| Aankomst in TTN Live data via een eigen testgateway met één kanaal, decoder juist | werkt |
| De brug start vanzelf na stroom of RST | werkt |
| `code.py` (`PicoLux`) samen met de V4 | naam, UUID's en formaat passen; nog niet samen getest |
| Via de gateway op school | nog niet getest |
| ThingSpeak met echte metingen | nog niet getest |
| De Pico en de sensoren van Roeland (BH1750, bodemvocht) | werken (getest door Roeland); samen met de V4 nog niet getest |
