# Guest microphone passthrough for Open Parsec for Linux

Patch for [`cottarts/Open-Parsec-for-Linux`](https://github.com/cottarts/Open-Parsec-for-Linux)
(v0.2.0) so a guest's microphone reaches the host as a local
PipeWire source. Tracked upstream as
[issue #3](https://github.com/cottarts/Open-Parsec-for-Linux/issues/3)
(the upstream repo distributes source only inside release tarballs,
so this is a patch, not a pull request).

## What it does

The daemon already decodes the guest microphone (`--accept-microphone`,
`lowlat::microphone::queue`) but only logged packet statistics.
This patch replaces the stats-only `report_microphone` with
`play_microphone`:

- Decoded samples (mono, s16le, 48 kHz, one packet per 20 ms) go over
  a Unix socket at `/run/lowlatd/microphone.sock` (chowned to
  `OPEN_PARSEC_OWNER_UID`, mode `0660`).
- A small session-side feeder (`feeder/parsec-mic-feeder.py`) reads
  the socket and plays it with `pw-cat` into the sink named by
  `--microphone-sink` (default `parsec-virtual-mic-sink`).
- Playback stays on the session side: the daemon remains a root
  process that only decodes. A packet that cannot be written before
  the next arrives is dropped, matching the queue's newest-wins rule.

`apps/control/control.py` now also writes `--accept-microphone
--microphone-sink parsec-virtual-mic-sink` into `LOWLATD_ARGS`, so
saving settings in the control panel no longer drops the feature.

## Apply and build

```bash
curl -LO https://github.com/cottarts/Open-Parsec-for-Linux/releases/download/v0.2.0/open-parsec-0.2.0-linux-x86_64.tar.gz
tar xzf open-parsec-0.2.0-linux-x86_64.tar.gz
cd open-parsec-0.2.0
curl -LO https://raw.githubusercontent.com/Tanju42/open-parsec-mic-passthrough/main/patches/mic-passthrough-0.2.0.patch
patch -p1 < mic-passthrough-0.2.0.patch
cargo check -p lowlatd   # passes
cargo build --release -p lowlatd
```

## Host setup

```bash
# virtual mic sink + source (see feeder/parsec-virtual-mic.service)
systemctl --user enable --now parsec-virtual-mic.service
# feeder: socket -> pw-cat -> sink (feeder/parsec-mic-feeder.py)
systemctl --user enable --now parsec-mic-feeder.service
```

## Test it yourself

1. Connect a Windows Parsec client to the host, enable the guest
   microphone, and speak.
2. Check the daemon log: `microphone from guest 1, packets=… peak=…`
   (peak should jump above a few hundred while speaking).
3. Check the raw socket (feeder stopped, guest speaking):

   ```python
   import socket, time
   s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
   s.settimeout(6); s.connect('/run/lowlatd/microphone.sock')
   total = 0; t0 = time.time()
   try:
       while time.time() - t0 < 6:
           d = s.recv(8192)
           if not d: break
           total += len(d)
   except socket.timeout: pass
   print(f"{total/6:.0f} B/s (expect ~96000 B/s)")
   ```

4. Check the PipeWire source end to end:

   ```bash
   timeout 5 pw-record --target input.parsec-virtual-mic test.wav
   # while speaking: RMS/peak must be well above the idle floor
   ```

## Notes

- Guest mic gain on Windows is often very low (decoded peaks ~60).
  The example feeder boosts samples x6 (clamped) host-side.
- If the sink goes stale (no driver, `pw-record` gets silence),
  `systemctl --user restart parsec-virtual-mic.service` reloads it.
