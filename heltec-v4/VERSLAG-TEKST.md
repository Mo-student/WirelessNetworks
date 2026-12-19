# Voor Mo: het deel Heltec V4 in het verslag (versie 2)

Wat verandert in `report/VERSLAG.pdf` nu de Heltec met OTAA werkt, een bericht van 4 bytes stuurt en de zendlimieten zelf bewaakt. Per hoofdstuk staat erbij waar het komt. Alles onder **Tekst** kan zo in het verslag; de rest is uitleg voor jou.

De hoofdstuknummers zijn die van de pdf in de repo (commit 5eaea3a). Aan jouw dashboard verandert niets: de berichten komen nog altijd als `field1` (bodemvocht) en `field2` (licht) in ThingSpeak-kanaal 3609682.

Deze tekst beschrijft versie 2 van de code. Die staat sinds 2026-12-13 op de Heltec.

## Zo verwerk je het

1. Vervang of voeg toe wat onder elke kop **Tekst** staat, op de plaats die bij **Waar** staat.
2. **Bijlage C is het belangrijkste stuk**: de docent zei dat de limiet op wat je mag zenden (hoeveel bytes, hoe vaak) goed uitgelegd en bewezen moet zijn. Neem de berekening, de twee tabellen en het blok "Bewijs" volledig over. Kort ze niet in tot één zin.
3. Het verslag mag 2 tot 4 bladzijden zijn. De hoofdtekst blijft kort (hoofdstuk 4 en 6 verwijzen naar Bijlage C); de bijlagen tellen niet mee in wat jij al deed.
4. Twee figuren zitten in de map `heltec-v4/figuren/`: zie "Figuur" bij hoofdstuk 5 en bij Bijlage C.
5. De sleutels van TTN staan nergens in deze tekst en horen nergens in het verslag.

Stand van de tests: 2026-12-13. Nog te doen op school (18/12): de hele keten via de gateway van school, met de Pico en de sensoren van Roeland.

---

## 2. Ontwerp: één rij in de tabel vervangen

**Waar:** de rij "Heltec → TTN".

**Tekst:**

| Stap | Technologie | Wat gebeurt er |
|---|---|---|
| Heltec → TTN | LoRaWAN (OTAA, EU868, SF7) | Heltec meldt zich aan met een join en stuurt daarna om de 3 min een bericht van 4 bytes via de gateway |

---

## 4. Implementatie: twee alinea's vervangen

**Waar:** de alinea's "Heltec V4 (BLE → LoRaWAN)" en "The Things Network". De zin "OTAA was niet haalbaar ..." vervalt.

**Tekst:**

**Heltec V4 (BLE → LoRaWAN).** De V4 zoekt de Pico op naam (GAP), verbindt en leest de twee kenmerken (GATT). Om de 3 minuten verpakt hij de waarden in 4 bytes: bodemvocht ×100 en lux als geheel getal. Voor elk bericht kijkt de code na of het mag: niet meer bytes dan de spreading factor toelaat, en niet vaker dan de Europese duty cycle (1 %) en de Fair Use Policy van TTN (30 s zendtijd per dag) toelaten. Een bericht dat te groot is of te vroeg komt, wordt geweigerd; een interval in de instellingen dat te kort is, wordt gemeld en vervangen door het kortste dat mag. Het zendvermogen is ingesteld op 14 dBm (berekend, niet gemeten). De wachttijd geldt per bericht en wordt niet over een herstart onthouden. Na elk bericht luistert de V4 twee keer kort naar het netwerk (klasse A). De berekening staat in Bijlage C, het bericht in Bijlage B.

**The Things Network.** Applicatie `wn-lora`, end device `heltec-v4-otaa`, activatie **OTAA**. Bij OTAA staat er maar één geheime sleutel op het toestel, de AppKey. De V4 stuurt een join request, TTN antwoordt met een join accept, en beide leiden daaruit de sessiesleutels af; bij ABP staan die sleutels vast in de code. De V4 bewaart de sessie, zodat een herstart geen nieuwe join kost. De join en de rest van LoRaWAN zijn in MicroPython geschreven, zonder LoRaWAN-bibliotheek. Een JavaScript-decoder zet de bytes om naar `field1` (bodemvocht) en `field2` (licht). Instellingen: Bijlage A.

