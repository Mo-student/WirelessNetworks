"""Tests van lorawan.py: handtekening, uplink en de join (OTAA), tegen bekende of onafhankelijke waarden."""
import lorawan
from referentie import cmac_referentie, netwerk_downlink, netwerk_join_accept, netwerk_sessiesleutels

h = bytes.fromhex
APPKEY = h("000102030405060708090a0b0c0d0e0f")
JOINEUI = h("70b3d57ed0000001")
DEVEUI = h("0011223344556677")


def test_cmac_tegen_rfc_4493():
    sleutel = h("2b7e151628aed2a6abf7158809cf4f3c")
    assert lorawan.cmac(sleutel, b"").hex() == "bb1d6929e95937287fa37d129b756746"
    assert lorawan.cmac(sleutel, h("6bc1bee22e409f96e93d7e117393172a")).hex() == "070a16b46b4d4144f79bdd9dd04a287c"
    assert lorawan.cmac(sleutel, h("6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e5130c81c46a35ce411")
                        ).hex() == "dfa66747de9ae63030ca32611497c827"


def test_cmac_tegen_de_bibliotheek():
    for lengte in (0, 1, 15, 16, 17, 23, 32, 40):
        data = bytes(range(lengte))
        assert lorawan.cmac(APPKEY, data) == cmac_referentie(APPKEY, data)


def test_uplink_tegen_een_gepubliceerd_voorbeeld():
    # Voorbeeld uit de documentatie van de bibliotheek lora-packet (github.com/anthonykirby/lora-packet).
    nwkskey = h("44024241ed4ce9a68c6a8bc055233fd3")
    appskey = h("ec925802ae430ca77fd3dd73cb2cc588")
    bericht = h("40F17DBE4900020001954378762B11FF0D")
    gelezen = lorawan.lees_uplink(bericht, nwkskey, appskey)
    assert gelezen == {"devaddr": h("49BE7DF1"), "teller": 2, "opties": b"", "bevestiging": False,
                       "poort": 1, "payload": b"test", "mic_ok": True}
    assert lorawan.bouw_uplink(h("49BE7DF1"), nwkskey, appskey, 2, b"test", poort=1) == bericht


def test_uplink_met_verkeerde_sleutel_heeft_een_foute_handtekening():
    bericht = lorawan.bouw_uplink(h("260B1234"), bytes(16), bytes(16), 7, b"\x11\xaf\x01\xf7")
    assert len(bericht) == 13 + 4
    assert lorawan.lees_uplink(bericht, bytes(16), bytes(16))["mic_ok"] is True
    assert lorawan.lees_uplink(bericht, b"\x01" * 16, bytes(16))["mic_ok"] is False


def test_join_request_opbouw_en_handtekening():
    verzoek = lorawan.bouw_join_request(JOINEUI, DEVEUI, APPKEY, devnonce=0x0102)
    assert len(verzoek) == lorawan.JOIN_REQUEST_BYTES == 23
    assert verzoek[0] == 0x00
    assert verzoek[1:9] == bytes(reversed(JOINEUI))         # laagste byte eerst
    assert verzoek[9:17] == bytes(reversed(DEVEUI))
    assert verzoek[17:19] == b"\x02\x01"                    # DevNonce 0x0102, laagste byte eerst
    assert verzoek[19:] == cmac_referentie(APPKEY, verzoek[:19])[:4]


def test_join_accept_zonder_extra_kanalen():
    joinnonce, netid, devaddr, devnonce = h("a1b2c3"), h("130000"), h("260B5E6F"), 41
    antwoord = netwerk_join_accept(APPKEY, joinnonce, netid, devaddr, dlsettings=0x03, rxdelay=5)
    assert len(antwoord) == 17
    sessie = lorawan.lees_join_accept(antwoord, APPKEY, devnonce)
    nwkskey, appskey = netwerk_sessiesleutels(APPKEY, joinnonce, netid, devnonce)
    assert sessie["devaddr"] == devaddr
    assert sessie["nwkskey"] == nwkskey and sessie["appskey"] == appskey
    assert sessie["rx1_dr_offset"] == 0 and sessie["rx2_datarate"] == 3 and sessie["rx_delay_s"] == 5
    assert sessie["kanalen_mhz"] == []


