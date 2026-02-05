#!/usr/bin/env python3
"""
Bee Pioneer Interactive CLI

Interactive command-line interface for controlling the Bee Pioneer device.

Usage:
    python bee_cli.py [--address ADDRESS]

Commands:
    connect [address]  - Connect to device
    disconnect         - Disconnect from device
    status             - Show device status
    battery            - Show battery level
    firmware           - Show firmware version
    start              - Start recording (unmute)
    stop               - Stop recording (mute)
    record [seconds]   - Record audio for N seconds
    save [filename]    - Save recorded audio
    poweroff           - Power off device
    scan               - Scan for nearby Bee devices
    help               - Show this help
    quit/exit          - Exit program
"""

import asyncio
import cmd
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from bee_client import (
    BeeClient, DeviceState, DeviceStatus, CodecType,
    scan_for_bee, DEFAULT_DEVICE_ADDRESS
)
from bee_audio import AudioRecorder, AudioSession


# Configure logging
logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# CLI Application
# ============================================================================

class BeeCLI:
    """
    Interactive command-line interface for Bee Pioneer control.
    """

    def __init__(self):
        self.client = BeeClient()
        self.recorder: Optional[AudioRecorder] = None
        self.session: Optional[AudioSession] = None
        self.recording_task: Optional[asyncio.Task] = None
        self._running = True

        # Event handlers for real-time display
        self.client.on_button_double_press(self._on_double_press)
        self.client.on_button_hold(self._on_hold)
        self.client.on_device_state_change(self._on_state_change)
        self.client.on_battery_change(self._on_battery_change)
        self.client.on_charging_change(self._on_charging_change)

        # Audio frame tracking
        self.audio_frames: list[bytes] = []
        self.client.on_audio(self._on_audio_frame)

    def _on_double_press(self):
        print("\n[EVENT] Button double-press detected")
        print("bee> ", end="", flush=True)

    def _on_hold(self, pressed: bool):
        print(f"\n[EVENT] Button {'pressed' if pressed else 'released'}")
        print("bee> ", end="", flush=True)

    def _on_state_change(self, status: DeviceStatus):
        print(f"\n[EVENT] State changed: {status}")
        print("bee> ", end="", flush=True)

    def _on_battery_change(self, level: int):
        print(f"\n[EVENT] Battery: {level}%")
        print("bee> ", end="", flush=True)

    def _on_charging_change(self, charging: bool):
        print(f"\n[EVENT] Charging: {charging}")
        print("bee> ", end="", flush=True)

    def _on_audio_frame(self, frame: bytes):
        self.audio_frames.append(frame)

    # -------------------------------------------------------------------------
    # Commands
    # -------------------------------------------------------------------------

    async def cmd_connect(self, address: str = DEFAULT_DEVICE_ADDRESS) -> bool:
        """Connect to device"""
        print(f"Connecting to {address}...")

        if await self.client.connect(address):
            print("Connected!")
            await self.client.initialize()
            self._print_status()
            return True
        else:
            print("Connection failed")
            return False

    async def cmd_disconnect(self):
        """Disconnect from device"""
        if self.client.connected:
            await self.client.disconnect()
            print("Disconnected")
        else:
            print("Not connected")

    async def cmd_status(self):
        """Show device status"""
        if not self.client.connected:
            print("Not connected")
            return

        await self.client.get_device_state()
        await self.client.get_battery()
        self._print_status()

    def _print_status(self):
        """Print formatted device status"""
        if not self.client.connected:
            print("Status: Disconnected")
            return

        print("\n" + "="*40)
        print("BEE PIONEER STATUS")
        print("="*40)
        print(f"  Device ID:  {self.client.device_id or 'Unknown'}")
        print(f"  Firmware:   {self.client.firmware or 'Unknown'}")
        print(f"  Battery:    {self.client.battery or 'Unknown'}")
        print(f"  State:      {self.client.status.state if self.client.status else 'Unknown'}")
        print(f"  Codec:      {self.client.status.codec if self.client.status else 'Unknown'}")
        print(f"  Bitrate:    {self.client.bitrate or 'Unknown'} bps")
        print(f"  Audio:      {len(self.audio_frames)} frames captured")
        print("="*40 + "\n")

    async def cmd_battery(self):
        """Show battery status"""
        if not self.client.connected:
            print("Not connected")
            return

        await self.client.get_battery()
        if self.client.battery:
            charging = " (charging)" if self.client.battery.charging else ""
            print(f"Battery: {self.client.battery.level}%{charging}")
        else:
            print("Failed to get battery status")

    async def cmd_firmware(self):
        """Show firmware version"""
        if not self.client.connected:
            print("Not connected")
            return

        await self.client.get_firmware_version()
        if self.client.firmware:
            print(f"Firmware: {self.client.firmware}")
        else:
            print("Failed to get firmware version")

    async def cmd_start(self):
        """Start recording (unmute device)"""
        if not self.client.connected:
            print("Not connected")
            return

        self.audio_frames.clear()
        if await self.client.start_recording():
            print("Recording started")
        else:
            print("Failed to start recording")

    async def cmd_stop(self):
        """Stop recording (mute device)"""
        if not self.client.connected:
            print("Not connected")
            return

        if await self.client.stop_recording():
            print(f"Recording stopped ({len(self.audio_frames)} frames)")
        else:
            print("Failed to stop recording")

    async def cmd_record(self, duration: int = 10):
        """Record for specified duration"""
        if not self.client.connected:
            print("Not connected")
            return

        print(f"Recording for {duration} seconds...")
        self.audio_frames.clear()

        await self.client.start_recording()

        for i in range(duration):
            await asyncio.sleep(1)
            print(f"\r  {i+1}/{duration}s - {len(self.audio_frames)} frames", end="", flush=True)

        await self.client.stop_recording()
        print(f"\nDone! Captured {len(self.audio_frames)} frames")

    async def cmd_save(self, filename: Optional[str] = None):
        """Save captured audio to file"""
        if not self.audio_frames:
            print("No audio data to save")
            return

        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"bee_recording_{timestamp}.opus"

        # Determine codec from client status
        codec = self.client.status.codec if self.client.status else CodecType.OPUS

        try:
            if codec == CodecType.OPUS and filename.endswith(('.opus', '.ogg')):
                from bee_audio import OggOpusWriter
                with OggOpusWriter(filename) as writer:
                    for frame in self.audio_frames:
                        writer.write_frame(frame)
            else:
                # Raw format
                with open(filename, 'wb') as f:
                    for frame in self.audio_frames:
                        f.write(frame)

            total_bytes = sum(len(f) for f in self.audio_frames)
            print(f"Saved {len(self.audio_frames)} frames ({total_bytes} bytes) to {filename}")

        except Exception as e:
            print(f"Error saving: {e}")

    async def cmd_poweroff(self):
        """Power off the device"""
        if not self.client.connected:
            print("Not connected")
            return

        confirm = input("Power off device? (y/n): ")
        if confirm.lower() == 'y':
            await self.client.power_off()
            print("Device powering off...")

    async def cmd_scan(self, timeout: float = 10.0):
        """Scan for nearby Bee devices"""
        print(f"Scanning for {timeout} seconds...")

        from bleak import BleakScanner

        devices = await BleakScanner.discover(timeout=timeout)

        bee_devices = []
        for device in devices:
            name = device.name or "Unknown"
            if "bee" in name.lower():
                bee_devices.append((device.address, name, device.rssi))
                continue

            # Check for advertised service
            uuids = device.metadata.get('uuids', []) or []
            for uuid in uuids:
                if "03d5d5c4" in str(uuid).lower() or "d5c4" in str(uuid).lower():
                    bee_devices.append((device.address, name, device.rssi))
                    break

        if bee_devices:
            print("\nFound Bee devices:")
            for addr, name, rssi in bee_devices:
                print(f"  {addr}  {name}  (RSSI: {rssi})")
        else:
            print("\nNo Bee devices found")
            print("Make sure device is in pairing mode (5x button press)")

    async def cmd_help(self):
        """Show help"""
        print("""
Bee Pioneer CLI Commands:
  connect [address]   - Connect to device (default: {})
  disconnect          - Disconnect from device
  status              - Show device status
  battery             - Show battery level
  firmware            - Show firmware version
  start               - Start recording (unmute)
  stop                - Stop recording (mute)
  record [seconds]    - Record for N seconds (default: 10)
  save [filename]     - Save recorded audio to file
  poweroff            - Power off device
  scan                - Scan for nearby Bee devices
  help                - Show this help
  quit/exit           - Exit program

Events from the device (button presses, state changes) are displayed
automatically when connected.
""".format(DEFAULT_DEVICE_ADDRESS))

    # -------------------------------------------------------------------------
    # Main Loop
    # -------------------------------------------------------------------------

    async def run(self, initial_address: Optional[str] = None):
        """Run the interactive CLI"""
        print("Bee Pioneer CLI")
        print("Type 'help' for commands, 'quit' to exit\n")

        # Auto-connect if address provided
        if initial_address:
            await self.cmd_connect(initial_address)

        while self._running:
            try:
                # Get input (non-blocking would be better but this works)
                line = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: input("bee> ")
                )

                line = line.strip()
                if not line:
                    continue

                # Parse command
                parts = line.split()
                cmd = parts[0].lower()
                args = parts[1:]

                # Execute command
                if cmd in ('quit', 'exit', 'q'):
                    self._running = False

                elif cmd == 'connect':
                    addr = args[0] if args else DEFAULT_DEVICE_ADDRESS
                    await self.cmd_connect(addr)

                elif cmd == 'disconnect':
                    await self.cmd_disconnect()

                elif cmd == 'status':
                    await self.cmd_status()

                elif cmd == 'battery':
                    await self.cmd_battery()

                elif cmd == 'firmware':
                    await self.cmd_firmware()

                elif cmd == 'start':
                    await self.cmd_start()

                elif cmd == 'stop':
                    await self.cmd_stop()

                elif cmd == 'record':
                    duration = int(args[0]) if args else 10
                    await self.cmd_record(duration)

                elif cmd == 'save':
                    filename = args[0] if args else None
                    await self.cmd_save(filename)

                elif cmd == 'poweroff':
                    await self.cmd_poweroff()

                elif cmd == 'scan':
                    timeout = float(args[0]) if args else 10.0
                    await self.cmd_scan(timeout)

                elif cmd == 'help':
                    await self.cmd_help()

                else:
                    print(f"Unknown command: {cmd}")
                    print("Type 'help' for available commands")

            except EOFError:
                self._running = False

            except KeyboardInterrupt:
                print("\nUse 'quit' to exit")

            except Exception as e:
                print(f"Error: {e}")
                logger.exception("Command error")

        # Cleanup
        if self.client.connected:
            await self.client.disconnect()

        print("Goodbye!")


# ============================================================================
# Main
# ============================================================================

async def main():
    import argparse

    parser = argparse.ArgumentParser(description="Bee Pioneer Interactive CLI")
    parser.add_argument("--address", "-a", default=None,
                        help="Device address to auto-connect")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable verbose logging")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    cli = BeeCLI()
    await cli.run(args.address)


if __name__ == "__main__":
    asyncio.run(main())
