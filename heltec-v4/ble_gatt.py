"""BLE: de Heltec V4 zoekt de Pico, verbindt en leest de meetwaarden (GAP en GATT).

Wat:    de klasse PicoLezer vindt de Pico op zijn naam, maakt verbinding en leest per meetwaarde
        een kenmerk (characteristic) uit.
Waarom: de sensoren hangen aan de Pico, de LoRa-radio zit op de V4. BLE overbrugt de paar meter
        ertussen met weinig stroom.
Hoe:    main.py maakt één PicoLezer en roept verbind() en lees() op. Wat lees() teruggeeft, gaat
        naar payload.py.

De twee lagen van BLE (cursus: Module3_PAN, GAP en GATT):
  GAP   wie is er en wie verbindt met wie. De Pico adverteert zijn naam (peripheral); de V4 scant
        en start de verbinding (central).
  GATT  hoe je daarna gegevens uitwisselt. De Pico is de server: hij biedt een service aan met per
        meetwaarde een kenmerk waarin de waarde als tekst staat, bv. b"21.4". De V4 is de client:
        hij zoekt de kenmerken op en leest ze.

De module 'bluetooth' van MicroPython meldt elk antwoord als een gebeurtenis (IRQ). Daarom zet
_gebeurtenis() telkens een vlag en wacht elke stap met _wacht() tot die vlag er is.
"""
import time
import bluetooth

# De UUID's (128-bit nummers) die de Pico gebruikt, afgesproken in het team (code.py van de Pico).
# SERVICE staat hier ter informatie: de V4 zoekt de twee kenmerken op hun eigen UUID, niet op de service.
SERVICE = "12345678-1234-5678-1234-56789abcdef0"
KENMERKEN = {
    "lux": "12345678-1234-5678-1234-56789abcdef1",      # licht, in lux
    "vocht": "12345678-1234-5678-1234-56789abcdef2",    # bodemvocht, in %
}

# De nummers waarmee MicroPython een gebeurtenis aanduidt (documentatie van de module bluetooth).
_SCAN_RESULTAAT = 5
_SCAN_KLAAR = 6
_VERBONDEN = 7
_VERBROKEN = 8
_KENMERK_GEVONDEN = 11
_KENMERKEN_KLAAR = 12
_LEES_RESULTAAT = 15
_LEES_KLAAR = 16


def naam_uit_advertentie(adv):
    """Een advertentie is een rij stukjes [lengte][type][data]; type 0x09 of 0x08 is de naam."""
    i = 0
    while i + 1 < len(adv) and adv[i]:
        if adv[i + 1] in (0x08, 0x09):
            return bytes(adv[i + 2:i + 1 + adv[i]]).decode("utf-8", "ignore")
        i += 1 + adv[i]
    return None


class PicoLezer:
    """De V4 als central (GAP) en client (GATT) voor één Pico."""

    def __init__(self, naam):
        """naam: de naam waarmee de Pico adverteert, bv. "PicoLux"."""
        self.naam = naam
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        self.ble.irq(self._gebeurtenis)
        self._uuids = {bluetooth.UUID(u): k for k, u in KENMERKEN.items()}
        self._reset()

    def _reset(self):
        self.verbinding = None          # nummer van de verbinding, None = niet verbonden
        self.handles = {}               # naam van het kenmerk -> handle
        self.rssi = None
        self._adres = None
        self._klaar = False
        self._gelezen = None

    def _gebeurtenis(self, event, data):
        """Wordt door MicroPython opgeroepen bij elk antwoord van de BLE-chip."""
        if event == _SCAN_RESULTAAT:
            adres_type, adres, adv_type, rssi, adv = data
            if self._adres is None and naam_uit_advertentie(bytes(adv)) == self.naam:
                self._adres = (adres_type, bytes(adres))
                self.rssi = rssi
                self.ble.gap_scan(None)             # gevonden: stop met scannen
        elif event == _SCAN_KLAAR:
            self._klaar = True
        elif event == _VERBONDEN:
            self.verbinding = data[0]
            self._klaar = True
        elif event == _VERBROKEN:
            if data[0] == self.verbinding:      # een late melding over een oude verbinding negeren
                self._reset()
            self._klaar = True
        elif event == _KENMERK_GEVONDEN:
            uuid = bluetooth.UUID(data[4])
            if uuid in self._uuids:
                self.handles[self._uuids[uuid]] = data[2]
        elif event == _KENMERKEN_KLAAR:
            self._klaar = True
        elif event == _LEES_RESULTAAT:
            self._gelezen = bytes(data[2])
        elif event == _LEES_KLAAR:
            self._klaar = True

    def _wacht(self, timeout_ms):
        """Wacht tot _gebeurtenis() de vlag _klaar zet. Geeft False als dat te lang duurt."""
        start = time.ticks_ms()
        while not self._klaar:
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return False
            time.sleep_ms(20)
        return True

    @property
    def verbonden(self):
        return self.verbinding is not None

    def verbreek(self):
        """Verbreekt de verbinding en stopt een scan of verbindingspoging die nog loopt.
        Anders blijft de BLE-stack bezet en geeft de volgende scan OSError 16 (EBUSY)."""
        for stap in (lambda: self.ble.gap_scan(None),
                     lambda: self.ble.gap_connect(None),
                     lambda: self.ble.gap_disconnect(self.verbinding) if self.verbonden else None):
            try:
                stap()
            except OSError:
                pass                # er liep niets: in orde
        self._reset()

    def verbind(self, scan_ms=8000):
        """Zoekt de Pico, verbindt en zoekt de kenmerken op. Geeft True als dat gelukt is.
        Een fout van de BLE-stack geeft ook False: de brug probeert het later opnieuw."""
        try:
            if self._verbind(scan_ms):
                return True
        except OSError as fout:
            print("BLE-fout:", fout)
        self.verbreek()
        return False

    def _verbind(self, scan_ms):
        self._reset()
        self.ble.gap_scan(scan_ms, 60_000, 30_000, True)    # actief scannen: ook de scan response met de naam
        self._wacht(scan_ms + 2000)
        if self._adres is None:
            return False
        self._klaar = False
        self.ble.gap_connect(self._adres[0], self._adres[1])
        if not self._wacht(8000) or not self.verbonden:
            return False
        self._klaar = False
        self.ble.gattc_discover_characteristics(self.verbinding, 1, 0xFFFF)
        self._wacht(8000)
        return self.verbonden and bool(self.handles)

    def lees(self):
        """Leest elk kenmerk dat de Pico heeft. Geeft bv. {'lux': 503.0, 'vocht': 45.2} terug."""
        waarden = {}
        for naam, handle in self.handles.items():
            if not self.verbonden:
                break
            self._klaar, self._gelezen = False, None
            try:
                self.ble.gattc_read(self.verbinding, handle)
            except OSError:
                break
            if self._wacht(4000) and self._gelezen:
                try:
                    waarden[naam] = float(self._gelezen.decode())
                except ValueError:
                    pass                # geen getal: overslaan
        return waarden
