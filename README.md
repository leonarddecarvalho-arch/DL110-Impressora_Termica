# DL110 / D110 — Label Studio

[Português](README.pt-BR.md) · [English](README.md)

Desktop label editor and Bluetooth Low Energy (BLE) transport for compatible D110 thermal label printers.

**Status:** v0.3.4 release candidate, pending CI and physical verification. No printer commands are sent unless the operator explicitly selects a device, builds a batch, and approves printing. No automatic retries.

Features: live calibrated preview, one-pixel directional adjustment, effective pixel/mm offset, persistent local calibration, BLE discovery/selection, PNG import, label editor, multi-item queue (max 20), per-label operator confirmation and local history.

**Device profile:** 40 × 15 mm media, printable raster 320 × 96 at 203 dpi, BLE raster pacing 2 ms and chunks of up to 20 bytes. Device compatibility beyond D110 firmware V1.0.4 is **not** physically approved. Test one label before batches.

## Install and run
Python 3.10+ with Tkinter. On Windows:

```powershell
py -m pip install -r requirements.txt
py GF_MAC_Label_Studio_v034.py
```

Choose **Search D110**, select the printer from the list, adjust X and Y, preview, add items to queue, and explicitly confirm each print. Calibrated defaults: X +0.50 mm, Y +0.10 mm. Positive Y moves artwork down in the preview. One raster pixel is ~0.1251 mm. Due to raster quantization, small numerical adjustments may have no visible effect until crossing a pixel boundary.

A generic sample catalog is generated locally on first start, with user's own PNG artwork added via Import PNG. Private project artwork and printer identifiers are not included. App history/settings reside in the local OS profile and must never be committed.

**Disclaimer:** This is an experimental, independently developed tool, unaffiliated with AiYin / manufacturer. BLE protocol evidence drew on public research on Fichero/D11s; this is not a claim of D110 protocol interoperability across firmware. Hardware output must be checked by the operator.

See [CREDITS.md](CREDITS.md) and [README.pt-BR.md](README.pt-BR.md). Source and binary release hashes are independently generated in CI; physical homologation pending.
