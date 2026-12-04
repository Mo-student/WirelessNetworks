# Verslag Lab LoRa & BLE — van sensor tot cloud

**Vak:** Wireless Networks — Thomas More
**Team:** Mo · Roeland · _TODO: naam 3_
**Datum:** _TODO_

> **Hoe dit bestand gebruiken:** alles wat nog moet ingevuld worden staat in een blok
> `> TODO (wie): …`. Haal die blokken weg zodra het stuk klaar is. Doel: 2–4 pagina's als PDF.

---

## 1. Doel

We meten bodemvochtigheid en lichtsterkte met sensoren op een Raspberry Pi Pico W. De Pico stuurt
de metingen via **Bluetooth Low Energy (BLE)** naar een smartphone en naar een Raspberry Pi. De Pi
stuurt ze via **LoRaWAN** naar **The Things Network (TTN)**, dat ze doorstuurt naar een online
dashboard in **ThingSpeak**.

## 2. Architectuur

```mermaid
flowchart LR
    S[Sensoren<br/>BH1750 lux<br/>+ bodemvocht] -->|I²C / ADC| P[Pico W<br/>MicroPython]
    P -->|BLE notify| PH[Smartphone<br/>app]
    P -->|BLE notify| PI[Raspberry Pi 3B+]
    PI -->|SPI| R[RFM95W<br/>868 MHz]
    R -.->|LoRa radio| GW[Gateway<br/>TTN, eu1]
    GW -->|internet| TTN[The Things Network<br/>payload decoder]
    TTN -->|webhook HTTP| TS[ThingSpeak<br/>dashboard]
```

| Stap | Van → naar | Technologie | Wat gebeurt er |
|---|---|---|---|
| 1 | Sensor → Pico | I²C (BH1750), ADC (bodemvocht) | Pico leest de waarden uit |
| 2 | Pico → smartphone / Pi | BLE (GATT notify) | Pico adverteert als `PicoLux`, client leest de waarde |
| 3 | Pi → gateway | LoRaWAN (ABP, EU868) | Pi verpakt de 2 waarden in 4 bytes en verstuurt die |
| 4 | Gateway → TTN | Internet | Gateway stuurt het pakket door naar TTN |
| 5 | TTN → ThingSpeak | HTTP webhook | TTN decodeert de bytes en stuurt `field1`/`field2` door |

## 3. Gebruikte hardware

| Component | Rol | Aansluiting |
|---|---|---|
| Raspberry Pi Pico W | Leest sensoren, BLE-peripheral | — |
| BH1750 lichtsensor | Lichtsterkte (lux) | I²C0: SDA = GP0, SCL = GP1, adres `0x23` |
| Analoge bodemvochtsensor | Bodemvochtigheid (%) | AOUT → GP26 (ADC0), VCC → 3V3, GND → AGND |
| Raspberry Pi 3B+ | BLE-client en LoRa-zender | — |
| RFM95W (868 MHz) | LoRa-radio | SPI + CS = D5, IRQ = D6, RST = D4 |
| TTN-gateway (lab) | Ontvangt LoRa en stuurt door naar TTN | — |

**Figuur 1 — Bekabeling Pico + sensoren**

![Bekabeling Pico](diagrams/pico_breadboard.svg)

**Figuur 2 — Bekabeling Raspberry Pi + RFM95W**

> TODO (Roeland): `diagrams/pi_breadboard.svg` toevoegen en deze TODO vervangen door een
> afbeeldingsregel, net zoals bij Figuur 1 (zonder backticks ervoor/erachter).

## 4. Software en implementatie

### 4.1 Pico W — sensoren uitlezen en BLE (MicroPython)

De Pico leest elke 5 seconden beide sensoren uit en zet elke waarde als tekst in een eigen
BLE-characteristic met `read` en `notify` (bibliotheek `aioble`).

