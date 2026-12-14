"""Instellingen. Kopieer dit bestand naar config.py en vul je eigen waarden in.

config.py bevat geheime sleutels: zet het NIET op GitHub (het staat in .gitignore).
De waarden staan in de console van The Things Network bij je end device. Klik op <> om ze als
"msb" te tonen en neem ze in die volgorde over.
"""

# Hoe het toestel zich aanmeldt: "OTAA" (aanbevolen) of "ABP".
ACTIVATIE = "OTAA"

# --- OTAA: het toestel kent één geheime sleutel en vraagt zelf toegang (join) ---
JOINEUI = bytes.fromhex("0000000000000000")                     # 8 bytes; in TTN ook "AppEUI"
DEVEUI = bytes.fromhex("0000000000000000")                      # 8 bytes: het unieke nummer van het toestel
APPKEY = bytes.fromhex("00000000000000000000000000000000")      # 16 bytes: geheim

# --- ABP: adres en sessiesleutels staan vast (alleen nodig met ACTIVATIE = "ABP") ---
DEVADDR = bytes.fromhex("00000000")                             # 4 bytes
NWKSKEY = bytes.fromhex("00000000000000000000000000000000")     # 16 bytes: geheim
APPSKEY = bytes.fromhex("00000000000000000000000000000000")     # 16 bytes: geheim
RX1_VERTRAGING_S = 1    # seconden tot het netwerk antwoordt: gelijk aan "RX1 delay" bij het device in de console
RX2_SF = 9              # spreading factor van het tweede ontvangstvenster (The Things Network: SF9)

# De naam waarmee de Pico adverteert (in de code van de Pico: "PicoLux").
PICO_NAAM = "PicoLux"

# Spreading factor: 7 (snel, kort bereik) tot 12 (traag, ver). Hoe hoger, hoe langer een bericht
# in de lucht is en hoe minder vaak je mag zenden. De tabel: python3 limieten.py
SF = 7

# Om de hoeveel seconden een bericht. Is dit korter dan wat de wet (ETSI) of het netwerk (TTN,
# 30 s zendtijd per dag) toelaat, dan gebruikt de brug het kortste interval dat wel mag.
INTERVAL_S = 180

# None = afwisselen tussen de drie EU868-kanalen, zoals het hoort. Een getal (bv. 868.1) zendt
# altijd op dat ene kanaal: alleen nodig bij een gateway die maar één kanaal hoort.
VAST_KANAAL = None

# Na elk bericht luistert het toestel twee keer kort naar het netwerk (klasse A) en beantwoordt het
# de statusvraag van The Things Network. False = alleen zenden; het netwerk blijft dan na elk
# bericht dezelfde vraag terugsturen.
LUISTER_NA_UPLINK = True
