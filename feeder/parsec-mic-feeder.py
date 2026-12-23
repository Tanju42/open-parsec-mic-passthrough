#!/usr/bin/env python3
"""Feed the Parsec guest microphone (Unix socket, raw s16le 48k mono)
into the parsec-virtual-mic-sink via pw-cat. Reconnects forever."""
import socket
import subprocess
import sys
import time

SOCK = "/run/lowlatd/microphone.sock"
SINK = "parsec-virtual-mic-sink"
# Windows guests send mic at very low gain (decoded peaks ~60). Boost
# host-side so the VAD sees speech regardless of the guest setting.
GAIN = 6.0


def boost(data):
    """Multiply raw s16le samples by GAIN, clamped to int16 range."""
    import array
    a = array.array("h")
    a.frombytes(data[: len(data) // 2 * 2])
    for i, v in enumerate(a):
        a[i] = max(-32768, min(32767, int(v * GAIN)))
    return a.tobytes()


def pump():
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.connect(SOCK)
    proc = subprocess.Popen(
        ["pw-cat", "-p", "--target", SINK, "--rate", "48000",
         "--channels", "1", "--format", "s16", "-"],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)
    try:
        while True:
            data = sock.recv(8192)
            if not data:
                return
            proc.stdin.write(boost(data))
            proc.stdin.flush()
    except (BrokenPipeError, ConnectionError, OSError):
        return
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        proc.wait(timeout=5)


def main():
    while True:
        try:
            pump()
        except (FileNotFoundError, ConnectionRefusedError, OSError) as e:
            print(f"parsec-mic-feeder: waiting for daemon socket ({e})", flush=True)
        time.sleep(2)


if __name__ == "__main__":
    sys.exit(main())
