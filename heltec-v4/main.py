"""BLE-naar-LoRa-brug op de Heltec WiFi LoRa 32 V4 (vervangt hier de Raspberry Pi uit het verslag).

  Pico + sensoren --BLE (GATT)--> Heltec V4 --LoRaWAN--> gateway --> TTN --> ThingSpeak

De V4 verbindt met de Pico, leest om de INTERVAL_S seconden de kenmerken en stuurt de waarden
in één LoRa-bericht van 8 bytes door (opbouw: payload.py). Zelfde werk als ../esp32-cam/main.py,
maar met de radio die op het bord zelf zit.
"""
import time
import config
from ble_gatt import PicoLezer
from lorawan import LoRaWAN
from payload import verpak
from sx1262 import heltec_v4

lora = LoRaWAN(heltec_v4(), config.DEVADDR, config.NWKSKEY, config.APPSKEY)
pico = PicoLezer(config.PICO_NAAM)
print("Brug gestart: zoekt", config.PICO_NAAM, "en zendt om de", config.INTERVAL_S, "s")

while True:
    if not pico.verbonden:
        if pico.verbind():
            print("Verbonden met", config.PICO_NAAM, "(signaal", pico.rssi, "dBm), kenmerken:",
                  ", ".join(pico.handles))
        else:
            print("Pico niet gevonden, ik probeer opnieuw")
            time.sleep(5)
            continue
    waarden = pico.lees()
    if not waarden:
        print("Geen waarden gelezen: niets verzonden")
    else:
        try:
            bericht = verpak(waarden.get("vocht"), waarden.get("lux"), waarden.get("temp"), waarden.get("druk"))
            teller, mhz, duur = lora.zend(bericht, mhz=getattr(config, "VAST_KANAAL", None))
            print("LoRa %d op %.1f MHz (%d ms): %s -> %s" % (teller, mhz, duur, waarden, bericht.hex()))
        except OSError as fout:
            print("Zenden mislukt:", fout)
    time.sleep(config.INTERVAL_S)
