"""Tests van payload.py en van het stukje van ble_gatt.py dat zonder bord kan."""
from ble_gatt import KENMERKEN, naam_uit_advertentie
from payload import PAYLOAD_BYTES, ontleed, verpak


def test_payload_is_vier_bytes_big_endian():
    data = verpak(vocht=45.27, lux=503)
    assert len(data) == PAYLOAD_BYTES == 4
    assert data.hex() == "11af01f7"             # 4527 = 0x11AF, 503 = 0x01F7
    assert ontleed(data) == {"field1": 45.27, "field2": 503}


def test_ontbrekende_waarde_wordt_overgeslagen():
    assert verpak(vocht=None, lux=12).hex() == "ffff000c"
    assert ontleed(verpak(vocht=None, lux=12)) == {"field2": 12}
    assert ontleed(verpak()) == {}


def test_waarden_blijven_binnen_twee_bytes():
    assert ontleed(verpak(vocht=250, lux=999999)) == {"field1": 100.0, "field2": 65534}
    assert ontleed(verpak(vocht=-3, lux=-1)) == {"field1": 0.0, "field2": 0}


def test_alleen_lux_en_vocht_worden_gelezen():
    assert sorted(KENMERKEN) == ["lux", "vocht"]


def test_naam_uit_een_advertentie():
    # vlaggen (type 0x01), dan de volledige naam (type 0x09)
    advertentie = bytes([2, 0x01, 0x06, 8, 0x09]) + b"PicoLux"
    assert naam_uit_advertentie(advertentie) == "PicoLux"
    assert naam_uit_advertentie(bytes([2, 0x01, 0x06])) is None
