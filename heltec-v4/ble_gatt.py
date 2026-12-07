"""De ESP32 als BLE-central: zoekt de Pico op naam, verbindt en leest de kenmerken (GATT).

De Pico (code.py van het team) is de peripheral en GATT-server: hij biedt een service aan met per
meetwaarde een kenmerk waarin de waarde als tekst staat, bv. b"21.4". Deze klasse is de GATT-client.
Ze gebruikt de ingebouwde module 'bluetooth' van MicroPython; daar komt elk antwoord binnen als een
gebeurtenis (IRQ), daarom wacht elke stap op een vlag die de gebeurtenis zet.
"""
import time
import bluetooth

# UUID's van het team (code.py). def3 en def4 zijn nieuw, voor de BMP280.
SERVICE = "12345678-1234-5678-1234-56789abcdef0"
KENMERKEN = {
    "lux": "12345678-1234-5678-1234-56789abcdef1",
    "vocht": "12345678-1234-5678-1234-56789abcdef2",
    "temp": "12345678-1234-5678-1234-56789abcdef3",
    "druk": "12345678-1234-5678-1234-56789abcdef4",
}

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
    def __init__(self, naam):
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
        start = time.ticks_ms()
        while not self._klaar:
            if time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return False
            time.sleep_ms(20)
        return True

    @property
    def verbonden(self):
        return self.verbinding is not None

    def verbind(self, scan_ms=8000):
        """Zoekt de Pico, verbindt en zoekt de kenmerken op. Geeft True als dat gelukt is."""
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
        """Leest elk kenmerk dat de Pico heeft. Geeft bv. {'temp': 21.4, 'druk': 1013.2} terug."""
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
