"""Tests van toestel.py met een nagemaakte radio: aanmelden, tellers, vensters en de limieten."""
import json
import time

import pytest

import limieten
import lorawan
import toestel as toestel_module
from referentie import netwerk_downlink, netwerk_join_accept, netwerk_sessiesleutels
from toestel import Toestel

h = bytes.fromhex
APPKEY = h("000102030405060708090a0b0c0d0e0f")
JOINEUI = h("70b3d57ed0000001")
DEVEUI = h("0011223344556677")
JOINNONCE, NETID, DEVADDR = h("000007"), h("130000"), h("260B5E6F")


class NepRadio:
    """Doet alsof het een SX1262 is: onthoudt wat verzonden is en antwoordt wat de test klaarzet."""

    def __init__(self):
        self.verzonden = []         # (bytes, MHz, SF)
        self.geluisterd = []        # (tijdstip, MHz, SF, iq_omgekeerd, crc)
        self.antwoord_op = {}       # (MHz, SF) -> bytes die op dat kanaal binnenkomen
        self._nu = None

    def zend(self, data, mhz, sf=7):
        self.verzonden.append((bytes(data), mhz, sf))
        time.sleep_ms(60)
        return 60

    def luister(self, mhz, sf=7, iq_omgekeerd=False, crc=True):
        self.geluisterd.append((time.ticks_ms(), mhz, sf, iq_omgekeerd, crc))
        self._nu = (mhz, sf)

    def lees(self, timeout_ms=1000):
        if self._nu in self.antwoord_op:
            return self.antwoord_op[self._nu], -50.0, 9.0, True
        time.sleep_ms(timeout_ms)
        return None

    def stop(self):
        pass


@pytest.fixture
def bestand(tmp_path):
    """Een sessiebestand waarin het join-nummer op 0 staat, zodat de tests voorspelbaar zijn."""
    pad = tmp_path / "sessie.json"
    pad.write_text('{"devnonce": 0}')
    return str(pad)


def nieuw(bestand, radio=None, **opties):
    return Toestel(radio or NepRadio(), sessiebestand=bestand, vast_kanaal=868.1, **opties)


# ---------- ABP en de limieten ----------
def test_abp_zendt_en_telt(bestand):
    t = nieuw(bestand)
    assert not t.aangemeld
    with pytest.raises(OSError):
        t.zend(b"\x00\x00\x00\x00")
    t.abp(DEVADDR, bytes(16), bytes(16))
    teller, mhz, duur = t.zend(b"\x11\xaf\x01\xf7")
    assert (teller, mhz) == (0, 868.1)
    bericht = t.radio.verzonden[0][0]
    assert lorawan.lees_uplink(bericht, bytes(16), bytes(16))["payload"] == b"\x11\xaf\x01\xf7"
    assert json.load(open(bestand))["teller"] == 1          # de volgende teller staat al bewaard


def test_te_vroeg_zenden_wordt_geweigerd(bestand, klok):
    t = nieuw(bestand)
    t.abp(DEVADDR, bytes(16), bytes(16))
    t.zend(bytes(4))
    with pytest.raises(limieten.LimietFout):
        t.zend(bytes(4))
    assert len(t.radio.verzonden) == 1 and t.teller == 1    # niets verzonden, teller niet verbruikt
    minstens, _ = limieten.min_interval_s(4, 7)
    # de wachttijd telt vanaf het einde van de zending (60 ms); het luisteren daarna gaat er al af
    assert t.wacht_nog_s() == pytest.approx(minstens - (klok.ms - 60) / 1000, abs=0.1)
    klok.ms += int(minstens * 1000) + 1
    assert t.zend(bytes(4))[0] == 1


def test_te_grote_payload_wordt_geweigerd(bestand):
    t = nieuw(bestand, sf=12)
    t.abp(DEVADDR, bytes(16), bytes(16))
    with pytest.raises(limieten.LimietFout):
        t.zend(bytes(52))                                   # op SF12 mag hoogstens 51 bytes
    assert t.radio.verzonden == [] and t.teller == 0
    t.zend(bytes(51))


def test_spreading_factor_die_niet_bestaat(bestand):
    with pytest.raises(limieten.LimietFout):
        nieuw(bestand, sf=13)


