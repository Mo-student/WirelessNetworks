"""LoRaWAN-zender voor een RFM95 / Adafruit RFM9x (chip SX1276) op MicroPython.

Doet hetzelfde als TinyLoRa uit de les (Lab_Lora, dia 15-17), maar voor MicroPython op een ESP32:
ABP (Activation By Personalization), alleen uplink, band EU868.

Een LoRaWAN-bericht maken gaat in drie stappen (functie bouw_uplink):
  1. de meetwaarden versleutelen met de AppSKey   -> alleen de applicatie kan ze lezen
  2. de kop ervoor zetten: adres van het toestel, teller, poort
  3. een handtekening (MIC) berekenen met de NwkSKey -> het netwerk weet dat het bericht echt is
Daarna zendt de radio het bericht uit op een van de drie EU868-kanalen (klasse RFM9x).
"""
import os
import time

try:
    from cryptolib import aes          # MicroPython
except ImportError:
    from ucryptolib import aes         # oudere versies van MicroPython

KANALEN_MHZ = (868.1, 868.3, 868.5)    # de drie kanalen die elke EU868-gateway beluistert


# ---------- stap 1 tot 3: het bericht ----------
def _aes(sleutel, blok):
    """Eén blok van 16 bytes versleutelen met AES-128 (ECB)."""
    return aes(sleutel, 1).encrypt(blok)


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _schuif(blok):
    """Hulpsleutel voor CMAC (RFC 4493): 1 bit naar links, met een vaste correctie."""
    n = int.from_bytes(blok, "big") << 1
    if blok[0] & 0x80:
        n ^= 0x87
    return (n & ((1 << 128) - 1)).to_bytes(16, "big")


