#!/usr/bin/env python3
"""
Continuous BLE watcher - monitors for Bee to appear.
Press Bee button 5x to enter pairing mode while this runs.
"""

import asyncio
from datetime import datetime
from bleak import BleakScanner

C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_DIM = "\033[2m"
C_GREEN = "\033[92m"
C_YELLOW = "\033[93m"
C_CYAN = "\033[96m"
C_RED = "\033[91m"


def ts():
    return datetime.now().strftime("%H:%M:%S")


async def main():
    print(f"\n{C_BOLD}{C_YELLOW}{'='*70}")
    print("  BEE WATCHER - Continuous Scan")
    print(f"{'='*70}{C_RESET}")
    print(f"\n{C_YELLOW}Press Bee button 5x NOW to enter pairing mode{C_RESET}")
    print(f"{C_YELLOW}Look for blue-green LED flashing{C_RESET}")
    print(f"\n{C_DIM}Scanning continuously for 90 seconds...{C_RESET}\n")

    seen_devices = {}
    bee_found = False
    bee_address = None

    start_time = asyncio.get_event_loop().time()

    for scan_round in range(15):  # 15 rounds x 6 seconds = 90 seconds
        elapsed = asyncio.get_event_loop().time() - start_time
        print(f"\r{C_CYAN}[{ts()}] Scan round {scan_round + 1}/15 ({elapsed:.0f}s elapsed)...{C_RESET}", end="", flush=True)

        devices = await BleakScanner.discover(timeout=6.0, return_adv=True)

        new_devices = []
        for addr, (device, adv) in devices.items():
            if addr not in seen_devices:
                name = device.name or "Unknown"
                rssi = adv.rssi or -100
                services = adv.service_uuids or []
                mfr = adv.manufacturer_data or {}

                # Skip Apple
                if 0x004C in mfr:
                    continue

                seen_devices[addr] = {
                    "name": name,
                    "rssi": rssi,
                    "services": services,
                    "first_seen": ts(),
                }
                new_devices.append((addr, name, rssi, services))

                # Check for Bee
                is_bee = False
                if "bee" in name.lower():
                    is_bee = True
                elif any("e73e" in s.lower() or "594a" in s.lower() for s in services):
                    is_bee = True

                if is_bee and not bee_found:
                    bee_found = True
                    bee_address = addr
                    print(f"\n\n{C_GREEN}{C_BOLD}{'='*70}")
                    print(f"  BEE FOUND!")
                    print(f"{'='*70}{C_RESET}")
                    print(f"\n  Name: {C_GREEN}{name}{C_RESET}")
                    print(f"  Address: {addr}")
                    print(f"  RSSI: {rssi}")
                    if services:
                        print(f"  Services:")
                        for svc in services:
                            print(f"    • {svc}")

        if new_devices and not bee_found:
            print()  # New line after progress indicator
            for addr, name, rssi, services in new_devices:
                print(f"  {C_CYAN}NEW:{C_RESET} {name} (RSSI: {rssi})")
                if services:
                    print(f"       {C_DIM}{services[0][:40]}...{C_RESET}")

        if bee_found:
            break

    print(f"\n\n{C_BOLD}{'='*70}")
    print("  SCAN COMPLETE")
    print(f"{'='*70}{C_RESET}")

    print(f"\n  Total non-Apple devices seen: {len(seen_devices)}")

    if bee_found:
        print(f"\n  {C_GREEN}Bee device found at: {bee_address}{C_RESET}")
        print(f"\n  Next step: Run bee_connect_target.py to connect")
    else:
        print(f"\n  {C_RED}No Bee device detected.{C_RESET}")
        print(f"\n  Devices seen:")
        for addr, info in sorted(seen_devices.items(), key=lambda x: x[1]["rssi"], reverse=True):
            print(f"    • {info['name']} (RSSI: {info['rssi']}) @ {info['first_seen']}")
            if info["services"]:
                print(f"      {C_DIM}{info['services'][0][:50]}{C_RESET}")


if __name__ == "__main__":
    asyncio.run(main())
