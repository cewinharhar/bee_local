#!/usr/bin/env python3
"""
Bee Pioneer Client - No Notifications Mode

Communicates with the Bee device using only writes.
Since macOS can't subscribe to notifications without pairing,
this script just sends commands (the device will process them
even though we can't see the responses).

This is useful for controlling the device (mute/unmute) even
when we can't receive feedback.
"""

import asyncio
import sys
from bleak import BleakClient, BleakScanner

# UUIDs
SERVICE_UUID = "03d5d5c4-a86c-11ee-9d89-8f2089a49e7e"
CONTROL_CHAR_UUID = "05e1f93c-d8d0-5ed8-dd88-379e4c1a3e3e"

# Commands
CMD_GET_DEVICE_ID = bytes([0x0E, 0xC0])
CMD_GET_FIRMWARE = bytes([0x05, 0xC0])
CMD_GET_BATTERY = bytes([0x0F, 0xC0])
CMD_GET_STATE = bytes([0x0A, 0xC0])
CMD_MUTE = bytes([0x06, 0xC0, 0x00])      # Stop recording
CMD_UNMUTE = bytes([0x06, 0xC0, 0x01])    # Start recording
CMD_POWER_OFF = bytes([0x07, 0xC0])


async def send_command(client: BleakClient, name: str, cmd: bytes):
    """Send a command and report status"""
    try:
        await client.write_gatt_char(CONTROL_CHAR_UUID, cmd, response=False)
        print(f"  {name}: Sent {cmd.hex()}")
        return True
    except Exception as e:
        print(f"  {name}: Failed - {e}")
        return False


async def interactive_mode(address: str):
    """Interactive control mode"""
    print(f"Connecting to {address}...")

    async with BleakClient(address, timeout=30.0) as client:
        print(f"Connected: {client.is_connected}")
        print()
        print("="*50)
        print("BEE PIONEER - WRITE-ONLY MODE")
        print("="*50)
        print()
        print("Commands are sent but responses cannot be received")
        print("due to macOS BLE encryption limitations.")
        print()
        print("Available commands:")
        print("  start  - Start recording (unmute)")
        print("  stop   - Stop recording (mute)")
        print("  off    - Power off device")
        print("  id     - Request device ID")
        print("  bat    - Request battery status")
        print("  state  - Request device state")
        print("  fw     - Request firmware version")
        print("  quit   - Exit")
        print()

        while True:
            try:
                cmd = input("bee> ").strip().lower()

                if cmd in ('quit', 'exit', 'q'):
                    break
                elif cmd == 'start':
                    await send_command(client, "UNMUTE/START", CMD_UNMUTE)
                    print("    Device should start recording now")
                elif cmd == 'stop':
                    await send_command(client, "MUTE/STOP", CMD_MUTE)
                    print("    Device should stop recording now")
                elif cmd == 'off':
                    confirm = input("    Power off? (y/n): ")
                    if confirm.lower() == 'y':
                        await send_command(client, "POWER OFF", CMD_POWER_OFF)
                        print("    Device should power off")
                        break
                elif cmd == 'id':
                    await send_command(client, "GET_DEVICE_ID", CMD_GET_DEVICE_ID)
                    print("    (Response sent to device, but we can't see it)")
                elif cmd == 'bat':
                    await send_command(client, "GET_BATTERY", CMD_GET_BATTERY)
                    print("    (Response sent to device, but we can't see it)")
                elif cmd == 'state':
                    await send_command(client, "GET_STATE", CMD_GET_STATE)
                    print("    (Response sent to device, but we can't see it)")
                elif cmd == 'fw':
                    await send_command(client, "GET_FIRMWARE", CMD_GET_FIRMWARE)
                    print("    (Response sent to device, but we can't see it)")
                elif cmd == '':
                    continue
                else:
                    print(f"    Unknown command: {cmd}")

            except EOFError:
                break
            except KeyboardInterrupt:
                print()
                break

    print("Disconnected.")


async def quick_command(address: str, command: str):
    """Send a single command and exit"""
    cmd_map = {
        'start': ('UNMUTE/START', CMD_UNMUTE),
        'stop': ('MUTE/STOP', CMD_MUTE),
        'off': ('POWER OFF', CMD_POWER_OFF),
    }

    if command not in cmd_map:
        print(f"Unknown command: {command}")
        print("Available: start, stop, off")
        return

    name, cmd_bytes = cmd_map[command]

    print(f"Connecting to {address}...")
    async with BleakClient(address, timeout=30.0) as client:
        print(f"Connected: {client.is_connected}")
        await send_command(client, name, cmd_bytes)
    print("Done.")


async def scan_and_connect():
    """Scan for Bee and connect"""
    print("Scanning for Bee...")

    devices = await BleakScanner.discover(timeout=10.0)

    for d in devices:
        name = d.name or ""
        if name.lower() == "bee":
            print(f"Found: {d.address}")
            return d.address
        # Check manufacturer
        if d.metadata and d.metadata.get('manufacturer_data'):
            if 0xBEEE in d.metadata['manufacturer_data']:
                print(f"Found: {d.address}")
                return d.address

    print("Bee not found. Make sure it's in pairing mode.")
    return None


async def main():
    if len(sys.argv) < 2:
        # Scan and connect interactively
        address = await scan_and_connect()
        if address:
            await interactive_mode(address)
    elif len(sys.argv) == 2:
        # Address provided, interactive mode
        await interactive_mode(sys.argv[1])
    elif len(sys.argv) == 3:
        # Address and command provided
        await quick_command(sys.argv[1], sys.argv[2])
    else:
        print("Usage:")
        print("  python bee_nonotify.py                    # Scan and interactive")
        print("  python bee_nonotify.py <address>          # Interactive mode")
        print("  python bee_nonotify.py <address> <cmd>    # Single command")
        print()
        print("Commands: start, stop, off")


if __name__ == "__main__":
    asyncio.run(main())