- **Licht:** BH1750 in continuous high-resolution mode, `lux = raw / 1.2`.
- **Bodemvocht:** de ADC geeft een 16-bit waarde (`read_u16()`). Die wordt met twee
  kalibratiewaarden omgezet naar procent en begrensd op 0–100 %:
  `% = (DRY − raw) / (DRY − WET) × 100`, met `DRY = 50000` (sensor in de lucht) en `WET = 17100` (in water).
  Hoe natter, hoe lager de spanning, vandaar `DRY − raw`.

| | UUID |
|---|---|
| Service | `12345678-1234-5678-1234-56789abcdef0` |
| Characteristic lux | `12345678-1234-5678-1234-56789abcdef1` |
| Characteristic bodemvocht | `12345678-1234-5678-1234-56789abcdef2` |

```python
def read_moisture():
    raw = analog_sensor.read_u16()
    percent = (DRY - raw) / (DRY - WET) * 100
    return raw, max(0, min(100, percent))

analog_characteristic.write("{:.1f}".format(moisture).encode(), send_update=True)
```

> TODO (Roeland): bevestigen dat DRY/WET echt gemeten zijn (de code zegt nog "replace with your measurements").

### 4.2 Smartphone — BLE uitlezen

> TODO (Roeland/naam 3): welke app (bv. nRF Connect), screenshot van de waarde in de app.

### 4.3 Raspberry Pi — BLE-client en LoRa-zender (Python)

> TODO (Roeland): welke BLE-bibliotheek op de Pi (bv. `bleak`), hoe de Pi verbindt met `PicoLux`
> en de notificaties ontvangt. Codefragment.

De LoRa-zender is gebaseerd op het voorbeeld uit de les (Adafruit Blinka + `adafruit-circuitpython-tinylora` 2.2.6,
regio EU). De twee meetwaarden worden in **4 bytes** verpakt:

| Bytes | Waarde | Codering | Bereik |
|---|---|---|---|
| 0–1 | Bodemvocht (%) | `int(vocht × 100)` | 0–100,00 % → 0–10000 |
| 2–3 | Licht (lux) | `int(lux)`, **zonder ×100** | 0–65535 lux |

```python
moist = int(moisture * 100)
lux = int(lux)
data[0] = (moist >> 8) & 0xff
data[1] = moist & 0xff
data[2] = (lux >> 8) & 0xff
data[3] = lux & 0xff
lora.send_data(data, len(data), lora.frame_counter)
```

Lux wordt niet ×100 gedaan: de BH1750 meet tot ~54 600 lux, en `655 × 100` past al niet meer in 2 bytes.

### 4.4 The Things Network

| Instelling | Waarde |
|---|---|
| Cluster | eu1 (The Things Stack Sandbox) |
| Organisatie / applicatie | *WT - Wireless Networks* / `wn-lora` |
| End device | `pi-abp` |
| Activatie | ABP (Activation By Personalization) |
| LoRaWAN-versie | 1.0.2, Regional Parameters RP001 1.0.2 rev B |
| Frequentieplan | Europe 863-870 MHz (SF9 for RX2) |
| Frame counters | *Resets frame counters* aan |

**Waarom ABP en niet OTAA?** OTAA vereist dat het toestel een *join accept* kan ontvangen. TinyLoRa
kan alleen versturen (uplink), dus op de Pi is enkel ABP mogelijk. Voor OTAA op de Pico vonden we geen
betrouwbare MicroPython-bibliotheek voor de SX127x-chip; daarvoor zou de code in C moeten.

**Payload decoder** (Payload formatters → Uplink → Custom JavaScript):

```js
function decodeUplink(input) {
  var b = input.bytes;
  if (b.length < 4) return { errors: ["expected 4 bytes, got " + b.length] };
  return {
    data: {
      field1: ((b[0] << 8) | b[1]) / 100, // bodemvocht (%)
      field2: (b[2] << 8) | b[3]          // licht (lux)
    }
  };
}
```

De namen `field1` en `field2` zijn bewust gekozen: de ThingSpeak-integratie van TTN verwacht precies die namen.

