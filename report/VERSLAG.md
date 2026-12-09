# Verslag Lab BLE & LoRa — van sensor tot cloud

**Vak:** Wireless Networks — Thomas More  ·  **Team:** Mo · Roeland · Jonathan  ·  **Datum:** _TODO_

> Open punten staan in blokken `> TODO (wie): …`. Haal ze weg zodra ze klaar zijn.

## 1. Inleiding

We meten bodemvochtigheid en lichtsterkte met een Raspberry Pi Pico W. De Pico stuurt de metingen
via **Bluetooth Low Energy (BLE)** naar een smartphone en naar een **Heltec WiFi LoRa 32 V4**, die ze via
**LoRaWAN** naar **The Things Network (TTN)** stuurt. TTN zet ze door naar **ThingSpeak**, en een
dashboard in **Grafana Cloud** toont ze live.

## 2. Ontwerp

```mermaid
flowchart LR
    S[BH1750 + bodemvocht] -->|I²C / ADC| P[Pico W]
    P -->|BLE| PH[Smartphone]
    P -->|BLE| H[Heltec V4]
    H -.->|LoRaWAN 868 MHz| GW[Gateway]
    GW --> TTN[TTN]
    TTN -->|webhook| TS[ThingSpeak]
    TS -->|REST API| G[Grafana]
```

| Stap | Technologie | Wat gebeurt er |
|---|---|---|
| Sensor → Pico | I²C, ADC | Pico leest om de 5 s licht en bodemvocht |
| Pico → gsm / Heltec | BLE (GATT) | Pico adverteert als `PicoLux`; de client leest de waarden |
| Heltec → TTN | LoRaWAN (ABP, EU868, SF7) | Heltec stuurt om de 3 min een bericht van 8 bytes via de gateway |
| TTN → ThingSpeak | HTTP-webhook | TTN decodeert de bytes naar `field1`/`field2` en slaat ze op |
| ThingSpeak → Grafana | REST API | Grafana haalt elke minuut de metingen op |

**Heltec V4 in plaats van Raspberry Pi + RFM95W.** Op de V4 zitten BLE en een LoRa-radio (SX1262) op één
bord: geen losse bedrading en de brug start vanzelf bij stroom. De Pi-route blijft als reserve
geregistreerd in TTN.

## 3. Hardware en software

| Onderdeel | Rol | Software / aansluiting |
|---|---|---|
| Raspberry Pi Pico W | Leest sensoren, BLE-server | MicroPython, `aioble` |
| BH1750 | Licht (lux) | I²C0: SDA GP0, SCL GP1, adres `0x23` |
| Analoge bodemvochtsensor | Bodemvocht (%) | AOUT → GP26 (ADC0) |
| Heltec WiFi LoRa 32 V4 | BLE-client + LoRaWAN-zender | MicroPython, eigen LoRaWAN-code |
| Smartphone | BLE-test | _TODO (Roeland): naam app_ |
| TTN-gateway (school) | LoRa → internet | — |
| TTN, ThingSpeak, Grafana Cloud | Netwerkserver, opslag, dashboard | Webhook + Infinity-plugin |

![Bekabeling Pico](diagrams/pico_breadboard.svg)

*Figuur 1 — Bekabeling van de Pico met de twee sensoren.*

## 4. Implementatie

**Pico (BLE-server).** Elke sensor heeft een eigen BLE-kenmerk (`…def1` = lux, `…def2` = bodemvocht)
waarin de waarde als tekst staat, bv. `b"45.3"`. Het bodemvocht wordt uit de ADC berekend met twee
kalibratiepunten (droog in de lucht, nat in water):

```python
raw = analog_sensor.read_u16()
percent = max(0, min(100, (DRY - raw) / (DRY - WET) * 100))   # DRY = 50000, WET = 17100
```

> TODO (Roeland): bevestigen dat DRY/WET echt gemeten zijn.

**Smartphone.** _TODO (Roeland): 1 zin + screenshot van de twee waarden in de app._

**Heltec V4 (BLE → LoRaWAN).** De V4 zoekt de Pico op naam, verbindt en leest de kenmerken. Om de
3 minuten verpakt hij de waarden in 8 bytes: bodemvocht ×100, lux als geheel getal, en twee
reservevelden voor een BME280. Het LoRaWAN-frame bouwt de code zelf: versleutelen met de AppSKey,
MIC met de NwkSKey. Zendvermogen 14 dBm, het Europese maximum. Details: Bijlage B.

**The Things Network.** Applicatie `wn-lora`, end device `esp32-abp`, activatie **ABP**. OTAA was
niet haalbaar: daarvoor moet het toestel een *join accept* ontvangen, en onze MicroPython-code doet
alleen uplink. Een JavaScript-decoder zet de bytes om naar `field1` (bodemvocht) en `field2` (licht),
precies de namen die de ThingSpeak-webhook verwacht. Instellingen en decoder: Bijlage A.

**Dashboard.** Grafana Cloud leest de ThingSpeak-API via de plugin *Infinity*; de leessleutel zit
versleuteld in de databron, niet in het dashboard. Het dashboard toont een meter voor bodemvocht, het
licht met trendlijn, de tijd sinds het laatste LoRa-bericht, twee grafieken en de laatste berichten.
Publieke link: <https://scarletcougar2036.grafana.net/public-dashboards/14bb5b8bacdd4c33ab8bd8b1069b03fa>

