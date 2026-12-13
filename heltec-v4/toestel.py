"""Toestel: ons LoRaWAN-eindtoestel. Aanmelden bij het netwerk en berichten zenden, binnen de limieten.

Wat:    de klasse Toestel onthoudt de sessie (adres, sleutels, tellers), meldt aan met OTAA of ABP,
        zendt uplinks, en luistert na elke uplink kort naar het netwerk.
Waarom: lorawan.py maakt alleen bytes en sx1262.py zendt alleen bytes. Iets moet de volgorde
        bewaken: eerst aanmelden, dan zenden; de teller ophogen en bewaren; op het juiste moment
        luisteren naar het antwoord; en weigeren wat niet mag (limieten.py).
Hoe:    main.py maakt één Toestel, roept abp() of hervat_otaa()/join() op, en daarna zend().

Klasse A (cursus: Module4_WAN, "LoRaWAN device classes"): het toestel praat eerst en luistert
daarna twee keer kort. Alleen in die twee vensters kan het netwerk iets terugsturen. Wij krijgen
zo de statusvraag van The Things Network binnen en beantwoorden ze met de volgende uplink. Zonder
antwoord blijft het netwerk die vraag na elk bericht herhalen, en dat botst met zijn eigen regel
van hoogstens 10 downlinks per dag (TTN Fair Use Policy).

De sessie staat in sessie.json op het bord, zodat het toestel na een herstart verder kan zonder
opnieuw aan te melden. Dat bestand bevat sleutels: het komt nooit op GitHub (.gitignore).
"""
import json
import os
import time

import limieten
import lorawan

# De drie kanalen die elke EU868-gateway beluistert (LoRaWAN Regional Parameters, EU863-870).
KANALEN_MHZ = (868.1, 868.3, 868.5)

# Na een join request luistert het toestel twee keer kort naar het antwoord (join accept):
# venster 1 na 5 s op het kanaal en de SF van het verzoek, venster 2 na 6 s op een vast kanaal.
# Bron: Regional Parameters, JOIN_ACCEPT_DELAY1 en JOIN_ACCEPT_DELAY2.
JOIN_VERTRAGING_1_MS = 5000
JOIN_VERTRAGING_2_MS = 6000
RX2_MHZ = 869.525
# Venster 2 van een join staat altijd op SF12: het toestel is nog niet aangemeld en kent alleen de
# standaardwaarde (Regional Parameters, EU863-870: RX2 = 869,525 MHz, DR0). Pas in het join accept
# zegt het netwerk welke SF daarna geldt voor venster 2 (bij The Things Network SF9).
JOIN_RX2_SF = 12
# Na een gewone uplink gelden dezelfde twee vensters, maar met de wachttijd en de SF die het
# netwerk bij de join meegaf (The Things Network: 5 s, en venster 2 op SF9). Zonder join (ABP)
# gelden de waarden hieronder, tenzij config.py iets anders zegt.
# Bron: Regional Parameters, RECEIVE_DELAY1 = 1 s; RX2 bij The Things Network = 869,525 MHz SF9.
RX_VERTRAGING_STANDAARD_S = 1
RX2_SF_TTN = 9
MARGE_MS = 150          # zoveel vroeger gaat de ontvanger aan, om kleine tijdsverschillen op te vangen
VENSTER_1_MS = JOIN_VERTRAGING_2_MS - JOIN_VERTRAGING_1_MS - 50     # 950 ms: venster 2 begint altijd 1 s na venster 1, bij een join en na een uplink
VENSTER_2_MS = 1500     # lang genoeg om op SF12 de kop van een antwoord te zien; daarna loopt lees() uit


