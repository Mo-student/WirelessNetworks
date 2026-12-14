"""Radio: de LoRa-chip SX1262 van de Heltec WiFi LoRa 32 V4 aansturen (zenden en ontvangen).

Wat:    de klasse SX1262 zet bytes om in een LoRa-signaal en terug. heltec_v4() maakt er één aan
        met de pinnen van ons bord.
Waarom: MicroPython heeft geen ingebouwde LoRa. De chip hangt met vier draden (SPI) aan de ESP32
        en verwacht commando's uit zijn datasheet (Semtech SX1261/2, hoofdstuk 13).
Hoe:    toestel.py roept zend() op voor een uplink of een join request, en luister() + lees() om
        het antwoord op een join request op te vangen. Dit bestand weet niets van LoRaWAN: het
        zendt en ontvangt gewoon bytes.

Een commando is één byte die zegt wat je wil, gevolgd door de waarden. Vóór elk commando moet je
wachten tot de pin BUSY laag is: dan is de chip klaar met het vorige.

Zendvermogen: de V4 heeft na de SX1262 nog een versterkerchip. Wat uit de antenne komt, is wat de
SX1262 geeft plus die versterking. zend() rekent dat om en weigert meer dan wat in Europa mag
(limieten.MAX_VERMOGEN_DBM).
"""
import time

from limieten import MAX_VERMOGEN_DBM

# Meldingen van de chip (bits in de IRQ-status, datasheet 13.3.1)
TX_KLAAR = 0x0001       # het bericht is volledig verzonden
RX_KLAAR = 0x0002       # er is een bericht volledig ontvangen
KOP_OK = 0x0010         # de kop van een bericht is ontvangen: er is er dus een bezig
KOP_FOUT = 0x0020       # er was een signaal, maar de kop was onleesbaar
CRC_FOUT = 0x0040       # de controlesom van het bericht klopt niet


