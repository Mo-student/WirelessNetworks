"""Instellingen van de brug. Kopieer dit bestand naar config.py en vul de sleutels in.

config.py bevat geheime sleutels: zet het NIET op GitHub (het staat in .gitignore).
De drie waarden staan in de TTN-console bij het end device esp32-abp in wn-lora (Lab_Lora, dia 21).
Klik op <> om ze als "msb" te tonen en neem ze in die volgorde over.
"""

# Device address (4 bytes), NwkSKey en AppSKey (elk 16 bytes), als hex zoals TTN ze toont
DEVADDR = bytes.fromhex("00000000")
NWKSKEY = bytes.fromhex("00000000000000000000000000000000")
APPSKEY = bytes.fromhex("00000000000000000000000000000000")

# De naam waarmee de Pico adverteert (name= in ../code.py).
PICO_NAAM = "PicoLux"

# Om de hoeveel seconden een LoRa-bericht. TTN vraagt hoogstens 30 s zendtijd per dag per toestel:
# met deze berichten is dat ongeveer 1 bericht per 3 minuten. Voor een korte demo mag het sneller (bv. 20).
INTERVAL_S = 180

# 868.1 = altijd op dat kanaal zenden. Nodig voor een testgateway met één kanaal; een gewone gateway
# hoort het ook. None = afwisselen tussen 868.1, 868.3 en 868.5 MHz, zoals LoRaWAN het bedoelt.
VAST_KANAAL = 868.1
