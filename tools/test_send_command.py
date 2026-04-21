"""Utility to send raw commands to a FlashForge Guider 2s for manual testing.

Usage:
  python tools/test_send_command.py 192.168.1.50 8899 "~M0"

This script is for manual testing from your machine on the local network.
"""
import asyncio
import sys

BUFFER_SIZE = 1024
TIMEOUT = 5


async def send_command(ip: str, port: int, payload: str) -> bool:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=TIMEOUT)
    except Exception as e:
        print(f"Connection failed: {e}")
        return False
    try:
        msg = f"{payload}\r\n"
        writer.write(msg.encode())
        await writer.drain()
        resp = await reader.read(BUFFER_SIZE)
        print("Response:", resp.decode(errors='ignore'))
        return True
    except Exception as e:
        print(f"Send failed: {e}")
        return False
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


def main():
    if len(sys.argv) < 4:
        print("Usage: python tools/test_send_command.py <ip> <port> <command>")
        sys.exit(2)
    ip = sys.argv[1]
    port = int(sys.argv[2])
    cmd = sys.argv[3]
    ok = asyncio.run(send_command(ip, port, cmd))
    print("Sent:" , cmd, "OK:" , ok)


if __name__ == '__main__':
    main()
