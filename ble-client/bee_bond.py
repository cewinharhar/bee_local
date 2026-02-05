#!/usr/bin/env python3
"""
Bee Pioneer Bonding/Pairing Script

Attempts to establish a bonded connection with the Bee device.
On macOS, this should trigger the system pairing dialog.
"""

import asyncio
import sys
from bleak import BleakClient, BleakScanner

# UUIDs
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"
AUDIO_CHAR_UUID = "b189a505-a86c-11ee-a5fb-8f2089a49e7e"


async def bond_device(address: str):
    """Connect and attempt to pair/bond with the device"""
    print(f"="*60)
    print("BEE PIONEER PAIRING")
    print(f"="*60)
    print(f"Address: {address}")
    print()

    print("Step 1: Connecting...")

    client = BleakClient(address, timeout=30.0)

    try:
        await client.connect()
        print(f"  Connected: {client.is_connected}")

        # Check if already paired
        print()
        print("Step 2: Checking pairing status...")
        try:
            # bleak 0.20+ has paired property on some backends
            if hasattr(client, 'is_paired'):
                print(f"  Already paired: {client.is_paired}")
        except:
            pass

        # Try to pair explicitly
        print()
        print("Step 3: Attempting to pair...")
        print("  >>> WATCH FOR SYSTEM PAIRING DIALOG <<<")
        print()

        try:
            # Try the pair() method if available
            if hasattr(client, 'pair'):
                paired = await client.pair()
                print(f"  Pairing result: {paired}")
            else:
                print("  pair() method not available on this platform")
                print("  Will try to trigger pairing via characteristic access...")
        except Exception as e:
            print(f"  Pairing attempt: {e}")

        # List services (this might trigger pairing on some systems)
        print()
        print("Step 4: Discovering services...")

        for service in client.services:
            print(f"  Service: {service.uuid}")

            if service.uuid.lower() == SERVICE_UUID.lower():
                print("    ^^^ THIS IS THE BEE SERVICE! ^^^")

                for char in service.characteristics:
                    props = ", ".join(char.properties)
                    print(f"    Char: {char.uuid}")
                    print(f"          Properties: [{props}]")

                    # Check for security requirements
                    if "notify" in char.properties or "indicate" in char.properties:
                        print(f"          Requires: Encryption for notifications")

        # Try to subscribe to notifications - this should trigger pairing
        print()
        print("Step 5: Attempting to subscribe to notifications...")
        print("  This should trigger the pairing dialog if not already paired.")
        print()

        notification_received = asyncio.Event()

        def notification_handler(sender, data):
            print(f"  NOTIFICATION RECEIVED: {data.hex()}")
            notification_received.set()

        try:
            await client.start_notify(CONTROL_CHAR_UUID, notification_handler)
            print("  SUCCESS! Notifications enabled!")
            print()
            print("Step 6: Sending test command (GetDeviceID)...")

            # Send GetDeviceID command
            cmd = bytes([0x0E, 0xC0])  # 0xC00E little-endian
            await client.write_gatt_char(CONTROL_CHAR_UUID, cmd)
            print(f"  Sent: {cmd.hex()}")

            # Wait for response
            try:
                await asyncio.wait_for(notification_received.wait(), timeout=5.0)
                print()
                print("="*60)
                print("SUCCESS! Device is paired and responding!")
                print("="*60)
                print()
                print("You can now use: python bee_cli.py --address " + address)

            except asyncio.TimeoutError:
                print("  No response received (timeout)")

            await client.stop_notify(CONTROL_CHAR_UUID)

        except Exception as e:
            error_msg = str(e)
            print(f"  Failed: {e}")

            if "Encryption" in error_msg or "insufficient" in error_msg.lower():
                print()
                print("="*60)
                print("PAIRING REQUIRED")
                print("="*60)
                print()
                print("The device requires pairing but macOS didn't show the dialog.")
                print()
                print("Options:")
                print()
                print("1. Try using Bluetooth Explorer (Apple developer tool):")
                print("   - Download from Apple Developer website")
                print("   - Use to initiate BLE pairing")
                print()
                print("2. Use 'blueutil' to pair via command line:")
                print("   brew install blueutil")
                print("   blueutil --pair " + address)
                print()
                print("3. Install the patched APK on an Android device:")
                print("   - The APK handles pairing automatically")
                print("   - Once paired with Android, may work better")
                print()
                print("4. Try resetting the Bee completely:")
                print("   - Press button 5x to enter pairing mode")
                print("   - Hold button for 10+ seconds to factory reset")

        # Keep connection for a moment
        await asyncio.sleep(2)

    except asyncio.TimeoutError:
        print("Connection timeout. Make sure device is in pairing mode.")
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if client.is_connected:
            await client.disconnect()
            print()
            print("Disconnected.")


async def scan_and_bond():
    """Scan for Bee and then bond"""
    print("Scanning for Bee device...")

    devices = await BleakScanner.discover(timeout=10.0)

    bee = None
    for d in devices:
        name = d.name or ""
        if name.lower() == "bee" or "bee" in name.lower():
            bee = d
            break
        # Check manufacturer ID
        if d.metadata and d.metadata.get('manufacturer_data'):
            if 0xBEEE in d.metadata['manufacturer_data']:
                bee = d
                break

    if bee:
        print(f"Found: {bee.address} ({bee.name})")
        await bond_device(bee.address)
    else:
        print("Bee not found. Make sure it's in pairing mode (5x button press)")


async def main():
    if len(sys.argv) > 1:
        await bond_device(sys.argv[1])
    else:
        await scan_and_bond()


if __name__ == "__main__":
    asyncio.run(main())
