# Verslag Lab LoRa & BLE — van sensor tot cloud

**Vak:** Wireless Networks — Thomas More
**Team:** Mo · Roeland · Jonathan
**Datum:** _TODO_

> **Hoe dit bestand gebruiken:** wat nog moet ingevuld worden staat in een blok
> `> TODO (wie): …`. Haal die blokken weg zodra het stuk klaar is. Doel: 2–4 pagina's als PDF.

---

## 1. Doel

We meten bodemvochtigheid en lichtsterkte met sensoren op een Raspberry Pi Pico W. De Pico stuurt
de metingen via **Bluetooth Low Energy (BLE)** naar een smartphone en naar een **Heltec WiFi LoRa 32 V4**.
Die brug stuurt ze via **LoRaWAN** naar **The Things Network (TTN)**, dat ze doorstuurt naar
**ThingSpeak**. Een dashboard in **Grafana Cloud** toont de metingen live.

## 2. Architectuur

```mermaid
flowchart LR
    S[Sensoren<br/>BH1750 lux<br/>+ bodemvocht] -->|I²C / ADC| P[Pico W<br/>MicroPython]
    P -->|BLE GATT| PH[Smartphone<br/>app]
    P -->|BLE GATT| H[Heltec V4<br/>ESP32-S3 + SX1262]
    H -.->|LoRaWAN 868 MHz| GW[Gateway<br/>TTN, eu1]
    GW -->|internet| TTN[The Things Network<br/>payload decoder]
    TTN -->|webhook HTTP| TS[ThingSpeak]
    TS -->|REST API| D[Grafana Cloud<br/>dashboard]
```

| Stap | Van → naar | Technologie | Wat gebeurt er |
|---|---|---|---|
| 1 | Sensor → Pico | I²C (BH1750), ADC (bodemvocht) | Pico leest de waarden om de 5 s uit |
| 2 | Pico → smartphone / Heltec | BLE (GATT) | Pico adverteert als `PicoLux`; de client leest de kenmerken |
| 3 | Heltec → gateway | LoRaWAN (ABP, EU868, SF7) | De brug verpakt de waarden in 8 bytes, om de 3 minuten |
| 4 | Gateway → TTN | Internet | Gateway stuurt het pakket door naar TTN |
| 5 | TTN → ThingSpeak | HTTP webhook | TTN decodeert de bytes en stuurt `field1`/`field2` door |
| 6 | ThingSpeak → Grafana | REST API (JSON) | Grafana haalt elke minuut de metingen op en toont ze |

**Waarom een Heltec V4 in plaats van de Raspberry Pi + RFM95W uit de les?** Op de V4 zitten BLE en
een LoRa-radio (SX1262) op hetzelfde bord: geen losse bedrading tussen Pi en radio, en het bord start
de brug vanzelf zodra het stroom krijgt. De Pi-route (TinyLoRa, device `pi-abp`) blijft als reserve
geregistreerd in TTN.

## 3. Gebruikte hardware

| Component | Rol | Aansluiting |
|---|---|---|
| Raspberry Pi Pico W | Leest sensoren, BLE-peripheral (GATT-server) | — |
| BH1750 lichtsensor | Lichtsterkte (lux) | I²C0: SDA = GP0, SCL = GP1, adres `0x23` |
| Analoge bodemvochtsensor | Bodemvochtigheid (%) | AOUT → GP26 (ADC0), VCC → 3V3, GND → AGND |
| Heltec WiFi LoRa 32 V4 | BLE-client en LoRaWAN-zender (ESP32-S3 + SX1262) | antenne op de LoRa-aansluiting |
| TTN-gateway (lab) | Ontvangt LoRa en stuurt door naar TTN | — |

**Figuur 1 — Bekabeling Pico + sensoren**

![Bekabeling Pico](diagrams/pico_breadboard.svg)

## 4. Software en implementatie

### 4.1 Pico W — sensoren uitlezen en BLE (MicroPython)

De Pico leest elke 5 seconden beide sensoren uit en zet elke waarde als tekst (bv. `b"45.3"`) in een
eigen BLE-kenmerk met `read` en `notify` (bibliotheek `aioble`). Na een verbreking adverteert hij
meteen opnieuw.

- **Licht:** BH1750 in continuous high-resolution mode, `lux = raw / 1.2`.
- **Bodemvocht:** de ADC geeft een 16-bit waarde (`read_u16()`). Die wordt met twee
  kalibratiewaarden omgezet naar procent en begrensd op 0–100 %:
  `% = (DRY − raw) / (DRY − WET) × 100`, met `DRY = 50000` (sensor in de lucht) en `WET = 17100` (in water).
  Hoe natter, hoe lager de spanning, vandaar `DRY − raw`.

| | UUID |
|---|---|
| Service | `12345678-1234-5678-1234-56789abcdef0` |
| Kenmerk lux | `12345678-1234-5678-1234-56789abcdef1` |
| Kenmerk bodemvocht | `12345678-1234-5678-1234-56789abcdef2` |

