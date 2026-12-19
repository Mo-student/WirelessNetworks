# Aanvullingen voor het verslag (deel Heltec V4)

Van Jonathan, 18/12/2026. Alles wat nog van mij moest komen, per plaats in `report/VERSLAG.pdf` (versie van 18/12 op `main`).

**Zo werk je:** loop deel 1 tot 3 af. Bij elk punt staat waar het in het verslag hoort, wat er nu staat (**Nu**) en wat er moet komen (**Wordt**). Tekst tussen de stippellijnen kan je zo overnemen.

## In het kort

| # | Waar in het verslag | Wat je doet | Bestand |
|---|---|---|---|
| 1 | §4, gele TODO "screenshot van het dashboard" | figuur invoegen met onderschrift | `figuur-A-grafana-11-12.png` |
| 2 | §5, tabelrij "Volledige keten met de gateway op school" | rij vervangen door twee rijen | — |
| 3 | §5, gele TODO "test op school" | vak vervangen door een figuur met onderschrift | `figuur-B-berichten-11-12.png` (+ `berichten-11-12.csv`) |
| 4 | §7, gele TODO "één zin over de test" | zin invoegen | — |
| 5 | bovenaan pagina 1 | de kopnoot over de TODO-blokken weghalen | — |
| 6 | §4, §5, §6, §7 en Bijlage C | acht zinnen vervangen die te sterk zijn | — |
| 7 | (optioneel) §4, alinea The Things Network | figuur met de OTAA-code en/of het device in TTN | `figuur-C-otaa-code.png`, `figuur-D-ttn-otaa-device.png` |
| 8 | alle figuren | hernummeren (zie onderaan) | — |

**Belangrijk:** de test van 18/12 op school met de Pico van Roeland komt er niet: ik heb de toestellen niet meer. Wat er wel is, is de echte test van **11/12** (de demodag): de Pico en sensoren van Roeland, mijn Heltec, en een gateway op school die niet van ons is (`eui-58a0cbfffe801baa`). Toen draaide op de Heltec nog de **vorige versie (ABP, device `esp32-abp`)**. Versie 2 (OTAA) is alleen via onze eigen testgateway getest, met een test-Pico (waarden 0). Hieronder staat het overal zo.

**Doe GEEN "Clear Channel" in ThingSpeak** (stap 1 in `TODO.md`). Dan verdwijnen de metingen van 11/12, en daarmee het bewijs achter figuur A en B. Er komt geen nieuwe test meer, dus de testdata hoeft niet weg.

---

## Deel 1: de gele TODO-vakken

### 1. §4 Implementatie, alinea Dashboard

**Nu:** `TODO (Mo, 18/12): screenshot van het dashboard met echte metingen → images/grafana-dashboard.png`

**Wordt:** figuur `figuur-A-grafana-11-12.png`, met als onderschrift:

---
Figuur — Het dashboard met de metingen van 11/12 (09:40 tot 11:50), verzonden door de Heltec V4 met de vorige versie (ABP). Aangewezen: 10:11:45, 555 lux. Tussen 10:08 en 10:29 zat de bodemvochtsensor in de aarde (92 tot 94 %). De tegels bovenaan het dashboard tonen altijd het laatste bericht en zijn hier weggelaten.

---

![figuur A](figuur-A-grafana-11-12.png)

### 2. §5 Testen, de tabel

**Nu**, laatste rij: `Volledige keten met de gateway op school (18/12) | TODO`

**Wordt** deze twee rijen:

| Test | Resultaat |
|---|---|
| Volledige keten met de Pico en de sensoren van Roeland, op school (11/12, vorige versie van de Heltec: ABP, `esp32-abp`) | ✅ 35 berichten tussen 08:41 en 11:47 in ThingSpeak en Grafana. Waar we in TTN de gateway noteerden (09:42, 09:45 en 10:11), was het `eui-58a0cbfffe801baa` op school, niet onze eigen; bij 09:42 en 09:45: RSSI −54 dBm, SNR 10,75 dB |
| Versie 2 (OTAA) met de sensoren van Roeland en via een gateway op school | niet getest: versie 2 liep alleen via onze testgateway, met een test-Pico (waarden 0) |

### 3. §5 Testen, gele TODO "test op school"

**Nu:** `TODO (allen, 18/12): test op school met de volledige keten. Screenshot van een echt pakket in TTN (met RSSI/SNR). Wis vooraf de testdata in ThingSpeak (Channel Settings → Clear Channel).`

**Wordt:** haal het vak weg en zet figuur `figuur-B-berichten-11-12.png` in de plaats, met als onderschrift:

---
Figuur — De 35 berichten van 11/12, zoals ze via TTN in ThingSpeak (kanaal 3609682) aankwamen. TTN toont Live data alleen zolang de pagina openstaat; een schermafbeelding van TTN van die dag hebben we niet. De RSSI en SNR in de tabel zijn toen in TTN Live data afgelezen. Alle waarden: `berichten-11-12.csv`.

---

![figuur B](figuur-B-berichten-11-12.png)

### 4. §7 Besluit

**Nu:** `TODO (Mo, 18/12): één zin over de test met de volledige keten op school.`

**Wordt:**

---
Op 11/12 liep de volledige keten op school met de sensoren van Roeland: 35 metingen kwamen tussen 08:41 en 11:47 in het dashboard aan, toen nog met de vorige versie van de Heltec (ABP). Waar we de gateway noteerden, was het die van school. Versie 2 met OTAA is alleen via onze eigen testgateway getest, met een test-Pico.