def test_join_accept_met_extra_kanalen():
    # De vijf extra kanalen van The Things Network in EU868, elk 3 bytes in stappen van 100 Hz.
    kanalen = (867.1, 867.3, 867.5, 867.7, 867.9)
    cflist = b"".join(round(mhz * 10000).to_bytes(3, "little") for mhz in kanalen) + b"\x00"
    antwoord = netwerk_join_accept(APPKEY, h("000001"), h("130000"), h("260B0001"), cflist=cflist)
    assert len(antwoord) == 33
    sessie = lorawan.lees_join_accept(antwoord, APPKEY, 0)
    assert sessie["kanalen_mhz"] == list(kanalen)


def test_join_accept_met_andere_sleutel_of_beschadigd_wordt_geweigerd():
    antwoord = netwerk_join_accept(APPKEY, h("000001"), h("130000"), h("260B0001"))
    assert lorawan.lees_join_accept(antwoord, b"\x99" * 16, 0) is None
    beschadigd = antwoord[:5] + bytes([antwoord[5] ^ 0x01]) + antwoord[6:]
    assert lorawan.lees_join_accept(beschadigd, APPKEY, 0) is None
    assert lorawan.lees_join_accept(antwoord[:-1], APPKEY, 0) is None       # verkeerde lengte
    assert lorawan.lees_join_accept(b"\x40" + antwoord[1:], APPKEY, 0) is None  # geen join accept


def test_ander_devnonce_geeft_andere_sleutels():
    antwoord = netwerk_join_accept(APPKEY, h("000001"), h("130000"), h("260B0001"))
    assert lorawan.lees_join_accept(antwoord, APPKEY, 1)["nwkskey"] != lorawan.lees_join_accept(antwoord, APPKEY, 2)["nwkskey"]


# ---------- opties in een uplink, downlinks en MAC-commando's ----------
NWKSKEY = h("44024241ed4ce9a68c6a8bc055233fd3")
APPSKEY = h("ec925802ae430ca77fd3dd73cb2cc588")
ADRES = h("260B2BC6")


def test_uplink_met_opties_en_bevestiging():
    gewoon = lorawan.bouw_uplink(ADRES, NWKSKEY, APPSKEY, 7, h("11af01f7"))
    met = lorawan.bouw_uplink(ADRES, NWKSKEY, APPSKEY, 7, h("11af01f7"), 1, h("06000a"), True)
    assert len(gewoon) == 17 and len(met) == 20             # de drie optiebytes maken het bericht langer
    assert met[5] == 0x23                                   # FCtrl: bevestiging (0x20) + 3 optiebytes
    gelezen = lorawan.lees_uplink(met, NWKSKEY, APPSKEY)
    assert gelezen == {"devaddr": ADRES, "teller": 7, "opties": h("06000a"), "bevestiging": True,
                       "poort": 1, "payload": h("11af01f7"), "mic_ok": True}
    # de handtekening, nagerekend met de bibliotheek in plaats van met onze eigen CMAC
    b0 = b"\x49\x00\x00\x00\x00\x00" + bytes(reversed(ADRES)) + (7).to_bytes(4, "little") + b"\x00" + bytes([16])
    assert met[-4:] == cmac_referentie(NWKSKEY, b0 + met[:-4])[:4]
    assert lorawan.lees_uplink(gewoon, NWKSKEY, APPSKEY)["opties"] == b""


def test_meer_dan_15_optiebytes_wordt_geweigerd():
    try:
        lorawan.bouw_uplink(ADRES, NWKSKEY, APPSKEY, 0, b"", 1, bytes(16))
    except ValueError:
        return
    raise AssertionError("16 optiebytes hadden geweigerd moeten worden")