---

## 5. Testen: rijen toevoegen

**Waar:** in de tabel, na "ThingSpeak → Grafana". De rij "Volledige keten met de gateway op school" blijft TODO tot 18/12.

**Tekst:**

| Test | Resultaat |
|---|---|
| 61 tests op de laptop: limieten, versleuteling en handtekening (MIC) tegen een onafhankelijke bibliotheek, join, downlinks | ✅ 61 geslaagd |
| Testscript op de Heltec: radio, BLE, limieten (14 controles; BLE met een test-Pico die de code van het team draait) | ✅ |
| OTAA-join bij TTN via onze eigen testgateway (de code liep op de Heltec, geladen vanaf de laptop) | ✅ drie keer, telkens bij de eerste poging: één keer met de code zoals ze nu is, twee keer met een eerdere versie |
| Metingen via OTAA in TTN en in het dashboard (test-Pico, waarden 0) | ✅ |
| TTN vraagt de status van het toestel; de Heltec antwoordt met het volgende bericht en TTN stuurde daarna, drie berichten lang, niets meer terug | ✅ |
| De Heltec start zelf op vanaf het bord, hervat de bewaarde sessie en zendt, ook na een herstart | ✅ |
| Duurtest op de Heltec: 90 minuten zenden om de 3 min, de Pico 5 minuten weg (met ABP en sleutels die geen netwerk kent: niets naar TTN) | ✅ 28 berichten, 0 fouten, zelf opnieuw verbonden |

De tests thuis liepen via een eigen testgateway met één kanaal (868,1 MHz, SF7), zoals de rij "Heltec → testgateway → TTN" die er al staat. De Pico in die tests was een test-Pico met de code van het team, zonder werkende sensoren: elk bericht van versie 2 droeg 0 % en 0 lux. Met de Pico en de sensoren van Roeland, en via de gateway van school, is versie 2 nog niet getest.

**Figuur:** `figuren/ttn-live-data.png`, TTN Live data van `heltec-v4-otaa` op 13/12. Ze toont alleen dat de berichten aankomen en wanneer, via onze testgateway: 13:28:19 en 13:31:18 (179 s na elkaar), en 14:29:50 en 14:30:12 (22 s na elkaar, omdat het bord toen herstart werd: na een herstart zendt het meteen). De inhoud van oude berichten toont TTN niet meer; de waarden staan in het dashboard.

---

## 6. Problemen en oplossingen: rijen vervangen en toevoegen

**Waar:** de rij "TTN fair use (30 s zendtijd/dag)" vervangen door de eerste rij hieronder; de andere rijen toevoegen. De rij "Pakketten genegeerd na herstart" (frame counter bij ABP) mag weg: ze geldt niet meer, want de teller wordt bewaard en een nieuwe join begint een nieuwe sessie.

**Tekst:**

| Probleem | Oorzaak | Oplossing |
|---|---|---|
| Hoe vaak mag je zenden? | Twee regels: 1 % duty cycle (ETSI) en 30 s zendtijd per dag (TTN) | De code rekent de zendtijd uit. Een te kort interval in de instellingen vervangt ze door het kortste dat mag, en een zending die te vroeg komt, weigert ze. Voor 4 bytes op SF7 is het kortste interval 148,2 s; wij zenden om de 180 s (Bijlage C) |
| TTN stuurde na elk bericht een downlink | TTN vraagt de status van het toestel en herhaalt de vraag tot er een antwoord komt; TTN laat maar 10 downlinks per dag toe | De Heltec luistert na elk bericht en beantwoordt de vraag met het volgende bericht. Daarna stuurde TTN in de drie volgende berichten niets meer terug |
| Een join-nummer (DevNonce) mag maar één keer gebruikt worden | TTN weigert een join met een nummer dat het al zag, ook na een herstart van het toestel | Voorkomen in het ontwerp: het nummer gaat telkens 1 omhoog en wordt op het bord bewaard |
| Een herstart mag geen nieuwe join kosten | Zonder bewaarde sessie moet het toestel zich na elke herstart opnieuw aanmelden | De sessie (adres, sleutels, tellers) wordt op het bord bewaard; getest met een herstart |

---

