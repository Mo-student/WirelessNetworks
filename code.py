from machine import Pin, I2C, ADC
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

# Calibration values (replace with your measurements)
DRY = 50000
WET = 17100




# -----------------------------
# Analogue Sensor Setup
# -----------------------------

analog_sensor = ADC(26)   # GP26 / ADC0

def read_moisture():

    raw = analog_sensor.read_u16()

    percent = (
        (DRY - raw) /
        (DRY - WET)
    ) * 100

    percent = max(0, min(100, percent))

    return raw, percent

# -----------------------------
# BLE Setup
# -----------------------------

SERVICE_UUID = bluetooth.UUID(
    "12345678-1234-5678-1234-56789abcdef0"
)

LUX_UUID = bluetooth.UUID(
    "12345678-1234-5678-1234-56789abcdef1"
)

ANALOG_UUID = bluetooth.UUID(
    "12345678-1234-5678-1234-56789abcdef2"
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


analog_characteristic = aioble.Characteristic(
    service,
    ANALOG_UUID,
    read=True,
    notify=True
)

analog_characteristic.write(b"0")


aioble.register_services(service)
# -----------------------------
# Sensor Update Task
# -----------------------------

async def lux_task():

    while True:

        try:
            lux = read_lux()
 
            raw, moisture = read_moisture()
            
            value = "{:.1f}".format(lux)

            lux_characteristic.write(
                str(lux).encode()
            )
   
            analog_characteristic.write(
                "{:.1f}".format(moisture).encode()
            )
   
   
            print(
                "Lux:", round(lux, 1),
                "Moisture:",
                round(moisture,1),
                "%"
            )
            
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
            ) as connection:
                print("Connected")

                # wait until the client disconnects, then advertise again
                await connection.disconnected(timeout_ms=None)
                print("Disconnected")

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
