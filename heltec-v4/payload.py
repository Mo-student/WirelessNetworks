"""Het LoRa-bericht van het team, met twee extra velden.

  bytes 0-1  bodemvocht in %, x100      (uint16)  field1   afspraak van het team
  bytes 2-3  licht in lux               (uint16)  field2   afspraak van het team
  bytes 4-5  temperatuur in graden, x100 (int16)  field3   nieuw
  bytes 6-7  luchtdruk in hPa, x10      (uint16)  field4   nieuw
Alles big-endian (hoogste byte eerst), zoals in de code van de Pi. Een sensor die er niet is,
krijgt een afgesproken "geen waarde": 0xFFFF, of 0x7FFF bij de temperatuur. De decoder in TTN
slaat dat veld dan over. Een bericht van 4 bytes (de Pi) blijft gewoon werken.
"""
import struct

GEEN = 0xFFFF
GEEN_TEMP = 0x7FFF


def _begrens(waarde, laag, hoog):
    return max(laag, min(hoog, int(round(waarde))))


def verpak(vocht=None, lux=None, temp=None, druk=None):
    """Waarden (of None) -> 8 bytes."""
    return struct.pack(
        ">HHhH",
        GEEN if vocht is None else _begrens(vocht * 100, 0, 10000),
        GEEN if lux is None else _begrens(lux, 0, 65534),
        GEEN_TEMP if temp is None else _begrens(temp * 100, -32768, 32766),
        GEEN if druk is None else _begrens(druk * 10, 0, 65534),
    )


def ontleed(data):
    """Het omgekeerde, zoals de decoder in TTN: bytes -> dict met alleen de velden die er zijn."""
    uit = {}
    vocht, lux = struct.unpack(">HH", data[:4])
    if vocht != GEEN:
        uit["field1"] = vocht / 100
    if lux != GEEN:
        uit["field2"] = lux
    if len(data) >= 8:
        temp, druk = struct.unpack(">hH", data[4:8])
        if temp != GEEN_TEMP:
            uit["field3"] = temp / 100
        if druk != GEEN:
            uit["field4"] = druk / 10
    return uit