---

### 5. Bovenaan pagina 1

**Nu:** `Open punten staan in blokken > TODO (wie): … . Haal ze weg zodra ze klaar zijn.`

**Wordt:** weg (anders blijft er "TODO" in de pdf staan).

---

## Deel 2: acht zinnen die te sterk zijn

Zoek de zin, vervang hem.

**a. §4, alinea Heltec V4**

**Nu:** `Het zendvermogen is begrensd op 14 dBm.`

**Wordt:**

---
Het zendvermogen is ingesteld op 14 dBm (berekend, niet gemeten). De wachttijd geldt per bericht en wordt niet over een herstart onthouden.

---

**b. §5, tabelrij "OTAA-join bij TTN, daarna metingen via OTAA …"**

**Nu:** `OTAA-join bij TTN, daarna metingen via OTAA in TTN en in het dashboard (test-Pico, waarden 0) | ✅ join drie keer, telkens bij de eerste poging`

**Wordt:**

---
OTAA-join bij TTN via onze eigen testgateway, daarna metingen via OTAA in TTN en in het dashboard (test-Pico, waarden 0) | ✅ join drie keer, telkens bij de eerste poging: één keer met de code zoals ze nu is, twee keer met een eerdere versie

---

**c. §5, tabelrij "TTN vraagt de status van het toestel …", kolom Resultaat**

**Nu:** `✅ daarna geen downlinks meer`

**Wordt:**

---
✅ daarna stuurde TTN in de drie volgende berichten niets meer terug

---

**d. §6, rij "TTN stuurde na elk bericht een downlink", kolom Oplossing**

**Nu:** `De Heltec luistert na elk bericht en antwoordt; daarna bleef TTN stil`

**Wordt:**

---
De Heltec luistert na elk bericht en antwoordt; daarna stuurde TTN in de drie volgende berichten niets meer terug

---

**e. §6, rij "Een join-nummer (DevNonce) …", kolom Oplossing**

**Nu:** `Het nummer gaat telkens 1 omhoog en wordt op het bord bewaard`

**Wordt:**

---
Voorkomen in het ontwerp: het nummer gaat telkens 1 omhoog en wordt op het bord bewaard

---

**f. §7 Besluit**

**Nu:** `De Heltec V4 meldt zich met OTAA aan bij The Things Network en stuurt de metingen door, […] De code bewaakt zelf de limieten: het aantal bytes per spreading factor, de duty cycle van 1 % en de 30 s zendtijd per dag van TTN.`

**Wordt** (twee kleine wijzigingen in dezelfde alinea):

---
De Heltec V4 meldt zich met OTAA aan bij The Things Network en stuurt de waarden van de Pico door, […] De code bewaakt zelf de limieten: het aantal bytes per spreading factor, en na elk bericht de wachttijd die de duty cycle van 1 % en de 30 s zendtijd per dag van TTN vragen. Een dagtotaal houdt ze niet bij, en na een herstart begint de wachttijd opnieuw.

---

**g. Bijlage C, alinea Zendvermogen**

**Nu:** `De V4 heeft na de radiochip nog een versterker; de code rekent die mee en weigert meer dan 14 dBm.`

**Wordt:**

---
De V4 heeft na de radiochip nog een versterker; de code rekent die mee: ze stelt de radiochip in op 1 dBm en telt er de opgegeven versterking van ongeveer 13 dB bij. Dat is een berekening, geen meting, en de antenne is niet meegerekend.

---

**h. Bijlage C, laatste zin ("Wat de code niet doet")**

**Nu:** `Wat de code niet doet: de wachttijd onthouden over een herstart heen.`

**Wordt:**

---
Wat de code niet doet: een dagtotaal bijhouden (ze houdt alleen na elk bericht de wachttijd aan; een join request telt daar niet in mee), en de wachttijd onthouden over een herstart heen.

---

Mag ook, niet nodig: het onderschrift van de huidige Figuur 6 aanvullen met "via onze testgateway" en "(22 s na elkaar: na een herstart zendt het bord meteen)".

---

## Deel 3: optioneel, als je OTAA in beeld wil

In §4, alinea The Things Network, kan één of beide figuren erbij:

- `figuur-C-otaa-code.png`: de OTAA-code in vier stukken met uitleg (instellen, aanmelden, join request, join accept). Onderschrift: *Figuur — OTAA in de code van de Heltec V4 (map `heltec-v4/` in de repo).*
- `figuur-D-ttn-otaa-device.png`: het device `heltec-v4-otaa` in TTN, met OTAA en de sessie die TTN gaf (13/12, adres 260B7ED4). De sleutels staan verborgen. Onderschrift: *Figuur — Het end device `heltec-v4-otaa` in TTN na een geslaagde join.*

---

## Na het invoegen

1. **Hernummer de figuren.** Figuur A komt in §4, vóór de huidige Figuur 4, dus die en alles erna schuift op. Pas ook de verwijzingen in Bijlage C aan: "(Figuur 5)" en "(Figuur 6)".
2. Zoek in de pdf naar "TODO": er mag niets meer staan.
3. Daarna kan `TODO.md` weg en gaat de pdf naar beide opdrachten op Canvas (deadline zo 20/12, 23:59).