> TODO (Mo): screenshot van het dashboard met echte metingen → `images/grafana-dashboard.png`.

## 5. Testen

| Test | Resultaat |
|---|---|
| TTN *Simulate uplink* zonder decoder | ❌ *Fail to send webhook* (zie 6) |
| TTN *Simulate uplink* met decoder (`11 D7 01 F4` → 45,67 % en 500 lux) | ✅ in ThingSpeak |
| Heltec leest een test-Pico over BLE en zendt over LoRaWAN; gecontroleerd met een tweede radio (CRC, adres, MIC) | ✅ |
| Pico van Roeland met beide sensoren (los getest) | ✅ |
| Heltec → testgateway → TTN, decoder juist | ✅ |
| ThingSpeak → Grafana | ✅ |
| Volledige keten met de gateway op school | _TODO_ |

![TTN Live data](images/ttn-live-data.png)

*Figuur 2 — TTN Live data: eerst faalt de webhook (geen decoder), daarna komen de waarden gedecodeerd binnen.*

> TODO (allen): test op school met de volledige keten. Screenshot van een echt pakket in TTN
> (met RSSI/SNR). Wis vooraf de testdata in ThingSpeak (Channel Settings → Clear Channel).

## 6. Problemen en oplossingen

| Probleem | Oorzaak | Oplossing |
|---|---|---|
| Webhook naar ThingSpeak faalde | Geen decoder → geen `field1`/`field2` | JavaScript-decoder in TTN |
| Pakketten genegeerd na herstart | Bij ABP begint de frame counter opnieuw bij 0 | *Resets frame counters* aan in TTN |
| Lux past niet in 2 bytes bij ×100 | 655 lux × 100 > 65 535 | Lux als geheel getal |
| Pico crashte bij opstarten | `ADC` niet geïmporteerd | Import toegevoegd |
| Heltec vond de Pico niet | Pico adverteert niet zolang de gsm verbonden is; na verbreken wachtte de code een uur | Gsm loskoppelen; meteen opnieuw adverteren |
| Bijna geen bereik | Antenne op de 2,4 GHz-aansluiting | Antenne op de LoRa-aansluiting |
| TTN fair use (30 s zendtijd/dag) | Eén bericht duurt ±63 ms | Interval van 3 minuten (±29 s/dag) |

## 7. Besluit

> TODO (allen): 3–5 zinnen. Wat werkt, wat zouden we anders doen (bv. OTAA in C, BLE-notify in plaats
> van uitlezen, beide waarden in één kenmerk).

## Bronnen

- Lesslides *Wireless Networks — Lab: Lora* en *Lab: BLE* (Thomas More)
- The Things Stack: <https://www.thethingsindustries.com/docs/>
- ThingSpeak: <https://www.mathworks.com/help/thingspeak/> · Grafana Infinity: <https://grafana.com/docs/plugins/yesoreyeram-infinity-datasource/>
- Code: <https://github.com/Mo-student/WirelessNetworks>

---

## Bijlage A — The Things Network

| Instelling | Waarde |
|---|---|
| Cluster | eu1 (The Things Stack Sandbox) |
| Organisatie / applicatie | *WT - Wireless Networks* / `wn-lora` |
| End devices | `esp32-abp` (Heltec V4), `pi-abp` (reserve: Pi + RFM95W) |
| Activatie / versie | ABP, LoRaWAN 1.0.2, RP001 1.0.2 rev B |
| Frequentieplan | Europe 863-870 MHz (SF9 for RX2) |
| Frame counters | *Resets frame counters* aan |
| Integratie | Webhook → ThingSpeak, kanaal `3609682` |

```js
function decodeUplink(input) {
  var b = input.bytes;
  if (b.length < 4) return { errors: ["expected 4 or 8 bytes, got " + b.length] };
  var data = {};
  var vocht = (b[0] << 8) | b[1];
  var lux = (b[2] << 8) | b[3];
  if (vocht !== 0xffff) data.field1 = vocht / 100;   // bodemvocht (%)
  if (lux !== 0xffff) data.field2 = lux;              // licht (lux)
  if (b.length >= 8) {
    var temp = (b[4] << 8) | b[5];
    var druk = (b[6] << 8) | b[7];
    if (temp !== 0x7fff) data.field3 = (temp > 0x7fff ? temp - 0x10000 : temp) / 100;
    if (druk !== 0xffff) data.field4 = druk / 10;
  }
  return { data: data };
}
```

## Bijlage B — LoRa-bericht van de Heltec (8 bytes, big-endian)

| Bytes | Waarde | Codering | Veld |
|---|---|---|---|
| 0–1 | Bodemvocht (%) | × 100, uint16 | `field1` |
| 2–3 | Licht (lux) | geheel getal, uint16 | `field2` |
| 4–5 | Temperatuur (°C) | × 100, int16 | `field3` (reserve) |
| 6–7 | Luchtdruk (hPa) | × 10, uint16 | `field4` (reserve) |

Een ontbrekende waarde wordt `0xFFFF` (`0x7FFF` bij temperatuur); de decoder slaat ze over.

```python
struct.pack(">HHhH",
    GEEN if vocht is None else _begrens(vocht * 100, 0, 10000),
    GEEN if lux is None else _begrens(lux, 0, 65534),
    GEEN_TEMP if temp is None else _begrens(temp * 100, -32768, 32766),
    GEEN if druk is None else _begrens(druk * 10, 0, 65534))
```