class SX1262:
    """Stuurt de SX1262 aan over SPI."""

    versterking = 0         # dB die een versterker na de SX1262 erbij doet (0 = er is er geen)
    zendpin = None          # pin die zo'n versterker in de zendstand zet: hoog tijdens het zenden

    def __init__(self, spi, cs, reset, busy, tcxo=0x02):
        self.spi, self.cs, self.busy = spi, cs, busy
        cs.init(cs.OUT, value=1)
        busy.init(busy.IN)
        reset.init(reset.OUT, value=0)              # de chip herstarten
        time.sleep_ms(5)
        reset.value(1)
        time.sleep_ms(10)
        self._cmd(0x80, 0x00)                       # standby
        naam = self.lees_register(0x0320, 6)        # op dit adres staat de naam van de chip
        if not naam.startswith(b"SX126"):
            raise OSError("SX1262 niet gevonden: de chip antwoordt %r, verwacht iets als b'SX1261'." % naam)
        self.naam = naam.decode()
        self._cmd(0x97, tcxo, 0x00, 0x01, 0x40)     # het kristal (TCXO) krijgt stroom via pin DIO3: 1,8 V, 5 ms opstarten
        self._cmd(0x07, 0x00, 0x00)                 # de foutmelding van het opstarten zonder kristal wissen
        self._cmd(0x89, 0x7F)                       # alles opnieuw afregelen, nu met het kristal
        self._cmd(0x96, 0x01)                       # zuinige voeding (DC-DC)
        self._cmd(0x9D, 0x01)                       # pin DIO2 schakelt de antenne tussen zenden en ontvangen
        self._cmd(0x8A, 0x01)                       # LoRa-modus
        self._cmd(0x8F, 0x00, 0x00)                 # buffer: begin op adres 0
        self._cmd(0x98, 0xD7, 0xDB)                 # afregelen voor de band 863-870 MHz

    # ---------- praten met de chip ----------
    def _wacht(self, timeout_ms=1000):
        """Wacht tot de chip klaar is met het vorige commando (pin BUSY laag)."""
        start = time.ticks_ms()
        while self.busy.value():
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                raise OSError("de SX1262 blijft bezet (pin BUSY blijft hoog)")

    def _cmd(self, *data):
        """Een commando sturen: CS laag, de bytes, CS hoog."""
        self._wacht()
        self.cs.value(0)
        self.spi.write(bytes(data))
        self.cs.value(1)

    def _vraag(self, aantal, *data):
        """Een commando dat iets teruggeeft. De eerste byte van het antwoord is de status: die valt weg."""
        self._wacht()
        self.cs.value(0)
        self.spi.write(bytes(data))
        antwoord = self.spi.read(aantal + 1)
        self.cs.value(1)
        return bytes(antwoord[1:])

    def lees_register(self, adres, aantal=1):
        return self._vraag(aantal, 0x1D, adres >> 8, adres & 0xFF)

    def schrijf_register(self, adres, *waarden):
        self._cmd(0x0D, adres >> 8, adres & 0xFF, *waarden)

    # ---------- wat zenden en ontvangen gemeen hebben ----------
    def _stel_in(self, mhz, sf, lengte, iq_omgekeerd=False, crc=True):
        """Frequentie, spreading factor en de vorm van het bericht instellen.

        iq_omgekeerd en crc: een gateway zendt naar een toestel met omgekeerde IQ en zonder CRC, een
        toestel zendt naar een gateway met gewone IQ en met CRC (LoRaWAN 1.0.x, 4.1). Zo horen
        toestellen elkaars berichten niet, en gateways elkaars antwoorden niet.
        """
        self._cmd(0x80, 0x00)                                   # standby
        # Frequentie in stappen van 0,95 Hz. Met gehele getallen gerekend: MicroPython op de ESP32 rekent
        # kommagetallen maar op 7 cijfers juist, en dan zit de frequentie er 25 Hz naast.
        frf = (round(mhz * 1000) * 1048576 + 500) // 1000
        self._cmd(0x86, frf >> 24, (frf >> 16) & 0xFF, (frf >> 8) & 0xFF, frf & 0xFF)
        # SF, bandbreedte 125 kHz (0x04), codering 4/5 (0x01), en bij SF11 en SF12 de trage stand (zie limieten.py)
        self._cmd(0x8B, sf, 0x04, 0x01, 1 if sf >= 11 else 0)
        # preambule 8 symbolen, met kop, lengte, CRC aan of uit, IQ gewoon of omgekeerd
        self._cmd(0x8C, 0x00, 0x08, 0x00, lengte, 0x01 if crc else 0x00, 0x01 if iq_omgekeerd else 0x00)
        # De datasheet (15.4) vraagt bij de IQ-keuze ook bit 2 van dit register: 1 bij gewone IQ, 0 bij omgekeerde.
        register = self.lees_register(0x0736)[0]
        self.schrijf_register(0x0736, register & ~0x04 if iq_omgekeerd else register | 0x04)
        self.schrijf_register(0x0740, 0x34, 0x44)               # sync word van publieke LoRaWAN-netwerken

    def stop(self):
        """De radio in rust zetten (standby) en oude meldingen wissen."""
        self._cmd(0x80, 0x00)
        self._cmd(0x02, 0xFF, 0xFF)

    # ---------- zenden ----------
    def zend(self, data, mhz, sf=7, vermogen_dbm=MAX_VERMOGEN_DBM, timeout_ms=5000):
        """Zendt één bericht uit en wacht tot de radio klaar is. Geeft de gemeten duur in ms terug.

        vermogen_dbm is wat uit de antenne moet komen. De SX1262 zelf krijgt dat min de versterking.
        De gemeten duur is iets langer dan de echte zendtijd: het aansturen zit erbij.
        """
        if vermogen_dbm > MAX_VERMOGEN_DBM:
            raise ValueError("in Europa hoogstens %d dBm op 868 MHz" % MAX_VERMOGEN_DBM)
        stand = max(-9, vermogen_dbm - self.versterking)        # lager dan -9 dBm kan de SX1262 niet
        self._stel_in(mhz, sf, len(data))
        self._cmd(0x95, 0x04, 0x07, 0x00, 0x01)                 # eindtrap van de SX1262 (waarden uit de datasheet)
        self._cmd(0x8E, stand & 0xFF, 0x04)                     # zendvermogen van de SX1262, zacht opkomen in 200 us
        self.schrijf_register(0x08D8, self.lees_register(0x08D8)[0] | 0x1E)     # beter bestand tegen een slechte antenne (datasheet 15.2)
        self._cmd(0x0E, 0x00, *data)                            # het bericht in de buffer
        self._cmd(0x08, 0x00, TX_KLAAR, 0, 0, 0, 0, 0, 0)       # alleen "klaar met zenden" melden
        self._cmd(0x02, 0xFF, 0xFF)                             # oude meldingen wissen
        if self.zendpin:
            self.zendpin.value(1)                               # versterker in de zendstand
        try:
            start = time.ticks_ms()
            self._cmd(0x83, 0x00, 0x00, 0x00)                   # zenden
            while not self._vraag(2, 0x12)[1] & TX_KLAAR:       # wachten op "TxDone"
                if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                    raise OSError("de radio meldt niet dat het zenden klaar is (timeout)")
                time.sleep_ms(2)
            return time.ticks_diff(time.ticks_ms(), start)
        finally:
            if self.zendpin:
                self.zendpin.value(0)                           # versterker terug in de ontvangststand
            self.stop()

    # ---------- ontvangen ----------
    def luister(self, mhz, sf=7, iq_omgekeerd=False, crc=True):
        """Zet de ontvanger aan op één kanaal en één spreading factor. Daarna lees() oproepen."""
        self._stel_in(mhz, sf, 0xFF, iq_omgekeerd, crc)
        self.schrijf_register(0x08AC, 0x96)                     # gevoeligste stand van de ontvanger
        masker = RX_KLAAR | KOP_OK | KOP_FOUT | CRC_FOUT
        self._cmd(0x08, masker >> 8, masker & 0xFF, 0, 0, 0, 0, 0, 0)
        self._cmd(0x02, 0xFF, 0xFF)                             # oude meldingen wissen
        self._cmd(0x82, 0xFF, 0xFF, 0xFF)                       # ontvangen, en blijven ontvangen

    def lees(self, timeout_ms=1000, uitloop_ms=3000):
        """Wacht op een bericht. Geeft (bytes, rssi in dBm, snr in dB, crc_ok) terug, of None na de timeout.

        Is bij de timeout al een kop ontvangen, dan is er een bericht bezig: het krijgt nog
        uitloop_ms om af te raken.
        """
        start = time.ticks_ms()
        grens = timeout_ms
        verlengd = False
        while True:
            hoog, laag = self._vraag(2, 0x12)
            irq = hoog << 8 | laag
            if irq & (RX_KLAAR | KOP_FOUT):
                break
            if irq & KOP_OK and not verlengd:
                grens += uitloop_ms
                verlengd = True
            if time.ticks_diff(time.ticks_ms(), start) > grens:
                return None
            time.sleep_ms(5)
        self._cmd(0x02, 0xFF, 0xFF)
        if not irq & RX_KLAAR:
            return b"", 0, 0, False                             # er was iets, maar de kop was onleesbaar
        lengte, begin = self._vraag(2, 0x13)                    # waar in de buffer het bericht staat
        data = self._vraag(lengte, 0x1E, begin)
        rssi, snr, _ = self._vraag(3, 0x14)                     # signaalsterkte en signaal-ruisverhouding
        if snr > 127:
            snr -= 256
        return data, -rssi / 2, snr / 4, not irq & CRC_FOUT

    def fouten(self):
        """De foutbits van de chip (0 = geen). Bit 5 = het kristal start niet."""
        hoog, laag = self._vraag(2, 0x17)
        return hoog << 8 | laag


def heltec_v4():
    """Maakt de radio van een Heltec WiFi LoRa 32 V4, versie 4.3.

    Pinnen en versterking uit de Meshtastic-firmware (variant heltec_v4 en LoRaFEMInterface.cpp).
    Naast de SX1262 zit een versterkerchip (FEM), bij versie 4.3 een KCT8103L: pin 5 laag = ontvangen
    via de voorversterker, pin 5 hoog = zenden via de zendversterker. Die doet er ongeveer 13 dB bij.
    Versie 4.2 heeft een andere chip (GC1109) met andere pinnen: daarvoor klopt het zenden hier niet.
    """
    from machine import Pin, SPI
    Pin(7, Pin.OUT, value=1)        # voeding van de versterkerchip
    Pin(2, Pin.OUT, value=1)        # versterkerchip aan
    spi = SPI(1, baudrate=2_000_000, polarity=0, phase=0, sck=Pin(9), mosi=Pin(10), miso=Pin(11))
    radio = SX1262(spi, Pin(8), Pin(12), Pin(13))
    radio.zendpin = Pin(5, Pin.OUT, value=0)
    radio.versterking = 13
    return radio
