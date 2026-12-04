from machine import Pin, I2C
import bluetooth
import aioble
import asyncio
import struct
import time

# -----------------------------
# BH1750 Setup
# -----------------------------

BH1750_ADDR = 0x23

i2c = I2C(
    0,
    scl=Pin(1),
    sda=Pin(0),
    freq=100000
)

def read_lux():
    i2c.writeto(BH1750_ADDR, b'\x10')

    time.sleep_ms(180)

    data = i2c.readfrom(BH1750_ADDR, 2)

    raw = (data[0] << 8) | data[1]

    return raw / 1.2

# -----------------------------
# BLE Setup
# -----------------------------

SERVICE_UUID = bluetooth.UUID(
    "12345678-1234-5678-1234-56789abcdef0"
)

LUX_UUID = bluetooth.UUID(
    "12345678-1234-5678-1234-56789abcdef1"
)

service = aioble.Service(
    SERVICE_UUID
)

lux_characteristic = aioble.Characteristic(
    service,
    LUX_UUID,
    read=True,
    notify=True
)
lux_characteristic.write(b"0.0")
aioble.register_services(service)

# -----------------------------
# Sensor Update Task
# -----------------------------

async def lux_task():

    while True:

        try:
            lux = read_lux()

            value = "{:.1f}".format(lux)

            lux_characteristic.write(
                str(lux).encode()
            )
            
            print("Sent", value)
            
        except Exception as e:
            print("Sensor error:", e)

        await asyncio.sleep(5)

# -----------------------------
# BLE Advertising
# -----------------------------

async def ble_task():

    while True:

        try:
            async with await aioble.advertise(
                250000,
                name="PicoLux",
                services=[SERVICE_UUID]
            ):
                print("Connected")

                await asyncio.sleep(3600)

        except Exception as e:
            print("BLE error:", e)

# -----------------------------
# Main
# -----------------------------

async def main():

    asyncio.create_task(
        lux_task()
    )

    await ble_task()

asyncio.run(main())
