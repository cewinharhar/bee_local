#!/usr/bin/env python3
"""
Bee Pioneer Pairing Helper

Connects to the Bee and triggers macOS pairing dialog.
Run this first before using bee_cli.py if you get encryption errors.
"""

import asyncio
import sys
from bleak import BleakClient

# UUIDs
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"


async def pair_device(address: str):
    """Connect and attempt to pair with the device"""
    print(f"Connecting to {address}...")
    print("Watch for a macOS pairing dialog!")
    print()

    try:
        async with BleakClient(address, timeout=30.0) as client:
            print(f"Connected: {client.is_connected}")
            print(f"Device name: {client.name or 'Unknown'}")
            print()

            # List services
            print("Services found:")
            for service in client.services:
                print(f"  {service.uuid}")
                for char in service.characteristics:
                    print(f"    {char.uuid} [{', '.join(char.properties)}]")

            # Try to access protected characteristic to trigger pairing
            print()
            print("Attempting to access protected characteristic...")
            print(">>> A macOS pairing dialog should appear <<<")
            print()

            try:
                # Try reading - this should trigger pairing dialog
                value = await client.read_gatt_char(CONTROL_CHAR_UUID)
                print(f"Read successful: {value.hex()}")
                print("Device is already paired!")
            except Exception as e:
                if "Encryption" in str(e) or "insufficient" in str(e).lower():
                    print(f"Pairing required: {e}")
                    print()
                    print("="*50)
                    print("LOOK FOR THE PAIRING DIALOG ON YOUR MAC!")
                    print("Click 'Pair' or 'Allow' when prompted.")
                    print("="*50)
                    print()
                    print("Waiting 30 seconds for you to accept pairing...")

                    # Keep connection open while user accepts pairing
                    for i in range(30):
                        await asyncio.sleep(1)
                        print(f"  Waiting... {30-i}s remaining", end="\r")

                        # Try reading again to see if pairing succeeded
                        try:
                            value = await client.read_gatt_char(CONTROL_CHAR_UUID)
                            print(f"\nPairing successful! Read value: {value.hex()}")
                            break
                        except:
                            pass
                    else:
                        print("\nTimeout. Pairing may not have completed.")
                        print("Try pairing manually in System Preferences → Bluetooth")
                else:
                    print(f"Error: {e}")

            # Try enabling notifications
            print()
            print("Testing notification subscription...")
            try:
                def callback(sender, data):
                    print(f"Received: {data.hex()}")

                await client.start_notify(CONTROL_CHAR_UUID, callback)
                print("Notifications enabled successfully!")
                print()
                print("Device is paired and ready to use!")
                print(f"Run: python bee_cli.py --address {address}")

                # Keep connected briefly to show it works
                await asyncio.sleep(3)
                await client.stop_notify(CONTROL_CHAR_UUID)

            except Exception as e:
                print(f"Notification failed: {e}")
                print()
                print("Pairing may still be needed.")
                print("Try: System Preferences → Bluetooth → Connect to 'Bee'")

    except asyncio.TimeoutError:
        print("Connection timeout. Make sure device is in pairing mode (5x button press)")
    except Exception as e:
        print(f"Connection failed: {e}")


async def main():
    if len(sys.argv) < 2:
        print("Usage: python bee_pair.py <device-address>")
        print()
        print("Example: python bee_pair.py FC3C1693-3BCC-5558-1311-BF2C84B8BA11")
        print()
        print("First run 'python bee_scan.py' to find your device address.")
        return

    address = sys.argv[1]
    await pair_device(address)


if __name__ == "__main__":
    asyncio.run(main())
