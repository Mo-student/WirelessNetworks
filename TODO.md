# TODO before handing in

Report deadline: **Sun 20/12, 23:59** (check Canvas). Upload `report/VERSLAG.pdf` to **both** assignments (BLE and LoRa).

## Now, before Friday

- [x] **Roeland → Mo:** name of the phone app (nRF Connect)
- [x] **Roeland → Mo:** screenshot of the two values in the phone app + 1 sentence (now Figure 3 in the report)
- [x] **Roeland → Mo:** were DRY = 50000 and WET = 17100 really measured? (yes)
- [ ] **Everyone → Mo:** full first and last names for the cover

## Test with real data

At school on Fri 18/12, **or earlier** with Jonathan's own gateway (Roeland's Pico + Jonathan's Heltec + Jonathan's gateway).

1. [ ] ThingSpeak → Channel Settings → **Clear Channel** (removes the test data)
2. [ ] Pico on, Heltec on, antenna on the **LoRa** connector
3. [ ] **Disconnect the phone** from the Pico (otherwise the Heltec can't find it)
4. [ ] Wait about 3 minutes
5. [ ] TTN → `wn-lora` → `heltec-v4-otaa` → **Live data**: message with `field1` and `field2`? **Screenshot**
6. [ ] Tell Mo: did it work, and via which gateway

## After the test (Mo + Claude)

- [ ] Grafana screenshot with real data
- [ ] Fill in the test result and the last sentence of the conclusion
- [ ] Remove all yellow TODO boxes, check the PDF for "TODO"
- [ ] Push the final PDF, upload to Canvas
- [ ] Delete this file
