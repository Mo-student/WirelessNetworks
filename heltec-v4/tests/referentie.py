"""Een tweede, onafhankelijke kant voor de tests: wat het netwerk doet bij een join.

De tests mogen niet alleen onze eigen code met zichzelf vergelijken. Dit bestand rekent daarom
met de bibliotheek 'cryptography' (eigen AES en eigen CMAC), niet met lorawan.py. Komen beide
op hetzelfde uit, dan kloppen de handtekening en de versleuteling.
"""
from cryptography.hazmat.primitives import cmac
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


def cmac_referentie(sleutel, data):
    stap = cmac.CMAC(algorithms.AES(sleutel))
    stap.update(data)
    return stap.finalize()


def aes_versleutel(sleutel, data):
    stap = Cipher(algorithms.AES(sleutel), modes.ECB()).encryptor()
    return stap.update(data) + stap.finalize()


def aes_ontcijfer(sleutel, data):
    stap = Cipher(algorithms.AES(sleutel), modes.ECB()).decryptor()
    return stap.update(data) + stap.finalize()


def netwerk_join_accept(appkey, joinnonce, netid, devaddr_msb, dlsettings=0x03, rxdelay=1, cflist=b""):
    """Maakt een join accept zoals een netwerkserver: handtekening erachter, dan 'ontcijferen' met AES."""
    inhoud = joinnonce + netid + bytes(reversed(devaddr_msb)) + bytes([dlsettings, rxdelay]) + cflist
    mic = cmac_referentie(appkey, b"\x20" + inhoud)[:4]
    return b"\x20" + aes_ontcijfer(appkey, inhoud + mic)


def netwerk_sessiesleutels(appkey, joinnonce, netid, devnonce):
    """De sessiesleutels zoals het netwerk ze afleidt. Geeft (nwkskey, appskey)."""
    basis = joinnonce + netid + devnonce.to_bytes(2, "little") + bytes(7)
    return aes_versleutel(appkey, b"\x01" + basis), aes_versleutel(appkey, b"\x02" + basis)


def netwerk_downlink(devaddr_msb, nwkskey, teller, opties=b"", poort=None, payload=b"", appskey=None,
                     bevestigd=False):
    """Maakt een downlink zoals een netwerkserver: kop, (versleutelde) payload en handtekening.

    Rekent met de bibliotheek 'cryptography', niet met lorawan.py. opties: MAC-commando's in de kop.
    poort 0 = de payload bevat MAC-commando's en wordt met de NwkSKey versleuteld; anders de AppSKey.
    """
    adres = bytes(reversed(devaddr_msb))
    teller4 = teller.to_bytes(4, "little")
    bericht = bytes([0xA0 if bevestigd else 0x60]) + adres + bytes([len(opties)]) + teller4[:2] + opties
    if poort is not None:
        sleutel = nwkskey if poort == 0 else appskey
        geheim = bytearray(payload)
        for i in range(0, len(payload), 16):
            blok = b"\x01\x00\x00\x00\x00\x01" + adres + teller4 + b"\x00" + bytes([i // 16 + 1])
            stroom = aes_versleutel(sleutel, blok)
            for j in range(min(16, len(payload) - i)):
                geheim[i + j] ^= stroom[j]
        bericht += bytes([poort]) + bytes(geheim)
    b0 = b"\x49\x00\x00\x00\x00\x01" + adres + teller4 + b"\x00" + bytes([len(bericht)])
    return bericht + cmac_referentie(nwkskey, b0 + bericht)[:4]