def cmac(sleutel, data):
    """AES-CMAC (RFC 4493): de handtekening waar de MIC van LoRaWAN uit komt."""
    k1 = _schuif(_aes(sleutel, bytes(16)))
    k2 = _schuif(k1)
    n = max(1, (len(data) + 15) // 16)
    laatste = data[(n - 1) * 16:]
    if len(laatste) == 16:
        laatste = _xor(laatste, k1)
    else:
        laatste = _xor(laatste + b"\x80" + bytes(15 - len(laatste)), k2)
    x = bytes(16)
    for i in range(n - 1):
        x = _aes(sleutel, _xor(x, data[i * 16:(i + 1) * 16]))
    return _aes(sleutel, _xor(x, laatste))


def _versleutel(appskey, adres, teller4, payload):
    """Versleutelt de payload van een uplink. Twee keer toepassen geeft weer de gewone payload."""
    geheim = bytearray(payload)
    for i in range(0, len(payload), 16):
        blok = b"\x01\x00\x00\x00\x00\x00" + adres + teller4 + b"\x00" + bytes([i // 16 + 1])
        sleutelstroom = _aes(appskey, blok)
        for j in range(min(16, len(payload) - i)):
            geheim[i + j] ^= sleutelstroom[j]
    return geheim


def bouw_uplink(devaddr, nwkskey, appskey, teller, payload, poort=1):
    """Maakt het volledige LoRaWAN-bericht (unconfirmed uplink).

    devaddr, nwkskey, appskey: bytes, in de volgorde waarin TTN ze toont (MSB).
    teller: de frame counter, moet bij elk bericht 1 hoger zijn.
    """
    adres = bytes(reversed(devaddr))            # in het bericht staat het adres omgekeerd
    teller4 = teller.to_bytes(4, "little")

    # 1. payload versleutelen met de AppSKey
    geheim = _versleutel(appskey, adres, teller4, payload)

    # 2. kop: type bericht (0x40) | adres | FCtrl | teller (2 bytes) | poort
    bericht = b"\x40" + adres + b"\x00" + teller4[:2] + bytes([poort]) + bytes(geheim)

    # 3. handtekening (MIC) met de NwkSKey: de eerste 4 bytes van de CMAC
    b0 = b"\x49\x00\x00\x00\x00\x00" + adres + teller4 + b"\x00" + bytes([len(bericht)])
    return bericht + cmac(nwkskey, b0 + bericht)[:4]


def lees_uplink(bericht, nwkskey, appskey):
    """Het omgekeerde van bouw_uplink: wat een gateway en TTN samen doen met een ontvangen bericht.

    Geeft een dict terug met devaddr (zoals TTN het toont), teller, poort, payload (ontcijferd)
    en mic_ok (klopt de handtekening met deze NwkSKey?). Geeft None als het geen uplink is.
    """
    if len(bericht) < 12 or bericht[0] not in (0x40, 0x80):     # 0x40 = uplink zonder bevestiging, 0x80 = met
        return None
    adres = bytes(bericht[1:5])
    opties = bericht[5] & 0x0F                                  # extra bytes in de kop (hier altijd 0)
    teller = bericht[6] | bericht[7] << 8
    teller4 = teller.to_bytes(4, "little")
    kop = 8 + opties
    if len(bericht) < kop + 4:
        return None
    inhoud, mic = bytes(bericht[:-4]), bytes(bericht[-4:])
    b0 = b"\x49\x00\x00\x00\x00\x00" + adres + teller4 + b"\x00" + bytes([len(inhoud)])
    poort, payload = None, b""
    if len(inhoud) > kop:
        poort = inhoud[kop]
        payload = bytes(_versleutel(appskey, adres, teller4, inhoud[kop + 1:]))
    return {"devaddr": bytes(reversed(adres)), "teller": teller, "poort": poort, "payload": payload,
            "mic_ok": cmac(nwkskey, b0 + inhoud)[:4] == mic}


# ---------- de radio ----------
class RFM9x:
    """Stuurt de SX1276 aan over SPI: zenden, en ontvangen om te testen."""

    def __init__(self, spi, cs):
        self.spi = spi
        self.cs = cs
        cs.init(cs.OUT, value=1)
        versie = self._lees(0x42)
        if versie != 0x12:
            raise OSError("RFM9x niet gevonden: versieregister = 0x%02X, verwacht 0x12. "
                          "Controleer SCK, MISO, MOSI, CS en de voeding." % versie)
        self._schrijf(0x01, 0x00)               # slapen
        time.sleep_ms(10)
        self._schrijf(0x01, 0x80)               # LoRa-modus aan (kan alleen in slaap)
        time.sleep_ms(10)

    def _lees(self, register):
        self.cs.value(0)
        self.spi.write(bytes([register & 0x7F]))
        waarde = self.spi.read(1)[0]
        self.cs.value(1)
        return waarde

    def _schrijf(self, register, waarde):
        self.cs.value(0)
        self.spi.write(bytes([register | 0x80, waarde]))
        self.cs.value(1)

    def zend(self, data, mhz, sf=7, vermogen_dbm=14, timeout_ms=5000):
        """Zendt één bericht uit en wacht tot de radio klaar is. Geeft de zendtijd in ms terug."""
        if not 2 <= vermogen_dbm <= 17:
            raise ValueError("vermogen tussen 2 en 17 dBm (in Europa hoogstens 14)")
        self._schrijf(0x01, 0x81)                               # standby
        frf = round(mhz * 16384)                                # frequentie in stappen van 61,035 Hz
        self._schrijf(0x06, (frf >> 16) & 0xFF)
        self._schrijf(0x07, (frf >> 8) & 0xFF)
        self._schrijf(0x08, frf & 0xFF)
        self._schrijf(0x09, 0x80 | (vermogen_dbm - 2))          # zendvermogen via PA_BOOST
        self._schrijf(0x1D, 0x72)                               # bandbreedte 125 kHz, codering 4/5
        self._schrijf(0x1E, (sf << 4) | 0x04)                   # spreading factor, CRC aan
        self._schrijf(0x26, 0x0C if sf >= 11 else 0x04)
        self._schrijf(0x20, 0x00)                               # preambule van 8 symbolen
        self._schrijf(0x21, 0x08)
        self._schrijf(0x39, 0x34)                               # sync word van publieke LoRaWAN-netwerken
        self._schrijf(0x33, 0x27)                               # IQ niet omgekeerd (uplink)
        self._schrijf(0x3B, 0x1D)
        self._schrijf(0x40, 0x40)                               # pin G0 gaat hoog als het zenden klaar is
        self._schrijf(0x0E, 0x00)                               # buffer: begin op adres 0
        self._schrijf(0x0D, 0x00)
        self.cs.value(0)
        self.spi.write(b"\x80" + bytes(data))                   # het bericht in de buffer
        self.cs.value(1)
        self._schrijf(0x22, len(data))
        self._schrijf(0x12, 0xFF)                               # oude meldingen wissen
        start = time.ticks_ms()
        self._schrijf(0x01, 0x83)                               # zenden
        while not self._lees(0x12) & 0x08:                      # wachten op "TxDone"
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                self._schrijf(0x01, 0x80)
                raise OSError("de radio meldt niet dat het zenden klaar is (timeout)")
            time.sleep_ms(2)
        duur = time.ticks_diff(time.ticks_ms(), start)
        self._schrijf(0x12, 0xFF)
        self._schrijf(0x01, 0x80)                               # terug slapen
        return duur

    # ---------- ontvangen (om thuis te testen zonder gateway) ----------
    def luister(self, mhz, sf=7):
        """Zet de ontvanger aan op één kanaal en één spreading factor. Daarna telkens lees() oproepen."""
        self._schrijf(0x01, 0x81)                               # standby
        frf = round(mhz * 16384)
        self._schrijf(0x06, (frf >> 16) & 0xFF)
        self._schrijf(0x07, (frf >> 8) & 0xFF)
        self._schrijf(0x08, frf & 0xFF)
        self._schrijf(0x0C, 0x23)                               # gevoeligste stand van de ontvanger
        self._schrijf(0x1D, 0x72)                               # bandbreedte 125 kHz, codering 4/5
        self._schrijf(0x1E, (sf << 4) | 0x04)
        self._schrijf(0x26, 0x0C if sf >= 11 else 0x04)
        self._schrijf(0x20, 0x00)
        self._schrijf(0x21, 0x08)
        self._schrijf(0x39, 0x34)                               # sync word van publieke LoRaWAN-netwerken
        self._schrijf(0x33, 0x27)                               # IQ niet omgekeerd (uplink)
        self._schrijf(0x3B, 0x1D)
        self._schrijf(0x0F, 0x00)                               # buffer voor ontvangst: begin op adres 0
        self._schrijf(0x0D, 0x00)
        self._schrijf(0x12, 0xFF)                               # oude meldingen wissen
        self._schrijf(0x01, 0x85)                               # ontvangen, en blijven ontvangen

    def lees(self, timeout_ms=1000):
        """Wacht op een bericht. Geeft (bytes, rssi in dBm, snr in dB, crc_ok) terug, of None na de timeout."""
        start = time.ticks_ms()
        while True:
            irq = self._lees(0x12)
            if irq & 0x40:                                      # "RxDone"
                break
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return None
            time.sleep_ms(5)
        self._schrijf(0x12, 0xFF)
        lengte = self._lees(0x13)
        self._schrijf(0x0D, self._lees(0x10))                   # naar het begin van het laatste bericht in de buffer
        data = bytes(self._lees(0x00) for _ in range(lengte))
        snr = self._lees(0x19)
        if snr > 127:
            snr -= 256
        rssi = self._lees(0x1A) - 157
        return data, rssi, snr / 4, not irq & 0x20


# ---------- alles samen ----------
class LoRaWAN:
    """Houdt de sleutels en de teller bij en zendt berichten naar The Things Network."""

    def __init__(self, radio, devaddr, nwkskey, appskey, tellerbestand="teller.txt"):
        if len(devaddr) != 4 or len(nwkskey) != 16 or len(appskey) != 16:
            raise ValueError("DEVADDR is 4 bytes, NWKSKEY en APPSKEY zijn elk 16 bytes")
        self.radio = radio
        self.devaddr, self.nwkskey, self.appskey = bytes(devaddr), bytes(nwkskey), bytes(appskey)
        self.tellerbestand = tellerbestand
        try:
            with open(tellerbestand) as f:
                self.teller = int(f.read())
        except (OSError, ValueError):
            self.teller = 0

    def zend(self, payload, poort=1, sf=7, mhz=None):
        """Zendt de payload. Geeft (teller, kanaal in MHz, zendtijd in ms) terug.

        Zonder mhz kiest hij telkens een van de drie kanalen, zoals LoRaWAN vraagt.
        """
        if mhz is None:
            mhz = KANALEN_MHZ[os.urandom(1)[0] % len(KANALEN_MHZ)]
        bericht = bouw_uplink(self.devaddr, self.nwkskey, self.appskey, self.teller, payload, poort)
        duur = self.radio.zend(bericht, mhz, sf)
        gebruikt = self.teller
        self.teller += 1
        # De teller bewaren: na een herstart moet hij verder tellen, anders weigert TTN de berichten.
        with open(self.tellerbestand, "w") as f:
            f.write(str(self.teller))
        return gebruikt, mhz, duur
