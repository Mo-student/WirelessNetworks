"""Payload: de meetwaarden omzetten naar de bytes van het LoRa-bericht, en terug.

Wat:    verpak() maakt van bodemvocht en lux een payload van 4 bytes; ontleed() doet het omgekeerde.
Waarom: elke byte kost zendtijd, en zendtijd is beperkt (zie limieten.py). Tekst zoals "45.2;503"
        zou 8 bytes kosten; als getallen zijn het er 4.
Hoe:    main.py roept verpak() op net voor het zenden. De decoder in The Things Network
        (ttn_decoder.js) doet hetzelfde als ontleed() en geeft field1 en field2 aan het dashboard.

Opbouw, afgesproken met het team (2 x 2 bytes, hoogste byte eerst = big-endian):
    bytes 0-1   bodemvocht in %, maal 100     0 tot 10000     -> field1
    bytes 2-3   licht in lux                  0 tot 65534     -> field2
Maal 100 omdat een byte geen komma kent: 45,27 % wordt het gehele getal 4527.
"""
import struct

PAYLOAD_BYTES = 4       # vaste lengte van onze payload
GEEN_WAARDE = 0xFFFF    # afgesproken code voor "deze sensor gaf niets": de decoder slaat het veld over


def _begrens(waarde, laag, hoog):
    """Rondt af en houdt het getal binnen wat in 2 bytes past."""
    return max(laag, min(hoog, int(round(waarde))))


def verpak(vocht=None, lux=None):
    """Bodemvocht (in %) en licht (in lux), of None als de waarde ontbreekt -> 4 bytes."""
    return struct.pack(
        ">HH",                                                      # > = big-endian, H = 2 bytes zonder teken
        GEEN_WAARDE if vocht is None else _begrens(vocht * 100, 0, 10000),
        GEEN_WAARDE if lux is None else _begrens(lux, 0, 65534),
    )


def ontleed(data):
    """4 bytes -> dict met alleen de velden die een waarde hebben, zoals de decoder in TTN."""
    vocht, lux = struct.unpack(">HH", data[:PAYLOAD_BYTES])
    uit = {}
    if vocht != GEEN_WAARDE:
        uit["field1"] = vocht / 100
    if lux != GEEN_WAARDE:
        uit["field2"] = lux
    return uit