def test_downlink_met_statusvraag_in_de_kop():
    bericht = netwerk_downlink(ADRES, NWKSKEY, 0, opties=b"\x06")
    assert len(bericht) == 13                               # zo lang was wat The Things Network ons stuurde
    gelezen = lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY)
    assert gelezen == {"teller": 0, "mac": b"\x06", "poort": None, "payload": b"", "wil_bevestiging": False}
    assert lorawan.lees_mac(gelezen["mac"]) == [(lorawan.MAC_STATUS, b"")]


def test_downlink_met_mac_in_de_payload_en_met_gewone_data():
    mac = netwerk_downlink(ADRES, NWKSKEY, 3, poort=0, payload=b"\x06", bevestigd=True)
    gelezen = lorawan.lees_downlink(mac, ADRES, NWKSKEY, APPSKEY, vorige_teller=2)
    assert (gelezen["mac"], gelezen["poort"], gelezen["wil_bevestiging"]) == (b"\x06", 0, True)
    data = netwerk_downlink(ADRES, NWKSKEY, 4, poort=5, payload=b"hallo", appskey=APPSKEY)
    gelezen = lorawan.lees_downlink(data, ADRES, NWKSKEY, APPSKEY, vorige_teller=3)
    assert (gelezen["mac"], gelezen["poort"], gelezen["payload"]) == (b"", 5, b"hallo")


def test_downlink_die_niet_voor_ons_is_of_niet_klopt_wordt_geweigerd():
    bericht = netwerk_downlink(ADRES, NWKSKEY, 5, opties=b"\x06")
    assert lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY, vorige_teller=4)
    assert lorawan.lees_downlink(bericht, h("260B2BC7"), NWKSKEY, APPSKEY) is None      # ander adres
    assert lorawan.lees_downlink(bericht, ADRES, APPSKEY, APPSKEY) is None              # andere sleutel
    beschadigd = bericht[:8] + b"\x07" + bericht[9:]
    assert lorawan.lees_downlink(beschadigd, ADRES, NWKSKEY, APPSKEY) is None
    assert lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY, vorige_teller=5) is None     # opnieuw afgespeeld
    assert lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY, vorige_teller=9) is None     # ouder dan de vorige
    uplink = lorawan.bouw_uplink(ADRES, NWKSKEY, APPSKEY, 0, b"")
    assert lorawan.lees_downlink(uplink, ADRES, NWKSKEY, APPSKEY) is None               # geen downlink
    assert lorawan.lees_downlink(b"\x60\x01\x02", ADRES, NWKSKEY, APPSKEY) is None      # te kort


def test_downlinkteller_gaat_over_65535():
    bericht = netwerk_downlink(ADRES, NWKSKEY, 0x10002, opties=b"\x06")
    assert lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY, vorige_teller=0xFFFE)["teller"] == 0x10002
    assert lorawan.lees_downlink(bericht, ADRES, NWKSKEY, APPSKEY, vorige_teller=0x10000)["teller"] == 0x10002


def test_mac_commandos_splitsen():
    # LinkADRReq (0x03, 4 bytes) gevolgd door de statusvraag (0x06, 0 bytes)
    assert lorawan.lees_mac(h("0351070001") + b"\x06") == [(0x03, h("51070001")), (0x06, b"")]
    assert lorawan.lees_mac(b"") == []
    assert lorawan.lees_mac(b"\x06\x7f\x06") == [(0x06, b"")]       # onbekend nummer: de rest is niet te lezen
    assert lorawan.lees_mac(b"\x03\x51") == []                      # afgebroken commando


def test_statusantwoord():
    assert lorawan.bouw_status_antwoord(9.0) == h("060009")         # vaste voeding, marge 9 dB
    assert lorawan.bouw_status_antwoord(-5.2) == h("06003b")        # -5 in 6 bits
    assert lorawan.bouw_status_antwoord(60) == h("06001f")          # hoogstens 31
    assert lorawan.bouw_status_antwoord(-60) == h("060020")         # minstens -32
    assert lorawan.bouw_status_antwoord(3.0, batterij=255) == h("06ff03")