### 4.5 Dashboard — ThingSpeak

- ThingSpeak-kanaal `3609682` met **Field 1** = *Soil moisture (%)* en **Field 2** = *Light (lux)*.
- In TTN: **Webhooks → ThingSpeak** met het Channel ID en de Write API Key. Elk gedecodeerd bericht
  wordt automatisch naar het kanaal gestuurd.
- Het kanaal is gedeeld (alleen lezen) zodat het team en de docent mee kunnen kijken.

> TODO (Mo): link naar het publieke kanaal + eventuele widgets (gauge, numeric display) of Grafana.

## 5. Testen

Vóór de hardware klaar was, hebben we de keten **TTN → ThingSpeak** getest met *Simulate uplink*
in TTN (End device → Messaging):

| Tijd | Payload (hex) | Gedecodeerd | Resultaat |
|---|---|---|---|
| 11:36 | `11 D7 01 F4` | — (nog geen decoder) | ❌ *Fail to send webhook* |
| 11:39 | `11 D7 01 F4` | `field1: 45.67, field2: 500` | ✅ in ThingSpeak |
| 11:41 | `0F A0 03 E8` | `field1: 40, field2: 1000` | ✅ in ThingSpeak |

![TTN Live data](images/ttn-live-data.png)

*Figuur 3 — TTN Live data: eerst faalt de webhook (geen decoder), daarna komen de waarden gedecodeerd binnen.*

![ThingSpeak grafieken](images/thingspeak-charts.png)

*Figuur 4 — ThingSpeak: de gesimuleerde waarden in de grafieken.*

> TODO (allen): end-to-end test met echte hardware — screenshot van een echt pakket in TTN
> (met RSSI/SNR van de gateway) en van de echte metingen in ThingSpeak. Daarna de testdata
> wissen in ThingSpeak (Channel Settings → Clear Channel).

## 6. Problemen en oplossingen

| Probleem | Oorzaak | Oplossing |
|---|---|---|
| *Fail to send webhook* naar ThingSpeak | Geen payload decoder actief → TTN had enkel ruwe bytes, geen `field1`/`field2` | Custom JavaScript-decoder toegevoegd (zie 4.4) |
| Na herstart van de Pi worden pakketten genegeerd | Met ABP begint TinyLoRa de frame counter opnieuw bij 0; TTN ziet dat als een replay | *Resets frame counters* aangezet in TTN |
| Lux past niet in 2 bytes bij ×100 | `655 lux × 100 > 65535` | Lux als geheel getal sturen, zonder ×100 |
| OTAA niet mogelijk | TinyLoRa ondersteunt geen downlink/join; geen MicroPython-lib voor SX127x | ABP gebruikt |
| ThingSpeak negeert snelle updates | Gratis account: max. 1 update per 15 s | Zendinterval ≥ 15 s |
| TTN fair use | Max. 30 s airtime per dag per toestel. Een pakket van 17 bytes op SF7/125 kHz duurt ±51 ms, dus elke 15 s ≈ 296 s per dag | Voor de demo is 15 s oké; voor continu gebruik een interval van ≥ 2,5 minuten |
| BLE-waarde komt niet automatisch binnen | `write()` zonder `send_update=True` stuurt geen notify | _TODO (Roeland): bevestigen dat dit opgelost is_ |

> TODO (Roeland/naam 3): problemen met de hardware (SPI, CE0/CE1 busy, BLE-verbinding, …).

## 7. Besluit

> TODO (allen): 3–5 zinnen. Wat werkt, wat zouden we anders doen (bv. OTAA in C, langer interval
> voor fair use, beide sensoren in één BLE-characteristic).

## Bronnen

- Lesslides *Wireless Networks — Lab: Lora* (Thomas More)
- The Things Stack documentatie: <https://www.thethingsindustries.com/docs/>
- ThingSpeak: <https://thingspeak.com/>
- Code: deze repository (`code.py` voor de Pico)
