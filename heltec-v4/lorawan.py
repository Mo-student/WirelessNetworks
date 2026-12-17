"""LoRaWAN-berichten maken en lezen (versie 1.0.x van de standaard). Alleen rekenwerk, geen radio.

Wat:    de bytes van vier soorten berichten:
          - join request   het toestel vraagt het netwerk om toegang (OTAA)
          - join accept    het netwerk antwoordt, met alles om sessiesleutels af te leiden
          - uplink         een gewoon bericht met onze meetwaarden
          - downlink       een bericht van het netwerk naar ons, meestal met een korte opdracht
Waarom: LoRa zelf is alleen radio: iedereen kan meeluisteren en zenden. LoRaWAN zet er twee dingen
        bovenop. Versleuteling: alleen de applicatie kan de meetwaarden lezen. Een handtekening
        (MIC): het netwerk weet dat het bericht van ons toestel komt en niet gewijzigd is.
Hoe:    toestel.py roept deze functies op en geeft de bytes aan de radio (sx1262.py).
        Hier zit geen hardware in, dus dit bestand is volledig te testen op de laptop.

Twee manieren om aan sessiesleutels te komen (cursus: Module4_WAN, "LoRa OTAA" en "LoRa ABP"):
  ABP   de sleutels (NwkSKey, AppSKey) en het adres staan vast in het toestel. Eenvoudig, maar
        dezelfde sleutels blijven altijd in gebruik.
  OTAA  het toestel kent alleen één geheime AppKey. Bij het aanmelden (join) leiden toestel en
        netwerk daaruit nieuwe sessiesleutels af. De AppKey zelf gaat nooit door de lucht.

Let op de bytevolgorde: LoRaWAN stuurt getallen met het laagste byte eerst (little-endian).
The Things Network toont EUI's en het adres andersom (hoogste byte eerst, "MSB"). Daarom
keren we die om met reversed() op de plek waar ze in een bericht gaan.
"""
try:
    from cryptolib import aes           # MicroPython
except ImportError:
    from ucryptolib import aes          # oudere versies van MicroPython

# Het eerste byte van elk bericht (MHDR) zegt welk soort bericht het is (LoRaWAN 1.0.x, 4.2.1).
MHDR_JOIN_REQUEST = 0x00
MHDR_JOIN_ACCEPT = 0x20
MHDR_UPLINK = 0x40                      # "unconfirmed data up": het netwerk hoeft niet te bevestigen
MHDR_UPLINK_BEVESTIGD = 0x80
MHDR_DOWNLINK = 0x60                    # "unconfirmed data down": van het netwerk naar ons
MHDR_DOWNLINK_BEVESTIGD = 0xA0          # idem, maar het netwerk wil dat we de ontvangst bevestigen

# Het byte FCtrl in de kop: de laagste 4 bits tellen de optiebytes (FOpts), bit 5 is de bevestiging (ACK).
FCTRL_BEVESTIGING = 0x20
MAX_OPTIES_BYTES = 15

# MAC-commando's: korte opdrachten tussen netwerk en toestel, los van de meetwaarden (LoRaWAN 1.0.3,
# hoofdstuk 5). Elk commando is één byte met zijn nummer, gevolgd door een vast aantal bytes.
# Hieronder per nummer hoeveel bytes er volgen in de richting netwerk -> toestel. We moeten die
# lengtes kennen om een commando dat we niet uitvoeren toch te kunnen overslaan.
MAC_STATUS = 0x06                       # DevStatusReq: "hoe is je batterij en hoe goed hoor je mij?"
MAC_LENGTE = {0x02: 2, 0x03: 4, 0x04: 1, 0x05: 4, 0x06: 0, 0x07: 5, 0x08: 1, 0x09: 1, 0x0A: 4, 0x0D: 5}
BATTERIJ_NETSTROOM = 0                  # in het statusantwoord: 0 = het toestel hangt aan een vaste voeding