```python
def read_moisture():
    raw = analog_sensor.read_u16()
    percent = (DRY - raw) / (DRY - WET) * 100
    return raw, max(0, min(100, percent))
```

> TODO (Roeland): bevestigen dat DRY/WET echt gemeten zijn (de code zegt nog "replace with your measurements").

### 4.2 Smartphone — BLE uitlezen

> TODO (Roeland): welke app (bv. nRF Connect) + screenshot van de twee waarden in de app.

### 4.3 Heltec V4 — brug van BLE naar LoRaWAN (MicroPython)

De V4 is BLE-central: hij zoekt de Pico op naam (`PicoLux`), verbindt en leest de kenmerken op UUID
(`ble_gatt.py`). Om de 3 minuten verpakt hij de waarden in één LoRaWAN-bericht (`payload.py`) en
zendt het uit (`lorawan.py`, `sx1262.py`). Het LoRaWAN-frame bouwen we zelf: de payload wordt
versleuteld met de AppSKey (AES), daarna komt de kop erbij en een MIC (AES-CMAC) met de NwkSKey.
Details en installatie: [`heltec-v4/README.md`](../heltec-v4/README.md).

Het bericht is **8 bytes**, big-endian:

| Bytes | Waarde | Codering | Veld |
|---|---|---|---|
| 0–1 | Bodemvocht (%) | `× 100`, uint16 | `field1` |
| 2–3 | Licht (lux) | geheel getal, **zonder ×100** | `field2` |
| 4–5 | Temperatuur (°C) | `× 100`, int16 | `field3` (reserve, BME280) |
| 6–7 | Luchtdruk (hPa) | `× 10`, uint16 | `field4` (reserve, BME280) |

Een sensor die er niet is krijgt `0xFFFF` (`0x7FFF` bij temperatuur) en wordt door de decoder overgeslagen.
Lux gaat niet ×100: de BH1750 meet tot ±54 600 lux, en `655 × 100` past al niet meer in 2 bytes.

```python
struct.pack(">HHhH",
    GEEN if vocht is None else _begrens(vocht * 100, 0, 10000),
    GEEN if lux is None else _begrens(lux, 0, 65534),
    GEEN_TEMP if temp is None else _begrens(temp * 100, -32768, 32766),
    GEEN if druk is None else _begrens(druk * 10, 0, 65534))
```

Het zendvermogen staat op 14 dBm, het Europese maximum op 868 MHz. Na de SX1262 zit op de V4 nog
een versterker (±13 dB); `sx1262.py` rekent dat om en weigert meer dan 14 dBm.

### 4.4 The Things Network

| Instelling | Waarde |
|---|---|
| Cluster | eu1 (The Things Stack Sandbox) |
| Organisatie / applicatie | *WT - Wireless Networks* / `wn-lora` |
| End devices | `esp32-abp` (Heltec V4), `pi-abp` (reserve: Pi + RFM95W) |
| Activatie | ABP (Activation By Personalization) |
| LoRaWAN-versie | 1.0.2, Regional Parameters RP001 1.0.2 rev B |
| Frequentieplan | Europe 863-870 MHz (SF9 for RX2) |
| Frame counters | *Resets frame counters* aan |

**Waarom ABP en niet OTAA?** OTAA vereist dat het toestel een *join accept* kan ontvangen en verwerken.
Onze zenders (TinyLoRa op de Pi, en de eigen MicroPython-code op de V4) doen alleen uplink. Voor OTAA in
MicroPython vonden we geen betrouwbare bibliotheek; daarvoor zou de code in C moeten.

**Payload decoder** (`heltec-v4/ttn_decoder.js`, werkt voor 4 bytes van de Pi én 8 bytes van de V4):

```js
function decodeUplink(input) {
  var b = input.bytes;
  if (b.length < 4) return { errors: ["expected 4 or 8 bytes, got " + b.length] };
  var data = {};
  var vocht = (b[0] << 8) | b[1];
  var lux = (b[2] << 8) | b[3];
  if (vocht !== 0xffff) data.field1 = vocht / 100;
  if (lux !== 0xffff) data.field2 = lux;
  // bytes 4-7: temperatuur (field3) en luchtdruk (field4), zie het volledige bestand
  return { data: data };
}
```

De namen `field1` en `field2` zijn bewust gekozen: de ThingSpeak-integratie van TTN verwacht precies die namen.

### 4.5 Dashboard

**ThingSpeak.** Kanaal `3609682` met *Field 1* = bodemvocht (%) en *Field 2* = licht (lux). In TTN staat
een **Webhook → ThingSpeak** met het Channel ID en de Write API Key: elk gedecodeerd bericht komt
automatisch in het kanaal en wordt bewaard.

**Grafana Cloud.** Het eigenlijke dashboard draait in Grafana Cloud. De plugin **Infinity** leest de
ThingSpeak REST API (`/channels/3609682/feeds.json`); de Read API Key zit versleuteld in de instellingen
van die databron (als query-parameter `api_key`), niet in het dashboard zelf. Het dashboard ververst
elke minuut en staat als JSON in de repo ([`grafana/wn-lora-dashboard.json`](../grafana/wn-lora-dashboard.json)):

