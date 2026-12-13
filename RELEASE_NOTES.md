# v0.3.4 — experimental / release candidate

Changes compared with v0.3.3:
- Auto-update raster preview after editing X/Y, including decimal comma.
- Four arrow controls move **one raster pixel**, with displayed effective displacement in pixels and mm.
- Save calibration or restore verified reference **X +0.50 / Y +0.10 mm**.
- Search for D110 BLE devices on demand; select from a read-only list. No hard-coded device identifier, and addresses are not persisted.
- Retain **2 ms raster delay**, 20-byte maximum write chunks, 320×96 raster, existing editor, PNG import, local history and per-label confirmation.
- Isolated local storage directory; demo labels are generated locally rather than distributing original private artwork.
- Computational tests use simulated scanner and BLE protocol client. No test sends real Bluetooth data.

Compatibility scope: identity D110 / firmware V1.0.4. Operator must test actual label positioning and visual quality.

Known limits: Windows GUI requires Tkinter and functional BLE; no hardware homologation of v0.3.4; library licenses verified separately, application code license pending; historical private catalog not published.
