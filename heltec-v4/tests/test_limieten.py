"""Tests van limieten.py: zendtijd, bytes per spreading factor en het kortste interval."""
import pytest

import limieten


def test_zendtijd_tegen_bekende_waarden():
    # Waarden die ook de rekenhulp van The Things Network geeft (125 kHz, coding rate 4/5).
    assert limieten.zendtijd_ms(21, 7) == pytest.approx(56.576)
    assert limieten.zendtijd_ms(23, 7) == pytest.approx(61.696)
    assert limieten.zendtijd_ms(23, 12) == pytest.approx(1482.752)


def test_zendtijd_tegen_de_nota_van_semtech():
    # Semtech AN1200.37 (EU863-870): zendtijd van het grootste bericht per datarate, op 0,1 ms.
    for aantal_bytes, sf, verwacht_ms in ((64, 12, 2793.5), (64, 11, 1560.6), (64, 10, 698.4), (128, 9, 676.9)):
        assert round(limieten.zendtijd_ms(aantal_bytes, sf), 1) == verwacht_ms


def test_zendtijd_van_ons_bericht():
    # 4 bytes payload + 13 bytes LoRaWAN = 17 bytes
    assert limieten.bericht_bytes(4) == 17
    assert limieten.zendtijd_ms(17, 7) == pytest.approx(51.456)
    assert limieten.zendtijd_ms(17, 12) == pytest.approx(1318.912)


def test_elke_stap_in_sf_duurt_langer():
    tijden = [limieten.zendtijd_ms(17, sf) for sf in range(7, 13)]
    assert tijden == sorted(tijden)


def test_payload_op_de_grens_mag_en_een_byte_meer_niet():
    for sf, hoogste in limieten.MAX_PAYLOAD_BYTES.items():
        limieten.controleer_bericht(hoogste, sf)
        with pytest.raises(limieten.LimietFout):
            limieten.controleer_bericht(hoogste + 1, sf)


def test_spreading_factor_die_niet_bestaat():
    for sf in (6, 13):
        with pytest.raises(limieten.LimietFout):
            limieten.controleer_bericht(4, sf)
        with pytest.raises(limieten.LimietFout):
            limieten.zendtijd_ms(17, sf)


def test_kortste_interval_voor_ons_bericht():
    # SF7: 30 000 ms / 51,456 ms = 583 berichten per dag -> 86 400 s / 583 = 148,2 s (TTN is strenger dan ETSI)
    seconden, regel = limieten.min_interval_s(4, 7)
    assert seconden == pytest.approx(86400 / 583)
    assert "TTN" in regel
    # ETSI alleen zou 100 x 51,456 ms = 5,1 s geven
    assert limieten.zendtijd_ms(17, 7) * 100 / 1000 == pytest.approx(5.1456)


def test_interval_180_mag_op_sf7_en_60_niet():
    limieten.controleer_interval(180, 4, 7)
    with pytest.raises(limieten.LimietFout):
        limieten.controleer_interval(60, 4, 7)


def test_interval_180_is_te_kort_op_sf12():
    with pytest.raises(limieten.LimietFout):
        limieten.controleer_interval(180, 4, 12)
