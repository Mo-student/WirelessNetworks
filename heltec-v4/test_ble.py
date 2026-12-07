"""Test 3: vindt de ESP32 de Pico, en welke waarden leest hij? Zendt niets uit over LoRa.

Gebruik: zet PICO_NAAM hieronder op de naam van je Pico (of laat config.py dat doen).
"""
from ble_gatt import PicoLezer

try:
    import config
    NAAM = config.PICO_NAAM
except ImportError:
    NAAM = "PicoLux"

pico = PicoLezer(NAAM)
print("Zoeken naar", NAAM, "...")
if not pico.verbind():
    print("Niet gevonden of geen kenmerken. Staat de Pico aan, klopt de naam, en is er geen gsm mee verbonden?")
else:
    print("Verbonden, signaal", pico.rssi, "dBm, kenmerken:", ", ".join(pico.handles))
    print("Gelezen:", pico.lees())
    pico.ble.gap_disconnect(pico.verbinding)