class Toestel:
    """Eén LoRaWAN-toestel met zijn radio en zijn sessie."""

    def __init__(self, radio, sf=7, vast_kanaal=None, sessiebestand="sessie.json", luister=True):
        """radio: een SX1262. sf: spreading factor 7 tot 12. vast_kanaal: MHz, of None = afwisselen.
        luister: False slaat de twee ontvangstvensters na een uplink over (alleen zenden)."""
        limieten.controleer_bericht(0, sf)          # weigert een SF die niet bestaat
        self.radio, self.sf, self.vast_kanaal = radio, sf, vast_kanaal
        self.sessiebestand = sessiebestand
        self.luister = luister
        # Wanneer en hoe het netwerk antwoordt na een uplink: wachttijd tot venster 1 (s), hoeveel
        # stappen trager venster 1 is dan de uplink, en de SF van venster 2.
        self.rx_vertraging_s, self.rx1_offset, self.rx2_sf = RX_VERTRAGING_STANDAARD_S, 0, RX2_SF_TTN
        self.teller_down = -1                       # teller van de laatste downlink die we aanvaardden
        self.ontvangen = None                       # de downlink na de laatste zend(), of None
        self.snr = 0                                # hoe goed het laatste ontvangen bericht doorkwam (dB)
        self._opties = b""                          # antwoorden op MAC-commando's, voor de volgende uplink
        self._bevestig = False                      # True: de volgende uplink bevestigt een downlink
        self.wijze = None                           # "ABP" of "OTAA" zodra er een sessie is
        self.devaddr = self.nwkskey = self.appskey = None
        self.deveui = None                          # bij OTAA: van welk toestel de sessie is
        self.teller = 0                             # frame counter (FCnt) van de volgende uplink
        self.join_info = None                       # wat het netwerk meegaf bij de laatste join
        self._vrij_vanaf = None                     # tijdstip (ticks) vanaf wanneer weer gezonden mag worden
        try:
            with open(sessiebestand) as bestand:
                self._bewaard = json.load(bestand)
        except (OSError, ValueError):
            self._bewaard = {}
        # DevNonce: het nummer van het volgende join request. Het netwerk weigert een nummer dat het
        # al zag, dus het mag nooit terugkeren, ook niet na een herstart: daarom staat het in het
        # bestand en gaat het telkens 1 omhoog. Is er nog geen bestand, dan begint het op een
        # willekeurig getal (LoRaWAN 1.0.3, 6.2.4: "a random value"), zodat een gewist bord niet
        # opnieuw bij 0 begint.
        self.devnonce = self._bewaard.get("devnonce")
        if self.devnonce is None:
            self.devnonce = int.from_bytes(os.urandom(2), "little")

    # ---------- de sessie ----------
    @property
    def aangemeld(self):
        """True als het toestel een adres en sleutels heeft en dus mag zenden."""
        return self.wijze is not None

    def _bewaar(self):
        """Schrijft de sessie naar het bord. Gebeurt vóór elke zending, zodat een teller of een
        DevNonce nooit twee keer gebruikt wordt, ook niet als de stroom wegvalt tijdens het zenden."""
        staat = {"devnonce": self.devnonce}
        if self.aangemeld:
            staat.update({"wijze": self.wijze, "teller": self.teller, "devaddr": self.devaddr.hex(),
                          "teller_down": self.teller_down,
                          "rx": [self.rx_vertraging_s, self.rx1_offset, self.rx2_sf]})
        if self.wijze == "OTAA":
            staat.update({"deveui": self.deveui.hex(), "nwkskey": self.nwkskey.hex(),
                          "appskey": self.appskey.hex()})
        with open(self.sessiebestand, "w") as bestand:
            json.dump(staat, bestand)
        self._bewaard = staat

    def abp(self, devaddr, nwkskey, appskey, rx_vertraging_s=RX_VERTRAGING_STANDAARD_S, rx2_sf=RX2_SF_TTN):
        """ABP: adres en sessiesleutels staan vast (uit config.py). Alleen de tellers komen uit het bestand.

        rx_vertraging_s, rx2_sf: wanneer en hoe het netwerk antwoordt. Bij ABP is er geen join die
        dat meedeelt: ze moeten gelijk zijn aan wat bij het device in de console staat.
        """
        if len(devaddr) != 4 or len(nwkskey) != 16 or len(appskey) != 16:
            raise ValueError("DEVADDR is 4 bytes, NWKSKEY en APPSKEY zijn elk 16 bytes")
        self.wijze = "ABP"
        self.devaddr, self.nwkskey, self.appskey = bytes(devaddr), bytes(nwkskey), bytes(appskey)
        self.rx_vertraging_s, self.rx1_offset, self.rx2_sf = rx_vertraging_s, 0, rx2_sf
        zelfde = self._bewaard.get("wijze") == "ABP" and self._bewaard.get("devaddr") == self.devaddr.hex()
        self.teller = self._bewaard.get("teller", 0) if zelfde else 0
        self.teller_down = self._bewaard.get("teller_down", -1) if zelfde else -1

    def hervat_otaa(self, deveui):
        """OTAA: gebruikt de bewaarde sessie van een eerdere join, als die er is. Geeft True als dat lukte."""
        bewaard = self._bewaard
        if bewaard.get("wijze") != "OTAA" or bewaard.get("deveui") != bytes(deveui).hex():
            return False
        if "rx" not in bewaard:
            return False                            # bewaard door een oudere versie: opnieuw aanmelden
        self.wijze, self.deveui = "OTAA", bytes(deveui)
        self.devaddr = bytes.fromhex(bewaard["devaddr"])
        self.nwkskey = bytes.fromhex(bewaard["nwkskey"])
        self.appskey = bytes.fromhex(bewaard["appskey"])
        self.teller = bewaard.get("teller", 0)
        self.teller_down = bewaard.get("teller_down", -1)
        self.rx_vertraging_s, self.rx1_offset, self.rx2_sf = bewaard["rx"]
        return True

    # ---------- de limiet op hoe vaak ----------
    def wacht_nog_s(self):
        """Hoeveel seconden het toestel nog moet zwijgen voor het weer mag zenden (0 = het mag)."""
        if self._vrij_vanaf is None:
            return 0
        return max(0, time.ticks_diff(self._vrij_vanaf, time.ticks_ms())) / 1000

    def _controleer_wachttijd(self):
        rest = self.wacht_nog_s()
        if rest > 0:
            raise limieten.LimietFout("te vroeg: nog %.0f s wachten voor de volgende zending" % (rest + 0.5))

    def _zwijg(self, seconden):
        self._vrij_vanaf = time.ticks_add(time.ticks_ms(), int(seconden * 1000))

    def _kies_kanaal(self):
        """Een vast kanaal, of telkens een willekeurig van de drie: zo spreidt het verkeer zich."""
        if self.vast_kanaal:
            return self.vast_kanaal
        return KANALEN_MHZ[os.urandom(1)[0] % len(KANALEN_MHZ)]

    # ---------- OTAA: aanmelden ----------
    def join(self, joineui, deveui, appkey):
        """Stuurt een join request en wacht op het join accept. Geeft True als het toestel aangemeld is.

        joineui, deveui: 8 bytes; appkey: 16 bytes; zoals The Things Network ze toont (MSB).
        Na een mislukte poging moet het toestel zwijgen zoals de duty cycle vraagt; de oproeper
        probeert later opnieuw.
        """
        if len(joineui) != 8 or len(deveui) != 8 or len(appkey) != 16:
            raise ValueError("JOINEUI en DEVEUI zijn elk 8 bytes, APPKEY is 16 bytes")
        self._controleer_wachttijd()
        devnonce = self.devnonce
        self.devnonce = (devnonce + 1) & 0xFFFF
        self._bewaar()                              # eerst bewaren: dit nummer is nu verbruikt

        verzoek = lorawan.bouw_join_request(joineui, deveui, appkey, devnonce)
        mhz = self._kies_kanaal()
        self.radio.zend(verzoek, mhz, self.sf)
        einde = time.ticks_ms()
        # Een join request telt mee voor de duty cycle: 1 % zenden = 100 keer de zendtijd zwijgen.
        self._zwijg(limieten.zendtijd_ms(len(verzoek), self.sf) * (100 / limieten.DUTY_CYCLE_PROCENT) / 1000)

        antwoord = (self._venster(einde, JOIN_VERTRAGING_1_MS, mhz, self.sf, VENSTER_1_MS)
                    or self._venster(einde, JOIN_VERTRAGING_2_MS, RX2_MHZ, JOIN_RX2_SF, VENSTER_2_MS))
        sessie = lorawan.lees_join_accept(antwoord, appkey, devnonce) if antwoord else None
        if sessie is None:
            return False
        self.wijze, self.deveui = "OTAA", bytes(deveui)
        self.devaddr, self.nwkskey, self.appskey = sessie["devaddr"], sessie["nwkskey"], sessie["appskey"]
        self.teller = 0                             # een nieuwe sessie begint te tellen bij 0
        self.teller_down, self._opties, self._bevestig = -1, b"", False
        # Het netwerk zegt in het join accept wanneer en hoe het voortaan antwoordt. Datarate 0 is
        # SF12 en elke stap hoger is één SF lager: datarate 3 = SF9.
        self.rx_vertraging_s = sessie["rx_delay_s"]
        self.rx1_offset = sessie["rx1_dr_offset"]
        self.rx2_sf = limieten.SF_HOOGSTE - sessie["rx2_datarate"]
        self.join_info = sessie                     # om te tonen wat het netwerk meegaf
        self._bewaar()
        return True

    def _venster(self, einde, vertraging_ms, mhz, sf, duur_ms):
        """Eén ontvangstvenster: wachten tot het begint, luisteren, en de bytes teruggeven (of None).

        einde: het tijdstip (ticks) waarop ons eigen bericht klaar was; daar telt de vertraging vanaf.
        Het netwerk antwoordt met omgekeerde IQ en zonder CRC (zie sx1262.py).
        """
        wacht_ms = vertraging_ms - MARGE_MS - time.ticks_diff(time.ticks_ms(), einde)
        if wacht_ms > 0:
            time.sleep_ms(wacht_ms)
        self.radio.luister(mhz, sf, iq_omgekeerd=True, crc=False)
        resultaat = self.radio.lees(duur_ms)
        self.radio.stop()
        if resultaat and resultaat[3] and resultaat[0]:
            self.snr = resultaat[2]
            return resultaat[0]
        return None

    # ---------- na een uplink: luisteren naar het netwerk ----------
    def _luister_na_uplink(self, einde, mhz):
        """De twee ontvangstvensters van klasse A. Geeft de downlink (dict) terug, of None.

        Venster 1: op het kanaal van de uplink. Venster 2: één seconde later op 869,525 MHz.
        Wat binnenkomt, wordt alleen aanvaard als lorawan.lees_downlink() het goedkeurt: juist
        adres, juiste handtekening en een teller die hoger is dan de vorige.
        """
        eerste_ms = self.rx_vertraging_s * 1000
        sf_1 = min(limieten.SF_HOOGSTE, self.sf + self.rx1_offset)
        for vertraging_ms, kanaal, sf, duur_ms in ((eerste_ms, mhz, sf_1, VENSTER_1_MS),
                                                   (eerste_ms + 1000, RX2_MHZ, self.rx2_sf, VENSTER_2_MS)):
            ruw = self._venster(einde, vertraging_ms, kanaal, sf, duur_ms)
            down = ruw and lorawan.lees_downlink(ruw, self.devaddr, self.nwkskey, self.appskey, self.teller_down)
            if down:
                self.teller_down = down["teller"]
                self._verwerk(down)
                self._bewaar()                      # de teller van het netwerk onthouden, ook na een herstart
                return down
        return None

    def _verwerk(self, down):
        """Zet klaar wat de volgende uplink moet meenemen als antwoord op deze downlink.

        We beantwoorden één opdracht: de statusvraag (DevStatusReq). Andere opdrachten (bv. een
        andere SF of extra kanalen) voeren we niet uit; ze komen in down["vragen"] zodat main.py
        ze kan tonen. Onze SF en ons kanaal blijven wat in config.py staat.
        """
        self._bevestig = down["wil_bevestiging"]
        down["vragen"] = []
        for nummer, _gegevens in lorawan.lees_mac(down["mac"]):
            if nummer == lorawan.MAC_STATUS:
                self._opties = lorawan.bouw_status_antwoord(self.snr)
                down["vragen"].append("status (beantwoord met de volgende uplink)")
            else:
                down["vragen"].append("opdracht 0x%02x (niet ondersteund)" % nummer)

    # ---------- een bericht zenden ----------
    def zend(self, payload, poort=1):
        """Zendt de payload als uplink en luistert daarna naar het netwerk (zie self.ontvangen).

        Geeft (teller, kanaal in MHz, gemeten duur in ms) terug.

        Weigert (LimietFout) als de payload te groot is voor de spreading factor of als het te
        vroeg is na de vorige zending.
        """
        if not self.aangemeld:
            raise OSError("niet aangemeld: eerst abp() of join()")
        opties = self._opties                       # antwoord op een opdracht van het netwerk, of leeg
        grootte = len(payload) + len(opties)        # de opties tellen mee voor elke limiet
        limieten.controleer_bericht(grootte, self.sf)
        self._controleer_wachttijd()
        gebruikt = self.teller
        bericht = lorawan.bouw_uplink(self.devaddr, self.nwkskey, self.appskey, gebruikt, payload, poort,
                                      opties, self._bevestig)
        self.teller = gebruikt + 1
        self._opties, self._bevestig, self.ontvangen = b"", False, None
        self._bewaar()                              # eerst bewaren: deze teller is nu verbruikt
        mhz = self._kies_kanaal()
        duur = self.radio.zend(bericht, mhz, self.sf)
        einde = time.ticks_ms()
        interval_s, _ = limieten.min_interval_s(grootte, self.sf)
        self._zwijg(interval_s)
        if self.luister:
            self.ontvangen = self._luister_na_uplink(einde, mhz)
        return gebruikt, mhz, duur
