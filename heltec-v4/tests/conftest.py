"""Hulp voor de tests op de laptop: bootst na wat alleen op het bord bestaat.

Op het bord draait MicroPython, met modules die gewone Python niet heeft (cryptolib, bluetooth)
en met een eigen klok (time.ticks_ms). Dit bestand maakt daar eenvoudige vervangers van, zodat
dezelfde code zonder bord getest kan worden. pytest laadt het vanzelf vóór de tests.
"""
import os
import sys
import time
import types

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class _Aes:
    """Vervanger van cryptolib.aes: AES-128 in ECB, alleen versleutelen."""

    def __init__(self, sleutel, modus):
        assert modus == 1
        self._cipher = Cipher(algorithms.AES(bytes(sleutel)), modes.ECB())

    def encrypt(self, blok):
        stap = self._cipher.encryptor()
        return stap.update(bytes(blok)) + stap.finalize()


class Klok:
    """Een klok die de test zelf vooruit zet: wachten kost dan geen echte tijd."""
    ms = 0


def _slaap_ms(ms):
    Klok.ms += ms


sys.modules["cryptolib"] = types.SimpleNamespace(aes=_Aes)
sys.modules["bluetooth"] = types.SimpleNamespace(BLE=None, UUID=str)
time.sleep_ms = _slaap_ms
time.ticks_ms = lambda: Klok.ms
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b

# De code staat één map hoger dan de tests.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def klok():
    """Elke test begint met de klok op 0."""
    Klok.ms = 0
    return Klok
