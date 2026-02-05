#!/usr/bin/env python3
"""
Bee Pioneer BLE Discovery - Clean Scan & Parallel Device Testing

This script:
1. Scans all BLE devices (with phone/watch BT off)
2. Probes ALL unknown devices in parallel
3. Uses the "$" read test to confirm Bee identity
4. Runs protocol discovery on confirmed Bee
"""

import asyncio
import struct
from datetime import datetime
from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

# ANSI colors
class C:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    MAGENTA = "\033[95m"

# Real Bee UUIDs (discovered from device - NOT the APK)
BEE_SERVICE_1 = "e73e0001-ef1b-4e74-8291-2e4f3164f3b5"
BEE_READ_CHAR = "e73e0002-ef1b-4e74-8291-2e4f3164f3b5"  # Returns "$" (0x24)
BEE_SERVICE_2 = "594a34fc-31db-11ea-978f-2e728ce88125"
BEE_INDICATE_CHAR = "594a36e6-31db-11ea-978f-2e728ce88125"
BEE_WRITE_CHAR = "594a3010-31db-11ea-978f-2e728ce88125"
BEE_CUSTOM_CCCD = "594a3952-31db-11ea-978f-2e728ce88125"  # Custom descriptor

# Old APK commands (may not work on new firmware)
OLD_COMMANDS = [
    (b'\x0e\xc0', "GetDeviceID (LE)"),
    (b'\xc0\x0e', "GetDeviceID (BE)"),
    (b'\x05\xc0', "GetFirmware (LE)"),
    (b'\xc0\x05', "GetFirmware (BE)"),
    (b'\x0f\xc0', "GetBattery (LE)"),
    (b'\x0a\xc0', "GetState (LE)"),
]

# Generic probes to try
GENERIC_PROBES = [
    (b'\x00', "null"),
    (b'\x01', "0x01"),
    (b'\x02', "0x02"),
    (b'\x00\x00', "0x0000"),
    (b'\x00\x01', "0x0001"),
    (b'\x01\x00', "0x0100"),
    (b'?', "query"),
    (b'V', "version"),
    (b'\x00\x00\x00\x00', "4-null"),
]

# Names to skip (Samsung/phone devices)
SKIP_NAMES = ["samsung", "s22", "galaxy", "cewin", "watch", "buds"]


def ts():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def is_skip_name(name: str) -> bool:
    if not name:
        return False
    name_lower = name.lower()
    return any(skip in name_lower for skip in SKIP_NAMES)


class ProbeResult:
    def __init__(self, address: str):
        self.address = address
        self.name = "Unknown"
        self.rssi = -100
        self.connected = False
        self.error = None
        self.is_bee = False
        self.bee_score = 0
        self.services = []
        self.dollar_value = None  # Value from e73e0002 read
        self.readable_values = {}
        self.writable_chars = []
        self.notify_chars = []
        self.indicators = []

    def __repr__(self):
        status = "BEE" if self.is_bee else ("OK" if self.connected else "FAIL")
        return f"<{self.name} [{status}] score={self.bee_score}>"


async def probe_device(device_info: dict) -> ProbeResult:
    """Probe a single device for Bee identification."""
    result = ProbeResult(device_info["address"])
    result.name = device_info["name"]
    result.rssi = device_info["rssi"]

    # Skip Samsung devices
    if is_skip_name(result.name):
        result.error = "Skipped (Samsung/phone)"
        result.indicators.append(f"SKIP: Name matches {result.name}")
        return result

    try:
        async with BleakClient(device_info["address"], timeout=8.0) as client:
            result.connected = True

            for service in client.services:
                svc_uuid = service.uuid.lower()
                svc_info = {"uuid": service.uuid, "chars": []}

                # Check for Bee service UUIDs
                if "e73e0001" in svc_uuid:
                    result.bee_score += 3
                    result.indicators.append(f"SERVICE: e73e0001 (primary Bee)")
                elif "594a34fc" in svc_uuid:
                    result.bee_score += 2
                    result.indicators.append(f"SERVICE: 594a34fc (control)")
                elif "fcf1" in svc_uuid:
                    result.bee_score += 1
                    result.indicators.append(f"SERVICE: fcf1 (Google Fast Pair)")

                for char in service.characteristics:
                    char_uuid = char.uuid.lower()
                    props = list(char.properties)
                    char_info = {"uuid": char.uuid, "props": props}

                    # Track writable/notify chars
                    if "write" in props or "write-without-response" in props:
                        result.writable_chars.append(char.uuid)
                    if "notify" in props or "indicate" in props:
                        result.notify_chars.append(char.uuid)

                    # THE KEY TEST: Read e73e0002 for "$"
                    if "e73e0002" in char_uuid and "read" in props:
                        try:
                            value = await client.read_gatt_char(char.uuid)
                            result.dollar_value = value
                            char_info["value"] = value.hex()
                            result.readable_values[char.uuid] = value

                            if value and value[0] == 0x24:  # '$'
                                result.bee_score += 10  # Definitive!
                                result.indicators.append(f'READ: e73e0002 = "$" (0x24) ← CONFIRMED BEE')
                            else:
                                result.indicators.append(f'READ: e73e0002 = {value.hex()}')
                        except Exception as e:
                            char_info["error"] = str(e)[:30]

                    # Read other characteristics for info
                    elif "read" in props:
                        try:
                            value = await client.read_gatt_char(char.uuid)
                            char_info["value"] = value.hex()
                            result.readable_values[char.uuid] = value
                            try:
                                text = value.decode('utf-8', errors='ignore').strip('\x00')
                                if text and text.isprintable():
                                    char_info["text"] = text
                                    if "bee" in text.lower():
                                        result.bee_score += 5
                                        result.indicators.append(f'READ: "{text}" contains "bee"')
                            except:
                                pass
                        except:
                            pass

                    svc_info["chars"].append(char_info)
                result.services.append(svc_info)

            # Final determination
            result.is_bee = result.bee_score >= 10

    except asyncio.TimeoutError:
        result.error = "Connection timeout"
    except BleakError as e:
        result.error = str(e)[:50]
    except Exception as e:
        result.error = str(e)[:50]

    return result


