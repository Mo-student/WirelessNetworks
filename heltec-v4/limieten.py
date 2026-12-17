"""Limieten: hoe groot mag een bericht zijn en hoe vaak mag je zenden.

Wat:    de enige plek met elke grens die voor ons LoRaWAN-toestel geldt, en de functies die ze nakijken.
Waarom: de band rond 868 MHz is van iedereen. Drie partijen leggen een grens op:
          1. de standaard LoRaWAN: hoeveel bytes een bericht mag bevatten, per spreading factor (SF);
          2. de wet (ETSI): je mag maar een klein deel van de tijd zenden (duty cycle);
          3. het netwerk (The Things Network): per toestel hoogstens 30 s zendtijd per dag.
        Wie zich daar niet aan houdt, stoort anderen of wordt door het netwerk geweigerd.
Hoe:    toestel.py roept controleer_bericht() en min_interval_s() op vóór elke zending en weigert te
        zenden als het niet mag. main.py kijkt het interval uit config.py na met controleer_interval().

De tabel bekijken, op de laptop of op het bord:   python3 limieten.py
De bronnen van elk getal staan bij het getal zelf.
"""

# ---------- vaste instellingen van onze radio ----------
BANDBREEDTE_HZ = 125000     # de drie verplichte EU868-kanalen zijn 125 kHz breed
PREAMBULE_SYMBOLEN = 8      # LoRaWAN gebruikt een preambule van 8 symbolen
CODERING = 1                # coding rate 4/5: per 4 bits gaat er 1 controlebit mee
SF_LAAGSTE, SF_HOOGSTE = 7, 12

# ---------- 1. de standaard: bytes per bericht ----------
# Een LoRaWAN-bericht (uplink) = 13 bytes kop en handtekening + onze meetwaarden (de payload):
#   MHDR 1 + DevAddr 4 + FCtrl 1 + FCnt 2 + FPort 1 + MIC 4 = 13   (LoRaWAN 1.0.x, hoofdstuk 4)
LORAWAN_KOP_BYTES = 13

# Hoogste aantal bytes van de payload per spreading factor in Europa (EU868).
# Bron: LoRaWAN Regional Parameters (RP002), EU863-870, tabel "maximum payload size", kolom N.
# Hoe hoger de SF, hoe trager de bits gaan en hoe langer een bericht duurt: daarom mag het dan
# minder bytes bevatten. We nemen de strengste kolom (die ook via een repeater werkt).
MAX_PAYLOAD_BYTES = {7: 222, 8: 222, 9: 115, 10: 51, 11: 51, 12: 51}

# ---------- 2. de wet: duty cycle ----------
# In 868,0 tot 868,6 MHz (onze drie kanalen) mag een toestel hoogstens 1 % van de tijd zenden.
# Bron: ETSI EN 300 220-2; in CEPT ERC-aanbeveling 70-03 heet deze band g1. In de cursus: Module4_WAN, "ETSI duty cycles".
DUTY_CYCLE_PROCENT = 1
# Hoogste zendvermogen in die band: 25 mW = 14 dBm (zelfde bron). sx1262.py weigert meer.
MAX_VERMOGEN_DBM = 14

# ---------- 3. het netwerk: Fair Use Policy van The Things Network ----------
# Per toestel hoogstens 30 seconden zendtijd per 24 uur.
# Bron: The Things Network, Fair Use Policy; in de cursus: Module4_WAN, "TTN Fair Access Policy".
TTN_ZENDTIJD_PER_DAG_MS = 30000
# Dezelfde regel beperkt ook wat het netwerk naar ons terugstuurt: hoogstens 10 downlinks per dag.
# Die verzendt het netwerk, niet wij, dus dit getal kunnen we niet afdwingen. Wat we wel doen:
# geen downlinks uitlokken. toestel.py beantwoordt daarom de statusvraag van het netwerk; anders
# herhaalt het die vraag na elk bericht (bij 180 s is dat 480 keer per dag).
TTN_DOWNLINKS_PER_DAG = 10
SECONDEN_PER_DAG = 86400


class LimietFout(Exception):
    """Een zending die niet mag: te groot, te vaak of een instelling die niet bestaat."""


def bericht_bytes(payload_bytes):
    """Aantal bytes dat echt door de lucht gaat: de payload plus de kop van LoRaWAN."""
    return payload_bytes + LORAWAN_KOP_BYTES


