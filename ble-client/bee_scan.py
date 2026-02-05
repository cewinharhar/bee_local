#!/usr/bin/env python3
"""
Bee Pioneer BLE Scanner

Scans for ALL nearby BLE devices and displays detailed information.
Use this to find your Bee device when the address is unknown.
"""

import asyncio
import sys
from bleak import BleakScanner, BleakClient
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData


# Known Bee UUIDs to look for
BEE_SERVICE_UUIDS = [
    "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e",  # APK v1.0.1 full
    "0000d5c4-0000-1000-8000-00805f9b34fb",  # 16-bit short form (0xD5C4)
    "e73e0001-ef1b-4e74-8291-2e4f3164f3b5",  # Newer firmware
]

# Bee manufacturer ID
BEE_MANUFACTURER_ID = 0xBEEE


def is_likely_bee(device: BLEDevice, adv: AdvertisementData) -> bool:
    """Check if device might be a Bee"""
    # Check name - exact match or contains "bee"
    name = device.name or adv.local_name or ""
    if name.lower() == "bee" or "bee" in name.lower():
        return True

    # Check manufacturer ID (0xBEEE)
    if adv.manufacturer_data:
        if BEE_MANUFACTURER_ID in adv.manufacturer_data:
            return True

    # Check service UUIDs (including 0xD5C4 short form)
    for uuid in (adv.service_uuids or []):
        uuid_str = str(uuid).lower()
        # Check for d5c4 anywhere in the UUID
        if "d5c4" in uuid_str:
            return True
        for bee_uuid in BEE_SERVICE_UUIDS:
            if bee_uuid.lower() in uuid_str or uuid_str in bee_uuid.lower():
                return True

    return False


async def scan_all(duration: float = 10.0):
    """Scan and display all BLE devices"""
    print(f"Scanning for {duration} seconds...")
    print("=" * 70)

    devices_found = {}

    def callback(device: BLEDevice, adv: AdvertisementData):
        # Store device with latest advertisement data
        devices_found[device.address] = (device, adv)

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    await asyncio.sleep(duration)
    await scanner.stop()

    # Sort by RSSI (strongest first)
    sorted_devices = sorted(
        devices_found.values(),
        key=lambda x: x[1].rssi if x[1].rssi else -100,
        reverse=True
    )

    print(f"\nFound {len(sorted_devices)} devices:\n")

    bee_candidates = []

    for device, adv in sorted_devices:
        name = device.name or adv.local_name or "(unnamed)"
        rssi = adv.rssi or "?"

        # Check if likely Bee
        likely_bee = is_likely_bee(device, adv)
        if likely_bee:
            bee_candidates.append((device, adv))

        # Format output
        marker = " *** POSSIBLE BEE ***" if likely_bee else ""
        print(f"[{rssi:>4}] {device.address}  {name}{marker}")

        # Show service UUIDs if present
        if adv.service_uuids:
            for uuid in adv.service_uuids:
                print(f"         Service: {uuid}")

        # Show manufacturer data if present
        if adv.manufacturer_data:
            for mfr_id, data in adv.manufacturer_data.items():
                print(f"         Manufacturer 0x{mfr_id:04X}: {data.hex()}")

    print("=" * 70)

    if bee_candidates:
        print("\n*** LIKELY BEE DEVICES ***")
        for device, adv in bee_candidates:
            print(f"  Address: {device.address}")
            print(f"  Name: {device.name or adv.local_name or '(unnamed)'}")
            print(f"  RSSI: {adv.rssi}")
            if adv.service_uuids:
                print(f"  Services: {', '.join(str(u) for u in adv.service_uuids)}")
            print()
    else:
        print("\nNo obvious Bee devices found.")
        print("Make sure your Bee is in pairing mode (5x button press, blue-green LED).")
        print("\nTry connecting to devices manually with:")
        print("  python bee_scan.py --probe <ADDRESS>")

    return bee_candidates


async def probe_device(address: str):
    """Connect to a device and list its services"""
    print(f"Probing {address}...")

    try:
        async with BleakClient(address, timeout=15.0) as client:
            print(f"Connected to {address}")
            print(f"Name: {client.name or '(unknown)'}")
            print("\nServices:")

            for service in client.services:
                print(f"\n  Service: {service.uuid}")
                if service.description:
                    print(f"    Description: {service.description}")

                for char in service.characteristics:
                    props = ", ".join(char.properties)
                    print(f"    Char: {char.uuid} [{props}]")

                    # Try to read if readable
                    if "read" in char.properties:
                        try:
                            value = await client.read_gatt_char(char.uuid)
                            # Show as hex and ASCII if printable
                            hex_str = value.hex()
                            ascii_str = ''.join(chr(b) if 32 <= b < 127 else '.' for b in value)
                            print(f"      Value: {hex_str} | {ascii_str}")
                        except Exception as e:
                            print(f"      Read error: {e}")

            # Check for Bee-specific service
            bee_service = None
            for uuid in BEE_SERVICE_UUIDS:
                try:
                    svc = client.services.get_service(uuid)
                    if svc:
                        bee_service = svc
                        break
                except:
                    pass

            if bee_service:
                print(f"\n*** THIS IS A BEE DEVICE! ***")
                print(f"Use this address with bee_cli.py:")
                print(f"  python bee_cli.py --address {address}")

    except asyncio.TimeoutError:
        print(f"Timeout connecting to {address}")
    except Exception as e:
        print(f"Error: {e}")


async def continuous_scan(duration: float = 60.0):
    """Continuous scan showing devices as they appear"""
    print(f"Continuous scanning for {duration} seconds...")
    print("Devices will appear as they're detected.")
    print("Press Ctrl+C to stop.\n")

    seen = set()

    def callback(device: BLEDevice, adv: AdvertisementData):
        if device.address not in seen:
            seen.add(device.address)
            name = device.name or adv.local_name or "(unnamed)"
            rssi = adv.rssi or "?"
            likely_bee = is_likely_bee(device, adv)
            marker = " *** POSSIBLE BEE ***" if likely_bee else ""
            print(f"[{rssi:>4}] {device.address}  {name}{marker}")
            if adv.service_uuids:
                for uuid in adv.service_uuids:
                    print(f"         Service: {uuid}")

    scanner = BleakScanner(detection_callback=callback)

    try:
        await scanner.start()
        await asyncio.sleep(duration)
    except KeyboardInterrupt:
        pass
    finally:
        await scanner.stop()

    print(f"\nSaw {len(seen)} unique devices")


async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Bee Pioneer BLE Scanner")
    parser.add_argument("--duration", "-d", type=float, default=10.0,
                        help="Scan duration in seconds")
    parser.add_argument("--probe", "-p", type=str, default=None,
                        help="Probe a specific device address")
    parser.add_argument("--continuous", "-c", action="store_true",
                        help="Continuous scanning mode")
    args = parser.parse_args()

    if args.probe:
        await probe_device(args.probe)
    elif args.continuous:
        await continuous_scan(args.duration)
    else:
        await scan_all(args.duration)


if __name__ == "__main__":
    asyncio.run(main())
