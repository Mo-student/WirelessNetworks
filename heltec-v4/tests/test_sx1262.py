"""Tests van sx1262.py met een nagemaakte chip: kloppen de commando's die naar de radio gaan?"""
import pytest

import sx1262


class NepPin:
    OUT, IN = 1, 0

    def __init__(self, waarde=0):
        self.waarde = waarde

    def init(self, modus, value=None):
        if value is not None:
            self.waarde = value

    def value(self, nieuw=None):
        if nieuw is None:
            return self.waarde
        self.waarde = nieuw


class NepSPI:
    """Onthoudt elk commando en antwoordt zoals de chip: naam, registers en 'klaar met zenden'."""

    def __init__(self):
        self.log = []
        self.registers = {}

    def write(self, data):
        data = bytes(data)
        self.log.append(data)
        if data[0] == 0x0D:                                 # register schrijven
            adres = data[1] << 8 | data[2]
            for i, waarde in enumerate(data[3:]):
                self.registers[adres + i] = waarde

    def read(self, aantal):
        laatste = self.log[-1]
        inhoud = bytes(aantal - 1)
        if laatste[0] == 0x1D:                              # register lezen
            adres = laatste[1] << 8 | laatste[2]
            inhoud = b"SX1261" if adres == 0x0320 else bytes(self.registers.get(adres + i, 0) for i in range(aantal - 1))
        elif laatste[0] == 0x12:                            # IRQ-status: het zenden is klaar
            inhoud = bytes([0x00, sx1262.TX_KLAAR])
        return b"\x00" + inhoud

    def laatste(self, commando):
        return [c for c in self.log if c[0] == commando][-1]


@pytest.fixture
def radio():
    r = sx1262.SX1262(NepSPI(), NepPin(1), NepPin(), NepPin(0))
    r.versterking = 13
    r.zendpin = NepPin(0)
    return r


def test_de_chip_wordt_herkend(radio):
    assert radio.naam == "SX1261"


def test_zenden_stelt_frequentie_vermogen_en_vorm_in(radio):
    bericht = bytes(17)
    radio.zend(bericht, 868.1, sf=7)
    spi = radio.spi
    frf = round(868.1e6 * 2 ** 25 / 32e6)                   # frequentie in stappen van 32 MHz / 2^25
    assert spi.laatste(0x86) == bytes([0x86]) + frf.to_bytes(4, "big")
    assert spi.laatste(0x8B) == bytes([0x8B, 7, 0x04, 0x01, 0])
    assert spi.laatste(0x8C) == bytes([0x8C, 0x00, 0x08, 0x00, 17, 0x01, 0x00])   # CRC aan, gewone IQ
    assert spi.registers[0x0736] & 0x04
    assert spi.laatste(0x8E) == bytes([0x8E, 1, 0x04])      # 14 dBm aan de antenne = 1 dBm uit de SX1262 + 13 dB
    assert spi.laatste(0x0E) == bytes([0x0E, 0x00]) + bericht
    assert radio.zendpin.value() == 0                       # de versterker staat weer in de ontvangststand


def test_trage_stand_bij_sf12(radio):
    radio.zend(bytes(17), 868.1, sf=12)
    assert radio.spi.laatste(0x8B) == bytes([0x8B, 12, 0x04, 0x01, 1])


def test_meer_dan_14_dbm_wordt_geweigerd(radio):
    with pytest.raises(ValueError):
        radio.zend(bytes(17), 868.1, vermogen_dbm=15)


def test_luisteren_naar_een_gateway_omgekeerde_iq_zonder_crc(radio):
    radio.luister(869.525, sf=9, iq_omgekeerd=True, crc=False)
    spi = radio.spi
    assert spi.laatste(0x8C) == bytes([0x8C, 0x00, 0x08, 0x00, 0xFF, 0x00, 0x01])
    assert not spi.registers[0x0736] & 0x04
    assert spi.laatste(0x82) == bytes([0x82, 0xFF, 0xFF, 0xFF])
    radio.luister(868.1, sf=7)                              # terug naar gewoon: het bit moet weer aan
    assert spi.registers[0x0736] & 0x04