async def scan_devices(timeout: float = 12.0) -> list:
    """Scan for all BLE devices."""
    print(f"\n{C.CYAN}[{ts()}] Scanning for {timeout}s...{C.RESET}")

    devices = await BleakScanner.discover(timeout=timeout, return_adv=True)

    result = []
    for addr, (device, adv) in devices.items():
        mfr = adv.manufacturer_data or {}
        is_apple = 0x004C in mfr

        result.append({
            "address": addr,
            "name": device.name or "Unknown",
            "rssi": adv.rssi or -100,
            "services": adv.service_uuids or [],
            "mfr_data": mfr,
            "is_apple": is_apple,
        })

    result.sort(key=lambda x: x["rssi"], reverse=True)
    return result


async def parallel_probe_all(devices: list) -> list:
    """Probe all non-Apple devices in parallel."""
    # Filter out Apple devices
    targets = [d for d in devices if not d["is_apple"]]

    if not targets:
        print(f"{C.YELLOW}No non-Apple devices to probe{C.RESET}")
        return []

    print(f"\n{C.CYAN}[{ts()}] Probing {len(targets)} devices in parallel...{C.RESET}")

    # Create probe tasks
    tasks = [probe_device(d) for d in targets]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Filter out exceptions
    probe_results = []
    for r in results:
        if isinstance(r, ProbeResult):
            probe_results.append(r)

    return probe_results


def print_probe_summary(results: list):
    """Print summary of probe results."""
    print(f"\n{C.BOLD}{'='*70}")
    print(f"  PROBE RESULTS")
    print(f"{'='*70}{C.RESET}")

    connected = [r for r in results if r.connected]
    bees = [r for r in results if r.is_bee]

    print(f"\n  Probed: {len(results)} devices")
    print(f"  Connected: {C.GREEN}{len(connected)}{C.RESET}")
    print(f"  Bee devices: {C.GREEN if bees else C.RED}{len(bees)}{C.RESET}")

    # Sort by score
    results.sort(key=lambda x: (-x.bee_score, -x.rssi))

    print(f"\n{C.BOLD}{'#':>3} {'Score':>5} {'RSSI':>5} {'Name':<25} {'Status':<12}{C.RESET}")
    print("-" * 70)

    for i, r in enumerate(results):
        if r.is_bee:
            status = f"{C.GREEN}BEE{C.RESET}"
            name_c = C.GREEN
        elif r.connected:
            status = f"{C.BLUE}OK{C.RESET}"
            name_c = ""
        elif "Skipped" in str(r.error):
            status = f"{C.DIM}skip{C.RESET}"
            name_c = C.DIM
        else:
            status = f"{C.RED}fail{C.RESET}"
            name_c = C.DIM

        name_str = r.name[:25] if r.name else "Unknown"
        print(f"{i:>3} {r.bee_score:>5} {r.rssi:>5} {name_c}{name_str:<25}{C.RESET} {status}")

        # Show indicators for interesting devices
        if r.bee_score > 0 or r.is_bee:
            for ind in r.indicators:
                print(f"      {C.CYAN}→ {ind}{C.RESET}")

    return bees