def test_teller_gaat_verder_na_een_herstart(bestand, klok):
    t = nieuw(bestand)
    t.abp(DEVADDR, bytes(16), bytes(16))
    t.zend(bytes(4))
    herstart = nieuw(bestand)
    herstart.abp(DEVADDR, bytes(16), bytes(16))
    assert herstart.teller == 1
    ander = nieuw(bestand)
    ander.abp(h("26000001"), bytes(16), bytes(16))          # een ander adres begint weer bij 0
    assert ander.teller == 0


def test_zonder_vast_kanaal_een_van_de_drie(bestand):
    t = Toestel(NepRadio(), sessiebestand=bestand)
    t.abp(DEVADDR, bytes(16), bytes(16))
    assert t.zend(bytes(4))[1] in toestel_module.KANALEN_MHZ


# ---------- OTAA ----------
def antwoord_voor(devnonce, **opties):
    return netwerk_join_accept(APPKEY, JOINNONCE, NETID, DEVADDR, **opties)


def test_join_in_venster_1(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = antwoord_voor(0)
    t = nieuw(bestand, radio)
    assert t.join(JOINEUI, DEVEUI, APPKEY) is True
    assert t.aangemeld and t.wijze == "OTAA" and t.teller == 0 and t.devnonce == 1
    assert radio.verzonden[0][0] == lorawan.bouw_join_request(JOINEUI, DEVEUI, APPKEY, 0)
    # venster 1: 5 s na het einde van het verzoek (60 ms), min de marge, met omgekeerde IQ en zonder CRC
    assert radio.geluisterd == [(60 + 5000 - toestel_module.MARGE_MS, 868.1, 7, True, False)]
    nwkskey, appskey = netwerk_sessiesleutels(APPKEY, JOINNONCE, NETID, 0)
    assert (t.devaddr, t.nwkskey, t.appskey) == (DEVADDR, nwkskey, appskey)


def test_na_de_join_leest_het_netwerk_onze_uplink(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = antwoord_voor(0)
    t = nieuw(bestand, radio)
    t.join(JOINEUI, DEVEUI, APPKEY)
    klok.ms += 10000                                        # de duty cycle van het join request uitzitten
    t.zend(b"\x11\xaf\x01\xf7")
    nwkskey, appskey = netwerk_sessiesleutels(APPKEY, JOINNONCE, NETID, 0)
    gelezen = lorawan.lees_uplink(radio.verzonden[1][0], nwkskey, appskey)
    assert gelezen == {"devaddr": DEVADDR, "teller": 0, "opties": b"", "bevestiging": False, "poort": 1,
                       "payload": b"\x11\xaf\x01\xf7", "mic_ok": True}


def test_join_in_venster_2(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(toestel_module.RX2_MHZ, toestel_module.JOIN_RX2_SF)] = antwoord_voor(0)
    t = nieuw(bestand, radio)
    assert t.join(JOINEUI, DEVEUI, APPKEY) is True
    (start1, *_), (start2, mhz2, sf2, iq2, crc2) = radio.geluisterd
    assert start1 == 60 + 5000 - toestel_module.MARGE_MS
    assert start2 == 60 + 6000 - toestel_module.MARGE_MS
    assert (mhz2, sf2, iq2, crc2) == (869.525, 12, True, False)


def test_zonder_bestand_begint_het_join_nummer_willekeurig(tmp_path):
    nummers = {Toestel(NepRadio(), sessiebestand=str(tmp_path / ("s%d.json" % i))).devnonce for i in range(20)}
    assert len(nummers) > 1 and all(0 <= n <= 0xFFFF for n in nummers)


def test_mislukte_join_verbruikt_het_nummer_en_moet_wachten(bestand, klok):
    t = nieuw(bestand)
    assert t.join(JOINEUI, DEVEUI, APPKEY) is False
    assert not t.aangemeld and t.devnonce == 1
    assert json.load(open(bestand))["devnonce"] == 1
    assert nieuw(bestand).devnonce == 1                     # ook na een herstart keert nummer 0 niet terug


def test_join_meteen_opnieuw_wordt_geweigerd(bestand, klok):
    t = nieuw(bestand)
    t.radio.lees = lambda timeout_ms=1000: None             # de vensters kosten hier geen tijd
    t.join(JOINEUI, DEVEUI, APPKEY)
    with pytest.raises(limieten.LimietFout):
        t.join(JOINEUI, DEVEUI, APPKEY)
    klok.ms += 7000                                         # 100 x 61,7 ms = 6,2 s zwijgen
    t.join(JOINEUI, DEVEUI, APPKEY)
    assert [lorawan.bouw_join_request(JOINEUI, DEVEUI, APPKEY, n) for n in (0, 1)] == [v[0] for v in t.radio.verzonden]


def test_antwoord_voor_een_ander_verzoek_wordt_geweigerd(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = netwerk_join_accept(b"\x55" * 16, JOINNONCE, NETID, DEVADDR)
    assert nieuw(bestand, radio).join(JOINEUI, DEVEUI, APPKEY) is False


def test_sessie_hervatten_na_een_herstart(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = antwoord_voor(0)
    t = nieuw(bestand, radio)
    t.join(JOINEUI, DEVEUI, APPKEY)
    klok.ms += 10000
    t.zend(bytes(4))
    herstart = nieuw(bestand)
    assert herstart.hervat_otaa(DEVEUI) is True
    assert (herstart.devaddr, herstart.nwkskey, herstart.appskey, herstart.teller) == (t.devaddr, t.nwkskey, t.appskey, 1)
    assert nieuw(bestand).hervat_otaa(h("ffffffffffffffff")) is False     # sessie van een ander toestel


# ---------- na een uplink: luisteren en antwoorden (klasse A) ----------
NWK, APP = bytes(range(16)), bytes(range(16, 32))


def abp_toestel(bestand, radio=None, **opties):
    t = nieuw(bestand, radio, **opties)
    t.abp(DEVADDR, NWK, APP)
    return t


def test_na_een_uplink_twee_vensters(bestand, klok):
    t = abp_toestel(bestand)
    t.zend(bytes(4))
    # ABP: venster 1 na 1 s op het kanaal en de SF van de uplink, venster 2 na 2 s op 869,525 MHz SF9
    marge = toestel_module.MARGE_MS
    assert t.radio.geluisterd == [(60 + 1000 - marge, 868.1, 7, True, False), (60 + 2000 - marge, 869.525, 9, True, False)]
    assert t.ontvangen is None


def test_luisteren_uit(bestand):
    t = abp_toestel(bestand, luister=False)
    t.zend(bytes(4))
    assert t.radio.geluisterd == [] and t.ontvangen is None


def test_statusvraag_wordt_beantwoord_met_de_volgende_uplink(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(868.1, 7)] = netwerk_downlink(DEVADDR, NWK, 0, opties=b"\x06")
    t.zend(h("11af01f7"))
    assert t.ontvangen["vragen"] == ["status (beantwoord met de volgende uplink)"]
    assert t.teller_down == 0 and json.load(open(bestand))["teller_down"] == 0
    assert len(radio.geluisterd) == 1                       # gevonden in venster 1: venster 2 is niet nodig
    assert lorawan.lees_uplink(radio.verzonden[0][0], NWK, APP)["opties"] == b""

    del radio.antwoord_op[(868.1, 7)]
    klok.ms += 200000
    begin = klok.ms
    t.zend(h("11af01f7"))
    tweede = lorawan.lees_uplink(radio.verzonden[1][0], NWK, APP)
    assert tweede["opties"] == h("060009") and tweede["payload"] == h("11af01f7") and tweede["mic_ok"]
    assert t.ontvangen is None
    # 3 bytes meer in de lucht: de wachttijd rekent met 4 + 3 bytes
    minstens, _ = limieten.min_interval_s(7, 7)
    assert t.wacht_nog_s() == pytest.approx(minstens - (klok.ms - begin - 60) / 1000, abs=0.1)
    assert limieten.min_interval_s(7, 7)[0] > limieten.min_interval_s(4, 7)[0]

    klok.ms += 200000
    t.zend(h("11af01f7"))
    assert lorawan.lees_uplink(radio.verzonden[2][0], NWK, APP)["opties"] == b""     # het antwoord gaat maar één keer mee


def test_downlink_in_venster_2(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(869.525, 9)] = netwerk_downlink(DEVADDR, NWK, 0, opties=b"\x06")
    t.zend(bytes(4))
    assert t.ontvangen["teller"] == 0 and len(radio.geluisterd) == 2


def test_opnieuw_afgespeelde_downlink_wordt_geweigerd(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(868.1, 7)] = netwerk_downlink(DEVADDR, NWK, 0, opties=b"\x06")
    t.zend(bytes(4))
    klok.ms += 200000
    t.zend(bytes(4))                                        # dezelfde downlink komt nog eens binnen
    assert t.ontvangen is None and t.teller_down == 0
    klok.ms += 200000
    t.zend(bytes(4))
    assert lorawan.lees_uplink(radio.verzonden[2][0], NWK, APP)["opties"] == b""     # geen tweede antwoord
    herstart = abp_toestel(bestand, radio)                  # ook na een herstart blijft de oude teller geweigerd
    assert herstart.teller_down == 0


def test_downlink_voor_een_ander_toestel_of_met_andere_sleutel(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(868.1, 7)] = netwerk_downlink(h("26000001"), NWK, 0, opties=b"\x06")
    radio.antwoord_op[(869.525, 9)] = netwerk_downlink(DEVADDR, APP, 0, opties=b"\x06")
    t.zend(bytes(4))
    assert t.ontvangen is None and t.teller_down == -1
    klok.ms += 200000
    t.zend(bytes(4))
    assert lorawan.lees_uplink(radio.verzonden[1][0], NWK, APP)["opties"] == b""


def test_andere_opdracht_wordt_getoond_maar_niet_beantwoord(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(868.1, 7)] = netwerk_downlink(DEVADDR, NWK, 0, opties=h("0351070001") + b"\x06")
    t.zend(bytes(4))
    assert t.ontvangen["vragen"] == ["opdracht 0x03 (niet ondersteund)", "status (beantwoord met de volgende uplink)"]
    del radio.antwoord_op[(868.1, 7)]
    klok.ms += 200000
    t.zend(bytes(4))
    assert lorawan.lees_uplink(radio.verzonden[1][0], NWK, APP)["opties"] == h("060009")
    assert t.sf == 7                                        # onze SF blijft wat in config.py staat


def test_bevestigde_downlink_krijgt_een_bevestiging(bestand, klok):
    radio = NepRadio()
    t = abp_toestel(bestand, radio)
    radio.antwoord_op[(868.1, 7)] = netwerk_downlink(DEVADDR, NWK, 0, bevestigd=True)
    t.zend(bytes(4))
    assert t.ontvangen["vragen"] == []
    del radio.antwoord_op[(868.1, 7)]
    klok.ms += 200000
    t.zend(bytes(4))
    klok.ms += 200000
    t.zend(bytes(4))
    assert [lorawan.lees_uplink(v[0], NWK, APP)["bevestiging"] for v in radio.verzonden] == [False, True, False]


def test_join_bepaalt_de_vensters_na_een_uplink(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = antwoord_voor(0, dlsettings=0x03, rxdelay=5)    # zoals The Things Network
    t = nieuw(bestand, radio)
    t.join(JOINEUI, DEVEUI, APPKEY)
    assert (t.rx_vertraging_s, t.rx1_offset, t.rx2_sf) == (5, 0, 9)
    del radio.antwoord_op[(868.1, 7)]
    klok.ms += 10000
    begin = klok.ms
    radio.geluisterd.clear()
    t.zend(bytes(4))
    marge = toestel_module.MARGE_MS
    assert radio.geluisterd == [(begin + 60 + 5000 - marge, 868.1, 7, True, False),
                                (begin + 60 + 6000 - marge, 869.525, 9, True, False)]
    herstart = nieuw(bestand)
    assert herstart.hervat_otaa(DEVEUI) is True
    assert (herstart.rx_vertraging_s, herstart.rx1_offset, herstart.rx2_sf, herstart.teller_down) == (5, 0, 9, -1)


def test_venster_1_volgt_de_offset_van_het_netwerk(bestand, klok):
    radio = NepRadio()
    radio.antwoord_op[(868.1, 7)] = antwoord_voor(0, dlsettings=0x23, rxdelay=1)    # offset 2: venster 1 twee SF's trager
    t = nieuw(bestand, radio)
    t.join(JOINEUI, DEVEUI, APPKEY)
    klok.ms += 10000
    radio.geluisterd.clear()
    t.zend(bytes(4))
    assert [(mhz, sf) for _, mhz, sf, _, _ in radio.geluisterd] == [(868.1, 9), (869.525, 9)]


def test_sessie_van_een_oudere_versie_meldt_opnieuw_aan(tmp_path):
    pad = tmp_path / "sessie.json"
    pad.write_text(json.dumps({"devnonce": 5, "wijze": "OTAA", "teller": 3, "devaddr": "260b2bc6",
                               "deveui": DEVEUI.hex(), "nwkskey": NWK.hex(), "appskey": APP.hex()}))
    t = Toestel(NepRadio(), sessiebestand=str(pad))
    assert t.hervat_otaa(DEVEUI) is False and not t.aangemeld
    assert t.devnonce == 5                                  # het join-nummer gaat wel gewoon verder