## 7. Besluit: zinnen voor ons deel

**Waar:** deze alinea toevoegen aan het besluit, en "OTAA in C" schrappen uit het TODO-blok. De zinnen over de Pico en het dashboard schrijven Roeland en jij.

**Tekst:**

De Heltec V4 meldt zich met OTAA aan bij The Things Network en stuurt de waarden van de Pico door, in MicroPython en zonder LoRaWAN-bibliotheek. De opgave noemt C als waarschijnlijke weg naar OTAA (Lab LoRa, dia 27); het lukte in MicroPython, door de join zelf te schrijven. De code bewaakt zelf de limieten: het aantal bytes per spreading factor, en na elk bericht de wachttijd die de duty cycle van 1 % en de 30 s zendtijd per dag van TTN vragen. Een dagtotaal houdt ze niet bij, en na een herstart begint de wachttijd opnieuw. Wat we niet deden: adaptive data rate. De spreading factor staat vast op SF7; bij een zwak signaal moet je hem met de hand verhogen, en dan gebruikt de code zelf het kortste interval dat bij die spreading factor nog mag.

---

## Bijlage A: The Things Network, rijen vervangen

**Waar:** in de tabel de rijen "End devices", "Activatie / versie" en "Frequentieplan" vervangen, de rij "JoinEUI" toevoegen. De rijen "Cluster", "Organisatie / applicatie" en "Integratie" blijven zoals ze zijn.

**Tekst:**

| Instelling | Waarde |
|---|---|
| End devices | `heltec-v4-otaa` (Heltec V4, OTAA), `esp32-abp` (vorige versie, ABP), `pi-abp` (reserve: Pi + RFM95W) |
| Activatie / versie | OTAA, LoRaWAN 1.0.3, RP001 1.0.3 rev A |
| Frequentieplan | Europe 863-870 MHz (SF9 for RX2) |
| JoinEUI | 0000000000000000 |
| Integratie | Webhook → ThingSpeak, kanaal 3609682 |

De decoder in de bijlage mag blijven: hij leest de eerste 4 bytes zoals bij de vorige versie. Een bericht van 4 bytes kwam zo in TTN en in het dashboard aan, getest met de waarden 0. De rij "Frame counters: Resets frame counters aan" blijft, met erbij "(alleen `esp32-abp`)".

---

## Bijlage B: het LoRa-bericht, vervangen

**Tekst:**

**Bijlage B. LoRa-bericht van de Heltec (4 bytes, big-endian)**

| Bytes | Waarde | Codering | Veld |
|---|---|---|---|
| 0–1 | Bodemvocht (%) | × 100, uint16 | `field1` |
| 2–3 | Licht (lux) | geheel getal, uint16 | `field2` |

Een ontbrekende waarde wordt `0xFFFF`; de decoder slaat ze over. Minder bytes is minder zendtijd: daarom zijn de twee reservevelden van de vorige versie weg.

```python
struct.pack(">HH",                                                  # > = big-endian, H = 2 bytes zonder teken
    GEEN_WAARDE if vocht is None else _begrens(vocht * 100, 0, 10000),
    GEEN_WAARDE if lux is None else _begrens(lux, 0, 65534))
```

---

## Bijlage C: limieten (nieuw)

**Waar:** een nieuwe bijlage, na Bijlage B.

**Tekst:**

**Bijlage C. Wat mag je zenden, en hoe vaak**

**Hoeveel bytes.** Hoe hoger de spreading factor, hoe langer één byte in de lucht is, en hoe minder bytes een bericht mag bevatten. De code weigert een bericht dat groter is dan deze tabel (LoRaWAN Regional Parameters RP002-1.0.4, EU868, de strengste kolom: die geldt ook als er een repeater tussen zit). De cursus noemt één getal voor LoRaWAN, 57 bytes (Module 4); de officiële tabel geeft een getal per spreading factor.

| Spreading factor | SF7 | SF8 | SF9 | SF10 | SF11 | SF12 |
|---|---|---|---|---|---|---|
| Hoogste payload (bytes) | 222 | 222 | 115 | 51 | 51 | 51 |

**Hoe lang is één bericht in de lucht.** LoRaWAN voegt aan onze 4 bytes 13 bytes toe (adres, teller, poort, handtekening): 17 bytes in de lucht. Met de formules uit Module 4, voor SF7 en 125 kHz:

- symboolduur: Ts = 2^SF / BW = 128 / 125 000 = 1,024 ms
- preambule: (8 + 4,25) × 1,024 = 12,544 ms
- payload: 38 symbolen × 1,024 = 38,912 ms
- zendtijd (time on air): 12,544 + 38,912 = **51,456 ms**

**Hoe vaak.** Twee regels, de strengste telt:

- ETSI, 1 % duty cycle in 868,0–868,6 MHz: interval ≥ zendtijd / 0,01 = 5,1 s.
- TTN Fair Use Policy, 30 s zendtijd per dag: 30 s / 51,456 ms = 583 berichten per dag, dus interval ≥ 86 400 / 583 = **148 s**.

Wij zenden om de 180 s: 480 berichten per dag, samen 24,7 s zendtijd. Staat er in de instellingen een korter interval dan mag, dan meldt de code dat en gebruikt ze het kortste dat wel mag. Een zending die toch te vroeg komt, weigert ze.

De tabel rondt naar beneden af (148,2 s wordt 148 s); de code rondt naar boven af en vraagt dus minstens 149 s.

| SF | Zendtijd (4 bytes) | ETSI 1 % | TTN 30 s per dag | Kortste interval |
|---|---|---|---|---|
| 7 | 51,5 ms | 5,1 s | 148 s | 148 s |
| 8 | 92,7 ms | 9,3 s | 267 s | 267 s |
| 9 | 164,9 ms | 16,5 s | 477 s | 477 s |
| 10 | 329,7 ms | 33,0 s | 960 s | 960 s |
| 11 | 659,5 ms | 65,9 s | 1920 s | 1920 s |
| 12 | 1318,9 ms | 131,9 s | 3927 s | 3927 s |

**Zendvermogen.** In deze band mag je hoogstens 25 mW e.r.p. (14 dBm) uitstralen. De V4 heeft na de radiochip nog een versterker; de code rekent die mee: ze stelt de radiochip in op 1 dBm en telt er de opgegeven versterking van ongeveer 13 dB bij. Dat is een berekening, geen meting, en de antenne is niet meegerekend.

**Downlinks.** TTN laat 10 downlinks per dag toe. De Heltec vraagt er zelf geen. TTN stuurt af en toe een statusvraag (in onze test één, na de join); de Heltec beantwoordt ze met het volgende bericht, dat daardoor één keer 3 bytes langer is (20 bytes, 56,6 ms, kortste interval 163 s: nog onder onze 180 s).

**Bewijs.**

1. *De berekening klopt met de fabrikant.* Dezelfde functie geeft voor vier voorbeelden uit de nota van Semtech (AN1200.37) hun getal, op 0,1 ms afgerond: 64 bytes op SF12 = 2793,5 ms, op SF11 = 1560,6 ms, op SF10 = 698,4 ms, en 128 bytes op SF9 = 676,9 ms.
2. *De Heltec rekent hetzelfde uit.* Dit toont dat de formule op het bord hetzelfde geeft, niet hoe lang de radio echt zond. Bij elke zending drukt de Heltec ook een gemeten duur af (58 ms voor 17 bytes): dat is de tijd van de zendopdracht, met het opstarten van de radio erbij, en dus iets langer dan de zendtijd zelf. De zendtijd die TTN zelf telt, hebben we niet vastgelegd: TTN toont die alleen op het moment dat een bericht binnenkomt. Een onafhankelijke rekenhulp geeft wel hetzelfde getal (zie de figuur bij deze bijlage). Uitvoer van het testscript op het bord (13/12):

```
OK    zendtijd 17 bytes op SF7 = 51,456 ms
OK    zendtijd 17 bytes op SF12 = 1318,912 ms
OK    kortste interval 4 bytes op SF7 = 148,2 s (TTN)
OK    223 bytes op SF7 wordt geweigerd
```

3. *De code weigert wat niet mag.* Letterlijke meldingen van `limieten.py`:

```
LIMIET: payload van 223 bytes is te groot: op SF7 mag hoogstens 222 bytes
LIMIET: payload van 52 bytes is te groot: op SF12 mag hoogstens 51 bytes
LIMIET: interval van 60 s is te kort: met 4 bytes op SF7 minstens 149 s (TTN Fair Use Policy (30 s zendtijd per dag))
LIMIET: interval van 180 s is te kort: met 4 bytes op SF9 minstens 478 s (TTN Fair Use Policy (30 s zendtijd per dag))
```

4. *Het interval is gemeten.* Vier berichten na elkaar kwamen in TTN aan om 13:22:19, 13:25:19, 13:28:19 en 13:31:18: 180, 180 en 179 s na elkaar. In een duurtest van 90 minuten vertrokken 28 berichten; de limiet moest er geen enkel weigeren.
5. *De downlinks zijn geteld.* In die vier berichten stuurde TTN één downlink (de statusvraag, na het eerste bericht) en na het antwoord geen meer.

**Figuur bij deze bijlage:** `figuren/zendtijd-rekenhulp.png`. De rekenhulp uit de cursus (https://www.loratools.nl/#/airtime) geeft voor 17 bytes op SF7 en 125 kHz een zendtijd van 51,46 ms, 38 symbolen en een preambule van 12,54 ms: dezelfde getallen als onze berekening hierboven.

De code die weigert:

```python
def controleer_bericht(payload_bytes, sf):
    """Weigert een payload die te groot is voor deze spreading factor."""
    hoogste = MAX_PAYLOAD_BYTES[sf]
    if payload_bytes > hoogste:
        raise LimietFout("payload van %d bytes is te groot: op SF%d mag hoogstens %d bytes"
                         % (payload_bytes, sf, hoogste))
```

```python
def controleer_interval(interval_s, payload_bytes, sf):
    """Weigert een interval dat meer zendtijd geeft dan de wet of het netwerk toelaat."""
    minstens, regel = min_interval_s(payload_bytes, sf)
    if interval_s < minstens:
        raise LimietFout("interval van %d s is te kort: met %d bytes op SF%d minstens %.0f s (%s)"
                         % (interval_s, payload_bytes, sf, minstens + 0.5, regel))
```

Wat de code niet doet: een dagtotaal bijhouden (ze houdt alleen na elk bericht de wachttijd aan; een join request telt daar niet in mee), en de wachttijd onthouden over een herstart heen. Na een herstart zendt de Heltec meteen één bericht. Wie het bord vaak na elkaar herstart, zendt dus vaker dan om de 180 s.

---

## Bronnen: toevoegen

**Waar:** onderaan de lijst "Bronnen".

**Tekst:**

- LoRa Alliance, LoRaWAN Regional Parameters RP002-1.0.4: https://resources.lora-alliance.org/technical-specifications/rp002-1-0-4-regional-parameters
- ETSI EN 300 220-2 V3.2.1, Annex B (duty cycle en vermogen per band)
- Semtech AN1200.37, Recommendations for Best Performance (zendtijden ter controle)
- The Things Network, Duty Cycle en Fair Use Policy: https://www.thethingsnetwork.org/docs/lorawan/duty-cycle/
- Lesslides Wireless Networks, Module 4 (WAN): time on air, duty cycle, Fair Use Policy

---

## Per eis: waar het bewijs staat

Dit is een overzicht voor jou; het hoort niet in het verslag.

| Eis uit de opdracht | Bewijs in het verslag |
|---|---|
| Data over BLE ontvangen (GAP en GATT) | hoofdstuk 4, alinea Heltec V4; test "Testscript op de Heltec" (met een test-Pico) |
| Sensordata over LoRa naar TTN | hoofdstuk 5; figuur `figuren/ttn-live-data.png` (getest met de waarden 0) |
| Device in TTN, sleutels in de code | Bijlage A (de sleutels zelf staan nergens in het verslag of de repo) |
| Payload als bytes, decoder in TTN | Bijlage B en de decoder in Bijlage A |
| Optioneel: OTAA | hoofdstuk 4, alinea The Things Network; test "OTAA-join bij TTN" |
| Limiet op wat je mag zenden | Bijlage C, met de berekening |
| Problemen en oplossingen | hoofdstuk 6 |
| Testen en documenteren | hoofdstuk 5 |
| Code | map `heltec-v4/` in de repo, met `README.md` en tests |