class NotificationCollector:
    """Collect notifications from device."""
    def __init__(self):
        self.notifications = []

    def make_handler(self, char_uuid: str):
        def handler(sender, data: bytearray):
            entry = {
                "time": ts(),
                "char": char_uuid,
                "data": bytes(data),
            }
            self.notifications.append(entry)

            # Print immediately
            data_hex = bytes(data).hex()
            short_uuid = char_uuid.split('-')[0]
            print(f"  {C.GREEN}[{entry['time']}] NOTIFY {short_uuid}: {data_hex}{C.RESET}")

            # Decode attempts
            if len(data) >= 2:
                le = struct.unpack("<H", data[:2])[0]
                be = struct.unpack(">H", data[:2])[0]
                print(f"           {C.DIM}LE=0x{le:04X} BE=0x{be:04X} payload={bytes(data[2:]).hex()}{C.RESET}")

        return handler


async def protocol_discovery(bee: ProbeResult):
    """Run full protocol discovery on confirmed Bee device."""
    print(f"\n{C.BOLD}{C.GREEN}{'='*70}")
    print(f"  PROTOCOL DISCOVERY: {bee.name}")
    print(f"  Address: {bee.address}")
    print(f"{'='*70}{C.RESET}")

    collector = NotificationCollector()

    try:
        async with BleakClient(bee.address, timeout=15.0) as client:
            print(f"\n{C.GREEN}Connected!{C.RESET}")

            # Print service structure
            print(f"\n{C.BOLD}Services:{C.RESET}")
            for svc in client.services:
                print(f"  {C.CYAN}{svc.uuid}{C.RESET}")
                for char in svc.characteristics:
                    props = ",".join(char.properties)
                    print(f"    └─ {char.uuid} [{props}]")
                    for desc in char.descriptors:
                        print(f"        └─ {desc.uuid} (descriptor)")

            # STEP 1: Try to subscribe to notifications
            print(f"\n{C.BOLD}Step 1: Subscribe to notifications{C.RESET}")
            subscribed = []

            for svc in client.services:
                for char in svc.characteristics:
                    if "indicate" in char.properties or "notify" in char.properties:
                        try:
                            await client.start_notify(char.uuid, collector.make_handler(char.uuid))
                            subscribed.append(char.uuid)
                            print(f"  {C.GREEN}✓{C.RESET} {char.uuid.split('-')[0]}")
                        except Exception as e:
                            print(f"  {C.RED}✗{C.RESET} {char.uuid.split('-')[0]}: {str(e)[:40]}")

                            # Try custom descriptor method
                            if "cccd" in str(e).lower() or "not found" in str(e).lower():
                                for desc in char.descriptors:
                                    if "3952" in desc.uuid:  # Custom CCCD
                                        try:
                                            await client.write_gatt_descriptor(desc.handle, b'\x02\x00')
                                            print(f"    {C.YELLOW}→ Wrote custom CCCD {desc.uuid}{C.RESET}")
                                        except Exception as e2:
                                            print(f"    {C.DIM}→ Custom CCCD failed: {e2}{C.RESET}")

            # STEP 2: Button press detection
            print(f"\n{C.BOLD}Step 2: Button Press Detection (10s){C.RESET}")
            print(f"{C.YELLOW}Press the Bee button NOW: single press, double press, long press{C.RESET}")

            collector.notifications.clear()
            await asyncio.sleep(10)

            if collector.notifications:
                print(f"\n{C.GREEN}Received {len(collector.notifications)} notifications during button test!{C.RESET}")
            else:
                print(f"\n{C.YELLOW}No notifications during button test{C.RESET}")

            # STEP 3: Command probing
            print(f"\n{C.BOLD}Step 3: Command Probing{C.RESET}")

            # Find writable characteristics
            write_chars = []
            for svc in client.services:
                for char in svc.characteristics:
                    if "write" in char.properties or "write-without-response" in char.properties:
                        write_chars.append((char.uuid, "write-without-response" in char.properties))

            print(f"  Found {len(write_chars)} writable characteristics")

            for char_uuid, has_wnr in write_chars:
                short_uuid = char_uuid.split('-')[0]
                print(f"\n  {C.CYAN}Testing: {short_uuid}{C.RESET}")

                # Try old Bee commands
                print(f"    {C.DIM}Old Bee commands:{C.RESET}")
                for cmd_bytes, cmd_name in OLD_COMMANDS[:4]:
                    collector.notifications.clear()
                    try:
                        if has_wnr:
                            await client.write_gatt_char(char_uuid, cmd_bytes, response=False)
                        else:
                            await client.write_gatt_char(char_uuid, cmd_bytes)
                        await asyncio.sleep(0.3)

                        if collector.notifications:
                            print(f"    {C.GREEN}✓ {cmd_name} → RESPONSE!{C.RESET}")
                        else:
                            print(f"    {C.DIM}  {cmd_name} → no response{C.RESET}")
                    except Exception as e:
                        print(f"    {C.RED}✗ {cmd_name} → {str(e)[:30]}{C.RESET}")

                # Try generic probes
                print(f"    {C.DIM}Generic probes:{C.RESET}")
                for probe_bytes, probe_name in GENERIC_PROBES[:5]:
                    collector.notifications.clear()
                    try:
                        if has_wnr:
                            await client.write_gatt_char(char_uuid, probe_bytes, response=False)
                        else:
                            await client.write_gatt_char(char_uuid, probe_bytes)
                        await asyncio.sleep(0.2)

                        if collector.notifications:
                            print(f"    {C.GREEN}✓ {probe_name} → RESPONSE!{C.RESET}")
                    except:
                        pass

            # STEP 4: Extended monitoring
            print(f"\n{C.BOLD}Step 4: Extended Monitoring (15s){C.RESET}")
            print(f"{C.YELLOW}Try different button actions: single, double, long press, recording...{C.RESET}")

            collector.notifications.clear()
            await asyncio.sleep(15)

            # Final summary
            print(f"\n{C.BOLD}{'='*70}")
            print(f"  DISCOVERY SUMMARY")
            print(f"{'='*70}{C.RESET}")
            print(f"  Device: {bee.name} ({bee.address})")
            print(f"  Subscribed chars: {len(subscribed)}")
            print(f"  Total notifications: {len(collector.notifications)}")

            if collector.notifications:
                print(f"\n  {C.GREEN}This device IS responding to interactions!{C.RESET}")
                print(f"  Unique notification patterns:")
                seen = set()
                for n in collector.notifications:
                    key = (n['char'].split('-')[0], n['data'].hex())
                    if key not in seen:
                        seen.add(key)
                        print(f"    {key[0]}: {key[1]}")
            else:
                print(f"\n  {C.YELLOW}No notifications received. Protocol may need further analysis.{C.RESET}")

    except Exception as e:
        print(f"\n{C.RED}Error during discovery: {e}{C.RESET}")