MIC_BYTES = 4                           # de handtekening is 4 bytes lang
JOIN_REQUEST_BYTES = 23                 # 1 + 8 + 8 + 2 + 4
JOIN_ACCEPT_BYTES = (17, 33)            # zonder of met de lijst van extra kanalen (CFList)


# ---------- bouwstenen: AES en CMAC ----------
def _aes(sleutel, blok):
    """Eén blok van 16 bytes versleutelen met AES-128 (modus 1 = ECB: elk blok apart)."""
    return aes(sleutel, 1).encrypt(blok)


def _xor(a, b):
    """Byte per byte de exclusieve of van twee rijen bytes."""
    return bytes(x ^ y for x, y in zip(a, b))


def _schuif(blok):
    """Hulpsleutel voor CMAC (RFC 4493): 1 bit naar links, met een vaste correctie als er een bit afvalt."""
    getal = int.from_bytes(blok, "big") << 1
    if blok[0] & 0x80:
        getal ^= 0x87
    return (getal & ((1 << 128) - 1)).to_bytes(16, "big")


def cmac(sleutel, data):
    """AES-CMAC (RFC 4493): een handtekening van 16 bytes over data. De MIC is de eerste 4 bytes ervan.

    Werking: de data gaat in blokken van 16 bytes door AES, en elk resultaat wordt met het volgende
    blok gemengd. Wie de sleutel niet heeft, kan de uitkomst niet namaken.
    """
    k1 = _schuif(_aes(sleutel, bytes(16)))
    k2 = _schuif(k1)
    aantal = max(1, (len(data) + 15) // 16)
    laatste = data[(aantal - 1) * 16:]
    if len(laatste) == 16:
        laatste = _xor(laatste, k1)
    else:                               # onvolledig blok: aanvullen met 0x80 en nullen
        laatste = _xor(laatste + b"\x80" + bytes(15 - len(laatste)), k2)
    x = bytes(16)
    for i in range(aantal - 1):
        x = _aes(sleutel, _xor(x, data[i * 16:(i + 1) * 16]))
    return _aes(sleutel, _xor(x, laatste))


# ---------- OTAA: aanmelden bij het netwerk ----------
def bouw_join_request(joineui, deveui, appkey, devnonce):
    """Maakt het join request van 23 bytes (LoRaWAN 1.0.x, 6.2.4).

    joineui, deveui: 8 bytes elk, zoals The Things Network ze toont (MSB).
      DevEUI  = het unieke nummer van ons toestel; JoinEUI (vroeger AppEUI) = bij wie het zich meldt.
    appkey:   de geheime sleutel van 16 bytes. Hij tekent het bericht, maar zit er niet in.
    devnonce: een nummer van 0 tot 65535 dat nooit twee keer gebruikt mag worden. Zo kan niemand een
              oud join request opnemen en opnieuw afspelen: het netwerk weigert een nummer dat al gebruikt is.
              LoRaWAN 1.0.3 vraagt een willekeurig getal; toestel.py begint willekeurig en telt daarna op.
    Dit bericht is niet versleuteld: er staat niets geheims in.
    """
    inhoud = (bytes([MHDR_JOIN_REQUEST])
              + bytes(reversed(joineui))            # little-endian in het bericht
              + bytes(reversed(deveui))
              + devnonce.to_bytes(2, "little"))
    return inhoud + cmac(appkey, inhoud)[:MIC_BYTES]


def lees_join_accept(bericht, appkey, devnonce):
    """Ontcijfert het join accept en leidt de sessiesleutels af (LoRaWAN 1.0.x, 6.2.5).

    devnonce: het nummer uit ons eigen join request; het zit mee in de sleutels.
    Geeft None als het geen geldig join accept voor ons is (verkeerd type, verkeerde lengte of
    een handtekening die niet klopt). Anders een dict met:
      devaddr          4 bytes, zoals TTN het toont (MSB): ons adres voor deze sessie
      nwkskey, appskey de twee sessiesleutels van 16 bytes
      rx1_dr_offset, rx2_datarate, rx_delay_s   instellingen voor ontvangst die het netwerk meegeeft
      kanalen_mhz      extra kanalen die het netwerk aanbiedt (lege lijst als er geen zijn)
    """
    if len(bericht) not in JOIN_ACCEPT_BYTES or bericht[0] != MHDR_JOIN_ACCEPT:
        return None
    # Het netwerk "ontcijfert" het antwoord vóór het verzenden. Het toestel maakt dat ongedaan met
    # gewoon versleutelen. Zo heeft een toestel alleen de versleutelrichting van AES nodig.
    klaar = b"".join(_aes(appkey, bytes(bericht[i:i + 16])) for i in range(1, len(bericht), 16))
    inhoud, mic = klaar[:-MIC_BYTES], klaar[-MIC_BYTES:]
    if cmac(appkey, bytes(bericht[:1]) + inhoud)[:MIC_BYTES] != mic:
        return None                                 # niet met onze AppKey gemaakt, of beschadigd

    joinnonce, netid, adres = inhoud[0:3], inhoud[3:6], inhoud[6:10]
    dlsettings, rxdelay, cflist = inhoud[10], inhoud[11], inhoud[12:]

    # De sessiesleutels: AES over een blok met een volgnummer (1 of 2), het nummer van het netwerk
    # (JoinNonce), het netwerk zelf (NetID) en ons eigen nummer (DevNonce), aangevuld tot 16 bytes.
    # Beide kanten kennen die waarden en de AppKey, dus beide komen op dezelfde sleutels uit.
    basis = joinnonce + netid + devnonce.to_bytes(2, "little") + bytes(7)
    kanalen = []
    if len(cflist) == 16 and cflist[15] == 0:       # type 0 = vijf frequenties van elk 3 bytes, in stappen van 100 Hz
        for i in range(0, 15, 3):
            frequentie = int.from_bytes(cflist[i:i + 3], "little")
            if frequentie:
                kanalen.append(frequentie / 10000)
    return {
        "devaddr": bytes(reversed(adres)),
        "nwkskey": _aes(appkey, b"\x01" + basis),
        "appskey": _aes(appkey, b"\x02" + basis),
        "rx1_dr_offset": (dlsettings >> 4) & 0x07,
        "rx2_datarate": dlsettings & 0x0F,
        "rx_delay_s": (rxdelay & 0x0F) or 1,        # 0 betekent ook 1 seconde
        "kanalen_mhz": kanalen,
    }


# ---------- uplink: een bericht met meetwaarden ----------
def _versleutel(appskey, adres, teller4, payload, richting=0):
    """Versleutelt de payload van een bericht (LoRaWAN 1.0.x, 4.3.3). richting: 0 = uplink, 1 = downlink.

    AES maakt uit het adres en de teller een rij willekeurig ogende bytes (de sleutelstroom); die
    wordt met xor over de payload gelegd. Omdat de teller elke keer anders is, is de sleutelstroom
    dat ook. Twee keer toepassen geeft weer de gewone payload.
    """
    geheim = bytearray(payload)
    for i in range(0, len(payload), 16):
        blok = b"\x01\x00\x00\x00\x00" + bytes([richting]) + adres + teller4 + b"\x00" + bytes([i // 16 + 1])
        sleutelstroom = _aes(appskey, blok)
        for j in range(min(16, len(payload) - i)):
            geheim[i + j] ^= sleutelstroom[j]
    return geheim


def bouw_uplink(devaddr, nwkskey, appskey, teller, payload, poort=1, opties=b"", bevestig=False):
    """Maakt een volledig uplinkbericht: 13 bytes van LoRaWAN plus de versleutelde payload.

    opties:   antwoorden op MAC-commando's van het netwerk (FOpts, hoogstens 15 bytes). Ze staan
              in de kop, niet versleuteld, en maken het bericht even veel bytes langer.
    bevestig: True zet de bevestiging (ACK) aan: "ik heb je vorige downlink ontvangen".

    devaddr, nwkskey, appskey: bytes zoals TTN ze toont (MSB).
    teller: de frame counter (FCnt). Hij moet bij elk bericht 1 hoger zijn; het netwerk weigert
            een teller die het al zag. Zo kan niemand een oud bericht opnieuw afspelen.
    In drie stappen:
      1. de payload versleutelen met de AppSKey       -> alleen de applicatie kan ze lezen
      2. de kop ervoor zetten: adres, teller, poort   -> het netwerk weet van wie het komt
      3. de handtekening (MIC) erachter, met de NwkSKey -> het netwerk weet dat het echt is
    """
    if len(opties) > MAX_OPTIES_BYTES:
        raise ValueError("hoogstens %d bytes aan opties in de kop" % MAX_OPTIES_BYTES)
    adres = bytes(reversed(devaddr))                # little-endian in het bericht
    teller4 = teller.to_bytes(4, "little")

    geheim = _versleutel(appskey, adres, teller4, payload)

    # MHDR | DevAddr | FCtrl | FCnt (alleen de laagste 2 bytes) | opties | FPort | payload
    fctrl = len(opties) | (FCTRL_BEVESTIGING if bevestig else 0)
    bericht = (bytes([MHDR_UPLINK]) + adres + bytes([fctrl]) + teller4[:2] + bytes(opties)
               + bytes([poort]) + bytes(geheim))

    # Blok B0 gaat vóór het bericht in de CMAC: richting (0 = uplink), adres, volledige teller, lengte.
    b0 = b"\x49\x00\x00\x00\x00\x00" + adres + teller4 + b"\x00" + bytes([len(bericht)])
    return bericht + cmac(nwkskey, b0 + bericht)[:MIC_BYTES]


def lees_uplink(bericht, nwkskey, appskey):
    """Het omgekeerde van bouw_uplink: wat het netwerk en de applicatie doen met een ontvangen bericht.

    Dient voor de tests. Geeft een dict met devaddr (MSB), teller, opties, bevestiging, poort,
    payload (ontcijferd) en mic_ok (klopt de handtekening?), of None als het geen uplink is.
    """
    if len(bericht) < 12 or bericht[0] not in (MHDR_UPLINK, MHDR_UPLINK_BEVESTIGD):
        return None
    adres = bytes(bericht[1:5])
    opties = bericht[5] & 0x0F                      # aantal optiebytes in de kop (meestal 0)
    teller = bericht[6] | bericht[7] << 8
    teller4 = teller.to_bytes(4, "little")
    kop = 8 + opties
    if len(bericht) < kop + MIC_BYTES:
        return None
    inhoud, mic = bytes(bericht[:-MIC_BYTES]), bytes(bericht[-MIC_BYTES:])
    b0 = b"\x49\x00\x00\x00\x00\x00" + adres + teller4 + b"\x00" + bytes([len(inhoud)])
    poort, payload = None, b""
    if len(inhoud) > kop:
        poort = inhoud[kop]
        payload = bytes(_versleutel(appskey, adres, teller4, inhoud[kop + 1:]))
    return {"devaddr": bytes(reversed(adres)), "teller": teller, "opties": inhoud[8:kop],
            "bevestiging": bool(bericht[5] & FCTRL_BEVESTIGING), "poort": poort, "payload": payload,
            "mic_ok": cmac(nwkskey, b0 + inhoud)[:MIC_BYTES] == mic}


# ---------- downlink: een bericht van het netwerk naar ons ----------
def lees_downlink(bericht, devaddr, nwkskey, appskey, vorige_teller=-1):
    """Leest een downlink en kijkt na of hij echt voor ons is (LoRaWAN 1.0.x, hoofdstuk 4).

    vorige_teller: de teller van de laatste downlink die we aanvaardden (-1 = nog geen). Het
                   netwerk telt zijn downlinks, net zoals wij onze uplinks; een teller die niet
                   hoger is dan de vorige is een oud bericht dat iemand opnieuw afspeelt.
    Geeft None bij een verkeerd soort bericht, een ander adres, een oude teller of een handtekening
    die niet klopt. Anders een dict met:
      teller           de teller van deze downlink
      mac              de bytes met MAC-commando's (lezen met lees_mac)
      poort, payload   gewone data voor de applicatie (bij ons niet gebruikt), ontcijferd
      wil_bevestiging  True als het netwerk een bevestiging terug wil
    """
    if len(bericht) < 12 or bericht[0] not in (MHDR_DOWNLINK, MHDR_DOWNLINK_BEVESTIGD):
        return None
    adres = bytes(bericht[1:5])
    if adres != bytes(reversed(devaddr)):
        return None                                 # voor een ander toestel
    kop = 8 + (bericht[5] & 0x0F)
    if len(bericht) < kop + MIC_BYTES:
        return None
    # In het bericht staan alleen de laagste 16 bits van de teller. De bovenste helft nemen we van
    # de vorige; is het resultaat niet hoger dan de vorige, dan is de teller over 65535 gegaan.
    teller = (max(vorige_teller, 0) & ~0xFFFF) | bericht[6] | bericht[7] << 8
    if teller <= vorige_teller:
        teller += 0x10000
    teller4 = teller.to_bytes(4, "little")
    inhoud, mic = bytes(bericht[:-MIC_BYTES]), bytes(bericht[-MIC_BYTES:])
    # Zelfde blok B0 als bij een uplink, maar met richting 1 (downlink).
    b0 = b"\x49\x00\x00\x00\x00\x01" + adres + teller4 + b"\x00" + bytes([len(inhoud)])
    if cmac(nwkskey, b0 + inhoud)[:MIC_BYTES] != mic:
        return None                                 # niet van ons netwerk, beschadigd of opnieuw afgespeeld
    poort, payload = None, b""
    if len(inhoud) > kop:
        poort = inhoud[kop]
        # Poort 0 = de payload bevat MAC-commando's en is versleuteld met de NwkSKey.
        sleutel = nwkskey if poort == 0 else appskey
        payload = bytes(_versleutel(sleutel, adres, teller4, inhoud[kop + 1:], richting=1))
    return {"teller": teller, "mac": payload if poort == 0 else inhoud[8:kop], "poort": poort,
            "payload": payload, "wil_bevestiging": bericht[0] == MHDR_DOWNLINK_BEVESTIGD}


def lees_mac(data):
    """Splitst de bytes met MAC-commando's in een lijst van (nummer, gegevens).

    Stopt bij een nummer dat niet in MAC_LENGTE staat: zonder de lengte is de rest niet te lezen.
    """
    commandos, i = [], 0
    while i < len(data):
        lengte = MAC_LENGTE.get(data[i])
        if lengte is None or i + 1 + lengte > len(data):
            break
        commandos.append((data[i], bytes(data[i + 1:i + 1 + lengte])))
        i += 1 + lengte
    return commandos


def bouw_status_antwoord(snr_db, batterij=BATTERIJ_NETSTROOM):
    """Het antwoord op de statusvraag van het netwerk (DevStatusAns): 3 bytes voor de opties van een uplink.

    snr_db:   hoe goed we de downlink met de vraag hoorden (signaal-ruisverhouding in dB). Het
              netwerk wil dat weten als "marge": een getal van -32 tot 31 in 6 bits.
    batterij: 0 = vaste voeding, 1 tot 254 = het peil van de batterij, 255 = niet te meten.
    """
    marge = max(-32, min(31, int(round(snr_db))))
    return bytes([MAC_STATUS, batterij, marge & 0x3F])