| Rij | Panelen |
|---|---|
| Boven | Datapad (Pico → BLE → Heltec → LoRaWAN → TTN → ThingSpeak → Grafana) |
| Kerncijfers | Meter bodemvocht (rood = droog, groen = goed, blauw = nat) · licht nu met trendlijn · tijd sinds het laatste LoRa-bericht · aantal ontvangen berichten |
| Verloop | Grafiek bodemvocht met een rode zone onder 20 % · grafiek licht · telkens min/gemiddelde/max |
| Onder | Tabel met de laatste 15 berichten, met balkjes per waarde |

**Publieke link (alleen lezen, geen account nodig):**
<https://scarletcougar2036.grafana.net/public-dashboards/14bb5b8bacdd4c33ab8bd8b1069b03fa>

> TODO (Mo): screenshot van het Grafana-dashboard met echte metingen → `images/grafana-dashboard.png`.

## 5. Testen

**TTN → ThingSpeak, zonder hardware.** Met *Simulate uplink* in TTN (End device → Messaging):

| Tijd | Payload (hex) | Gedecodeerd | Resultaat |
|---|---|---|---|
| 11:36 | `11 D7 01 F4` | — (nog geen decoder) | ❌ *Fail to send webhook* |
| 11:39 | `11 D7 01 F4` | `field1: 45.67, field2: 500` | ✅ in ThingSpeak |
| 11:41 | `0F A0 03 E8` | `field1: 40, field2: 1000` | ✅ in ThingSpeak |

![TTN Live data](images/ttn-live-data.png)

*Figuur 2 — TTN Live data: eerst faalt de webhook (geen decoder), daarna komen de waarden gedecodeerd binnen.*

![ThingSpeak grafieken](images/thingspeak-charts.png)

*Figuur 3 — ThingSpeak: de gesimuleerde waarden in de grafieken.*

**Brug (Heltec V4).**

| Wat | Resultaat |
|---|---|
| Pico leest, V4 ontvangt over BLE en zendt over LoRaWAN | ✅ |
| Bericht ontvangen door een tweede radio (RFM95): CRC, adres en MIC juist | ✅ |
| Aankomst in TTN Live data via een testgateway met één kanaal, decoder juist | ✅ |
| Brug start vanzelf na stroom of RST | ✅ |
| Pico van Roeland (`code.py`) + V4 samen, via de gateway op school, tot in ThingSpeak | _TODO_ |

> TODO (allen): end-to-end test met de echte opstelling — screenshot van een echt pakket in TTN
> (met RSSI/SNR van de gateway) en van het dashboard. Wis vóór die test de gesimuleerde punten in
> ThingSpeak (Channel Settings → Clear Channel).

## 6. Problemen en oplossingen

| Probleem | Oorzaak | Oplossing |
|---|---|---|
| *Fail to send webhook* naar ThingSpeak | Geen payload decoder actief → TTN had enkel ruwe bytes, geen `field1`/`field2` | Custom JavaScript-decoder toegevoegd (4.4) |
| Na herstart worden pakketten genegeerd | Met ABP begint de zender de frame counter opnieuw bij 0; TTN ziet dat als replay | *Resets frame counters* aan in TTN; de V4 bewaart de teller ook in `teller.txt` |
| Lux past niet in 2 bytes bij ×100 | `655 lux × 100 > 65535` | Lux als geheel getal sturen |
| OTAA niet haalbaar | Zenders doen alleen uplink; geen MicroPython-bibliotheek met join | ABP |
| Pico crashte bij opstarten | `ADC` werd gebruikt maar niet geïmporteerd | `from machine import Pin, I2C, ADC` |
| Pico niet meer vindbaar na een verbinding | Na verbreken wachtte de code een uur (`sleep(3600)`) | `await connection.disconnected()`, daarna opnieuw adverteren |
| V4 vindt de Pico niet | De Pico adverteert niet zolang de gsm (nRF Connect) verbonden is | Eerst de gsm loskoppelen |
| Bijna geen bereik | Antenne op de 2,4 GHz-aansluiting in plaats van LoRa | Antenne op de LoRa-aansluiting |
| TTN fair use | Max. 30 s zendtijd per dag per toestel; één bericht van 8 bytes op SF7 duurt ±63 ms | Interval 180 s (±29 s per dag) |
| ThingSpeak negeert snelle updates | Gratis account: max. 1 update per 15 s | Interval ruim boven 15 s |

## 7. Besluit

> TODO (allen): 3–5 zinnen. Wat werkt, wat zouden we anders doen (bv. OTAA in C, BLE-notify i.p.v.
> uitlezen, beide waarden in één kenmerk).

## Bronnen

- Lesslides *Wireless Networks — Lab: Lora* (Thomas More)
- The Things Stack documentatie: <https://www.thethingsindustries.com/docs/>
- ThingSpeak REST API: <https://www.mathworks.com/help/thingspeak/>
- Code: deze repository (`code.py` voor de Pico, `heltec-v4/` voor de brug, `grafana/` voor het dashboard)