async def main():
    print(f"\n{C.BOLD}{C.YELLOW}{'='*70}")
    print(f"  BEE PIONEER BLE DISCOVERY")
    print(f"  Clean scan with phone/watch Bluetooth OFF")
    print(f"{'='*70}{C.RESET}")

    print(f"\n{C.YELLOW}Prerequisites:{C.RESET}")
    print(f"  • Phone Bluetooth: OFF")
    print(f"  • Watch Bluetooth: OFF")
    print(f"  • Bee: Press button 5x for pairing mode (blue-green LED)")

    print(f"\n{C.BOLD}Starting scan...{C.RESET}")

    # Step 1: Scan
    devices = await scan_devices(timeout=12.0)

    apple_count = sum(1 for d in devices if d["is_apple"])
    non_apple = len(devices) - apple_count

    print(f"\n  Found {len(devices)} devices total")
    print(f"  Apple devices: {apple_count} (will skip)")
    print(f"  Other devices: {C.GREEN}{non_apple}{C.RESET}")

    # Step 2: Parallel probe
    results = await parallel_probe_all(devices)
    bees = print_probe_summary(results)

    # Step 3: If Bee found, run protocol discovery
    if bees:
        print(f"\n{C.GREEN}{C.BOLD}{'='*70}")
        print(f"  BEE DEVICE FOUND!")
        print(f"{'='*70}{C.RESET}")

        bee = bees[0]  # Take highest scoring Bee
        print(f"\n  Name: {bee.name}")
        print(f"  Address: {bee.address}")
        print(f"  Score: {bee.bee_score}")
        print(f"  Dollar test: {bee.dollar_value.hex() if bee.dollar_value else 'N/A'}")

        print(f"\n{C.BOLD}Running protocol discovery...{C.RESET}")
        await protocol_discovery(bee)
    else:
        print(f"\n{C.RED}No Bee device found in this scan.{C.RESET}")
        print(f"\n{C.YELLOW}Suggestions:{C.RESET}")
        print(f"  1. Ensure Bee is in pairing mode (blue-green LED)")
        print(f"  2. Press button 5x to reset pairing")
        print(f"  3. Move Bee closer to Mac")
        print(f"  4. Check Bee battery (charge if needed)")

        # Offer to show all non-Apple devices
        if results:
            print(f"\n{C.CYAN}Non-Apple devices found:{C.RESET}")
            for r in results:
                if r.connected:
                    print(f"  • {r.name} (RSSI: {r.rssi}, score: {r.bee_score})")
                    if r.readable_values:
                        for uuid, val in r.readable_values.items():
                            short = uuid.split('-')[0]
                            print(f"      {short}: {val.hex()}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{C.DIM}Interrupted{C.RESET}")