def zendtijd_ms(aantal_bytes, sf):
    """Hoe lang een bericht in de lucht is (time on air), in milliseconden.

    aantal_bytes: het volledige bericht, dus mét de 13 bytes van LoRaWAN (zie bericht_bytes).
    Formule van Semtech (AN1200.13, "LoRa Modem Designer's Guide"); ook in de cursus, Module4_WAN.
    Een LoRa-bericht bestaat uit symbolen. Eén symbool duurt 2^SF / bandbreedte seconden:
    elke stap in SF verdubbelt dus de duur.
    """
    if not SF_LAAGSTE <= sf <= SF_HOOGSTE:
        raise LimietFout("spreading factor %r bestaat niet: kies %d tot %d" % (sf, SF_LAAGSTE, SF_HOOGSTE))
    symbool_ms = (1 << sf) * 1000 / BANDBREEDTE_HZ
    # Bij SF11 en SF12 duurt een symbool zo lang dat de klok van de radio kan verlopen. Dan zet je
    # "low data rate optimization" aan: per symbool 2 bits minder, maar wel betrouwbaar.
    traag = 1 if sf >= 11 else 0
    # Aantal bits dat in symbolen moet: 8 per byte, min wat al in de kop past (4*SF),
    # plus 28 vaste bits en 16 bits voor de CRC (de controlesom op het einde).
    bits = 8 * aantal_bytes - 4 * sf + 28 + 16
    per_symbool = 4 * (sf - 2 * traag)
    groepen = max(0, -(-bits // per_symbool))           # delen en naar boven afronden
    payload_symbolen = 8 + groepen * (CODERING + 4)
    preambule_ms = (PREAMBULE_SYMBOLEN + 4.25) * symbool_ms
    return preambule_ms + payload_symbolen * symbool_ms


def min_interval_s(payload_bytes, sf):
    """Hoeveel seconden er minstens tussen twee berichten moet zitten.

    Geeft (seconden, regel) terug: de strengste van de twee regels en haar naam.
      - ETSI:  1 % zenden betekent dat het interval minstens 100 keer de zendtijd is.
      - TTN:   30 s per dag gedeeld door de zendtijd = aantal berichten per dag;
               een dag gedeeld door dat aantal = het interval.
    """
    zendtijd = zendtijd_ms(bericht_bytes(payload_bytes), sf)
    etsi_s = zendtijd * (100 / DUTY_CYCLE_PROCENT) / 1000
    berichten_per_dag = int(TTN_ZENDTIJD_PER_DAG_MS / zendtijd)
    ttn_s = SECONDEN_PER_DAG / berichten_per_dag
    if ttn_s >= etsi_s:
        return ttn_s, "TTN Fair Use Policy (30 s zendtijd per dag)"
    return etsi_s, "ETSI duty cycle (%d %%)" % DUTY_CYCLE_PROCENT


def controleer_bericht(payload_bytes, sf):
    """Weigert een payload die te groot is voor deze spreading factor."""
    if sf not in MAX_PAYLOAD_BYTES:
        raise LimietFout("spreading factor %r bestaat niet: kies %d tot %d" % (sf, SF_LAAGSTE, SF_HOOGSTE))
    hoogste = MAX_PAYLOAD_BYTES[sf]
    if payload_bytes > hoogste:
        raise LimietFout("payload van %d bytes is te groot: op SF%d mag hoogstens %d bytes"
                         % (payload_bytes, sf, hoogste))


def controleer_interval(interval_s, payload_bytes, sf):
    """Weigert een interval dat meer zendtijd geeft dan de wet of het netwerk toelaat."""
    minstens, regel = min_interval_s(payload_bytes, sf)
    if interval_s < minstens:
        raise LimietFout("interval van %d s is te kort: met %d bytes op SF%d minstens %.0f s (%s)"
                         % (interval_s, payload_bytes, sf, minstens + 0.5, regel))


def tabel(payload_bytes=4):
    """Drukt per spreading factor af wat mag, voor een payload van dit aantal bytes."""
    print("Payload van %d bytes = bericht van %d bytes in de lucht" % (payload_bytes, bericht_bytes(payload_bytes)))
    print("SF   max payload   zendtijd    ETSI 1 %    TTN 30 s/dag   strengste")
    for sf in range(SF_LAAGSTE, SF_HOOGSTE + 1):
        zendtijd = zendtijd_ms(bericht_bytes(payload_bytes), sf)
        etsi_s = zendtijd * (100 / DUTY_CYCLE_PROCENT) / 1000
        ttn_s = SECONDEN_PER_DAG / int(TTN_ZENDTIJD_PER_DAG_MS / zendtijd)
        print("%-4d %4d bytes  %8.1f ms  %7.1f s   %9.0f s    %6.0f s"
              % (sf, MAX_PAYLOAD_BYTES[sf], zendtijd, etsi_s, ttn_s, max(etsi_s, ttn_s)))


if __name__ == "__main__":
    tabel()
