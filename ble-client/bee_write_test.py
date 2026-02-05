#!/usr/bin/env python3
"""
Bee Pioneer Write Test

Try to communicate using write-without-response which might not require encryption.
Also tries to trigger pairing by reading from characteristics.
"""

import asyncio
import sys
from bleak import BleakClient

# UUIDs
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"
DFU_SERVICE_UUID = "8d53dc1d-1db7-4cd3-868b-8a527460aa84"


async def test_device(address: str):
    """Test various ways to communicate with the device"""
    print(f"Connecting to {address}...")

    async with BleakClient(address, timeout=30.0) as client:
        print(f"Connected: {client.is_connected}")
        print()

        # List ALL characteristics with their properties
        print("="*60)
        print("ALL CHARACTERISTICS")
        print("="*60)

        readable_chars = []
        writable_chars = []

        for service in client.services:
            print(f"\nService: {service.uuid}")
            for char in service.characteristics:
                props = char.properties
                print(f"  {char.uuid}")
                print(f"    Properties: {props}")

                if "read" in props:
                    readable_chars.append(char)
                if "write-without-response" in props:
                    writable_chars.append((char, "write-without-response"))
                elif "write" in props:
                    writable_chars.append((char, "write"))

                # List descriptors
                for desc in char.descriptors:
                    print(f"    Descriptor: {desc.uuid}")

        # Try reading from all readable characteristics
        print()
        print("="*60)
        print("ATTEMPTING READS (may trigger pairing)")
        print("="*60)

        for char in readable_chars:
            try:
                print(f"\nReading {char.uuid}...")
                value = await client.read_gatt_char(char.uuid)
                print(f"  SUCCESS: {value.hex()} | {''.join(chr(b) if 32<=b<127 else '.' for b in value)}")
            except Exception as e:
                print(f"  Failed: {e}")
                if "Encryption" in str(e):
                    print("  >>> This should have triggered pairing dialog!")

        # Try write-without-response
        print()
        print("="*60)
        print("ATTEMPTING WRITE-WITHOUT-RESPONSE")
        print("="*60)

        # GetDeviceID command
        cmd_get_device_id = bytes([0x0E, 0xC0])
        # GetBattery command
        cmd_get_battery = bytes([0x0F, 0xC0])

        try:
            print(f"\nWriting GetDeviceID (0xC00E) to {CONTROL_CHAR_UUID}...")
            print(f"  Using write_gatt_char with response=False...")
            await client.write_gatt_char(CONTROL_CHAR_UUID, cmd_get_device_id, response=False)
            print("  Write succeeded!")

            # Small delay
            await asyncio.sleep(0.5)

            print(f"\nWriting GetBattery (0xC00F) to {CONTROL_CHAR_UUID}...")
            await client.write_gatt_char(CONTROL_CHAR_UUID, cmd_get_battery, response=False)
            print("  Write succeeded!")

        except Exception as e:
            print(f"  Write failed: {e}")

        # Try enabling notifications one more time
        print()
        print("="*60)
        print("RETRY NOTIFICATIONS (after writes)")
        print("="*60)

        received_data = []

        def handler(sender, data):
            print(f"  RECEIVED: {data.hex()}")
            received_data.append(data)

        try:
            print(f"\nEnabling notifications on {CONTROL_CHAR_UUID}...")
            await client.start_notify(CONTROL_CHAR_UUID, handler)
            print("  SUCCESS! Notifications enabled!")

            # Send command and wait
            print("\nSending GetDeviceID...")
            await client.write_gatt_char(CONTROL_CHAR_UUID, cmd_get_device_id, response=False)

            print("Waiting for response...")
            await asyncio.sleep(3)

            if received_data:
                print(f"\nReceived {len(received_data)} notifications!")
                for data in received_data:
                    print(f"  {data.hex()}")
            else:
                print("\nNo notifications received.")

            await client.stop_notify(CONTROL_CHAR_UUID)

        except Exception as e:
            print(f"  Failed: {e}")

            if "Encryption" in str(e):
                print()
                print("="*60)
                print("ENCRYPTION STILL REQUIRED")
                print("="*60)
                print()
                print("The device strictly requires pairing/bonding.")
                print()
                print("NEXT STEPS TO TRY:")
                print()
                print("1. Use nRF Connect on your phone:")
                print("   - Connect to Bee")
                print("   - Go to the service 03d5d5c4...")
                print("   - Tap the notification icon (triple arrow) on 05e1f93c...")
                print("   - If it asks to bond/pair, accept")
                print("   - Write '0EC0' to the characteristic")
                print("   - See if you get a response")
                print()
                print("2. If nRF Connect works, the device DOES accept")
                print("   third-party connections. The issue is just macOS")
                print("   BLE pairing, which is notoriously difficult.")
                print()
                print("3. Try on Linux (better BLE pairing support):")
                print("   - Use a Linux machine or VM with Bluetooth passthrough")
                print("   - bluetoothctl can handle BLE pairing")

        # Keep connection briefly
        print()
        print("Keeping connection for 5 more seconds...")
        await asyncio.sleep(5)

    print("\nDisconnected.")


async def main():
    if len(sys.argv) < 2:
        print("Usage: python bee_write_test.py <address>")
        print("Example: python bee_write_test.py FC3C1693-3BCC-5558-1311-BF2C84B8BA11")
        return

    await test_device(sys.argv[1])


if __name__ == "__main__":
    asyncio.run(main())
