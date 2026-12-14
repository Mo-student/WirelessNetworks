# Heltec V4: brug van BLE naar LoRaWAN

De Heltec WiFi LoRa 32 V4 leest over BLE de metingen van de Pico (bodemvocht en lux) en stuurt ze over LoRaWAN naar The Things Network. Van daar gaan ze naar ThingSpeak en het dashboard.

```
Pico + sensoren --BLE (GAP, GATT)--> Heltec V4 --LoRaWAN (OTAA)--> gateway --> The Things Network --> dashboard
```

Het bord draait MicroPython 1.29. Alle code is Python; op het bord zelf is niets extra nodig.

## De bestanden, in de volgorde waarin een meting erdoor loopt

| Bestand | Wat het doet |
|---|---|
| `main.py` | het hoofdprogramma: roept de rest op, start vanzelf op het bord |
| `ble_gatt.py` | de Pico vinden (GAP), verbinden en de kenmerken lezen (GATT) |
| `payload.py` | bodemvocht en lux in 4 bytes zetten |
| `limieten.py` | nakijken wat mag: bytes per spreading factor, zendtijd, kortste interval |
| `toestel.py` | aanmelden bij het netwerk (OTAA of ABP), tellers bewaren, zenden, daarna luisteren |
| `lorawan.py` | de bytes van een LoRaWAN-bericht: versleutelen, handtekening (MIC), join, downlink |
| `sx1262.py` | de LoRa-radio op het bord aansturen |
| `config_voorbeeld.py` | de instellingen; kopieer naar `config.py` en vul je sleutels in |
| `ttn_decoder.js` | de payload formatter voor The Things Network |
| `tests/` | tests die op de laptop draaien, zonder bord |
| `figuren/` | twee figuren voor het verslag: de rekenhulp voor de zendtijd en TTN Live data |

De zeven Python-bestanden van de brug beginnen elk met wat het bestand doet, waarom het bestaat en hoe het met de rest samenhangt.

## Limieten

De code weigert een bericht dat te groot is en een zending die te vroeg komt. Is het interval in `config.py` te kort, dan meldt ze dat en gebruikt ze het kortste dat mag. De wachttijd wordt niet over een herstart heen onthouden: na een herstart zendt het toestel meteen één bericht. De getallen staan op één plek, `limieten.py`, elk met zijn bron. Voor onze payload van 4 bytes (17 bytes in de lucht, 125 kHz, coding rate 4/5):

| SF | hoogste payload | zendtijd | ETSI 1 % | TTN 30 s per dag | kortste interval |
|---|---|---|---|---|---|
| 7 | 222 bytes | 51,5 ms | 5,1 s | 148 s | 148 s |
| 8 | 222 bytes | 92,7 ms | 9,3 s | 267 s | 267 s |
| 9 | 115 bytes | 164,9 ms | 16,5 s | 477 s | 477 s |
| 10 | 51 bytes | 329,7 ms | 33,0 s | 960 s | 960 s |
| 11 | 51 bytes | 659,5 ms | 65,9 s | 1920 s | 1920 s |
| 12 | 51 bytes | 1318,9 ms | 131,9 s | 3927 s | 3927 s |

Wij zenden op SF7 om de 180 s. De tabel rondt naar beneden af; de code vraagt het eerstvolgende hele getal (op SF7 dus minstens 149 s). De tabel opnieuw berekenen: `python3 limieten.py`.

Het zendvermogen is begrensd op 14 dBm (25 mW e.r.p.), het hoogste dat in deze band mag. De V4 heeft na de radiochip nog een versterker; `sx1262.py` rekent die mee en weigert meer. De versterking is een opgegeven waarde, niet zelf gemeten, en de antenne is niet meegerekend.

## Luisteren naar het netwerk (klasse A)

Na elk bericht luistert het toestel twee keer kort: eerst op het kanaal van het bericht, één seconde later op 869,525 MHz. Alleen dan kan het netwerk iets terugsturen. The Things Network vraagt zo af en toe de status van het toestel (voeding en ontvangstkwaliteit). Het toestel beantwoordt die vraag met het volgende bericht, dat daardoor één keer 3 bytes langer is (20 bytes in de lucht, kortste interval 163 s: nog altijd onder onze 180 s).

Waarom dit nodig is: zonder antwoord blijft het netwerk de vraag herhalen, in het slechtste geval na elk bericht (480 keer per dag), terwijl zijn eigen regel hoogstens 10 downlinks per dag toelaat. Andere opdrachten van het netwerk (een andere spreading factor, extra kanalen) voert het toestel niet uit: de SF en het kanaal blijven wat in `config.py` staat. Een downlink wordt alleen aanvaard met het juiste adres, een geldige handtekening en een teller die hoger is dan de vorige. `LUISTER_NA_UPLINK = False` in `config.py` zet het luisteren uit.

## OTAA en ABP

`ACTIVATIE` in `config.py` kiest hoe het toestel zich aanmeldt.

- **OTAA** (standaard): het toestel kent alleen de AppKey. Het stuurt een join request, het netwerk antwoordt met een join accept, en beide leiden daaruit de sessiesleutels af. De sessie wordt op het bord bewaard (`sessie.json`), zodat een herstart geen nieuwe join kost. Bij nieuwe sleutels, of als het toestel opnieuw geregistreerd is in The Things Network: wis `sessie.json` op het bord (`mpremote connect <poort> rm :sessie.json`), dan meldt het zich opnieuw aan. In The Things Network is het toestel geregistreerd als LoRaWAN 1.0.3, frequentieplan Europe 863-870 MHz (SF9 for RX2).
- **ABP**: het adres en de sessiesleutels staan vast in `config.py`.

## Installeren

Op de laptop (Linux; op Windows is de tweede regel `.venv\Scripts\activate`):

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest tests
```

Op het bord (met MicroPython erop). Kopieer eerst `config_voorbeeld.py` naar `config.py` en vul de sleutels in. Zoek dan de poort van de Heltec met `mpremote devs` (bv. `/dev/ttyACM0`, op Windows `COM5`) en noem ze in elk commando: hangt ook de Pico aan de laptop, dan kiest `mpremote` anders misschien het verkeerde bord.

```
mpremote connect <poort> cp ble_gatt.py limieten.py lorawan.py main.py payload.py sx1262.py toestel.py config.py :
mpremote connect <poort> reset
mpremote connect <poort> repl
```

Getest op Linux.

## Niet op GitHub

`config.py` (de sleutels) en `sessie.json` staan in `.gitignore`.
