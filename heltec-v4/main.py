"""Hoofdprogramma: de brug van BLE naar LoRaWAN op de Heltec WiFi LoRa 32 V4.

  Pico + sensoren --BLE--> Heltec V4 --LoRaWAN--> gateway --> The Things Network --> dashboard

Wat:    de V4 meldt zich aan bij The Things Network, verbindt met de Pico, en stuurt om de
        INTERVAL_S seconden bodemvocht en lux door in één LoRaWAN-bericht van 4 bytes.
Waarom: dit bestand start vanzelf als het bord stroom krijgt (MicroPython voert main.py uit).
        Het doet zelf geen rekenwerk: het roept de andere bestanden in de juiste volgorde op.
Hoe:    config.py      de instellingen en de sleutels (staat alleen op het bord)
        ble_gatt.py    de Pico vinden en uitlezen
        payload.py     de meetwaarden in 4 bytes zetten
        limieten.py    nakijken wat mag
        toestel.py     aanmelden en zenden
        lorawan.py     de bytes van een LoRaWAN-bericht
        sx1262.py      de radio

De brug mag nooit stoppen: een fout in één ronde wordt gemeld en de volgende ronde begint opnieuw.
Lukt zelfs het opstarten niet, dan herstart het bord na 10 s.
"""
import time

import machine

import config
import limieten
from ble_gatt import PicoLezer
from payload import PAYLOAD_BYTES, verpak
from sx1262 import heltec_v4
from toestel import Toestel

OPNIEUW_S = 5                           # wachttijd na een mislukte ronde met de Pico
JOIN_OPNIEUW_S = (15, 30, 60, 300)      # wachttijd na een mislukte join: telkens langer, dan om de 5 minuten
ACTIVATIE = getattr(config, "ACTIVATIE", "OTAA")
SF = getattr(config, "SF", 7)


def kies_interval():
    """Het interval uit config.py, of het kortste dat mag als dat van config.py te kort is."""
    try:
        limieten.controleer_interval(config.INTERVAL_S, PAYLOAD_BYTES, SF)
        return config.INTERVAL_S
    except limieten.LimietFout as fout:
        minstens, _ = limieten.min_interval_s(PAYLOAD_BYTES, SF)
        print("LIMIET:", fout, "- ik gebruik", int(minstens) + 1, "s")
        return int(minstens) + 1


def meld_aan(toestel):
    """Zorgt dat het toestel een sessie heeft: met ABP meteen, met OTAA via een join (of een bewaarde sessie)."""
    if ACTIVATIE == "ABP":
        toestel.abp(config.DEVADDR, config.NWKSKEY, config.APPSKEY,
                    getattr(config, "RX1_VERTRAGING_S", 1), getattr(config, "RX2_SF", 9))
        print("ABP: adres", toestel.devaddr.hex(), "- teller begint bij", toestel.teller)
        return
    if toestel.hervat_otaa(config.DEVEUI):
        print("OTAA: bewaarde sessie hervat, adres", toestel.devaddr.hex(), "- teller", toestel.teller)
        return
    poging = 0
    while not toestel.aangemeld:
        time.sleep(toestel.wacht_nog_s())           # de duty cycle van de vorige poging uitzitten
        print("OTAA: join request nummer", toestel.devnonce, "op SF%d" % SF)
        if toestel.join(config.JOINEUI, config.DEVEUI, config.APPKEY):
            print("OTAA: aangemeld, adres", toestel.devaddr.hex(), "- het netwerk gaf mee:",
                  {k: v for k, v in toestel.join_info.items() if k not in ("nwkskey", "appskey")})
            return
        pauze = JOIN_OPNIEUW_S[min(poging, len(JOIN_OPNIEUW_S) - 1)]
        print("OTAA: geen antwoord (join accept) ontvangen, opnieuw over", pauze, "s")
        time.sleep(pauze)
        poging += 1


def ronde(toestel, pico, interval):
    """Zo nodig verbinden, dan lezen en zenden. Geeft het aantal seconden tot de volgende ronde."""
    if not pico.verbonden:
        if not pico.verbind():
            print("Pico niet gevonden, ik probeer opnieuw")
            return OPNIEUW_S
        print("Verbonden met", config.PICO_NAAM, "(signaal", pico.rssi, "dBm), kenmerken:",
              ", ".join(pico.handles))
    rest = toestel.wacht_nog_s()
    if rest > 0:                                    # nog te vroeg om te zenden: eerst uitzitten
        return rest
    start = time.ticks_ms()
    waarden = pico.lees()
    if not waarden:
        print("Geen waarden gelezen: ik verbind opnieuw")
        pico.verbreek()
        return OPNIEUW_S
    try:
        bericht = verpak(waarden.get("vocht"), waarden.get("lux"))
        teller, mhz, duur = toestel.zend(bericht)
        print("LoRa %d op %.1f MHz (%d ms): %s -> %s" % (teller, mhz, duur, waarden, bericht.hex()))
        if toestel.ontvangen:                       # het netwerk stuurde iets terug in een van de twee vensters
            print("Het netwerk antwoordde (downlink %d):" % toestel.ontvangen["teller"],
                  ", ".join(toestel.ontvangen["vragen"]) or "geen opdrachten")
    except limieten.LimietFout as fout:
        print("LIMIET:", fout)
    except Exception as fout:
        print("Zenden mislukt:", repr(fout))
    # Ook na een mislukte zending nooit vaker zenden dan afgesproken. Het lezen, zenden en luisteren
    # duurde enkele seconden: die gaan van de wachttijd af, zodat de berichten om de interval s vertrekken.
    # Is dat korter dan mag, dan wacht de volgende ronde zelf nog (toestel.wacht_nog_s hierboven).
    return max(1, interval - time.ticks_diff(time.ticks_ms(), start) / 1000)


def brug():
    interval = kies_interval()
    toestel = Toestel(heltec_v4(), sf=SF, vast_kanaal=getattr(config, "VAST_KANAAL", None),
                      luister=getattr(config, "LUISTER_NA_UPLINK", True))
    meld_aan(toestel)
    pico = PicoLezer(config.PICO_NAAM)
    print("Brug gestart: zoekt", config.PICO_NAAM, "en zendt om de", interval, "s op SF%d" % SF)
    while True:
        try:
            wacht = ronde(toestel, pico, interval)
        except Exception as fout:
            print("Fout:", repr(fout), "- ik begin opnieuw")
            pico.verbreek()
            wacht = OPNIEUW_S
        time.sleep(wacht)


try:
    brug()
except Exception as fout:           # Ctrl-C (KeyboardInterrupt) valt hier niet onder: zo kan je de brug stoppen
    print("De brug start niet:", repr(fout), "- het bord herstart over 10 s")
    time.sleep(10)
    machine.reset()
