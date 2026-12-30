# Scanner: fi-8170 with PaperStream Capture

How the counter PC scans cards so the server picks them up (E5). The design and the reasons are in
`.kiro/specs/e5-scanning-and-stacks/SCANNING-WORKFLOW.md`.

```
fi-8170 ──USB── Windows PC (PaperStream Capture, profile «Cartas»)
                     │ saves JPEGs into \\<server-ip>\scans
                     ▼
               store server: ./scans  →  container data/scans/incoming  →  open batch
```

## 1. Shared folder on the server (once)

The repo's `scans/` folder is mounted into the backend as `data/scans/incoming` (`docker-compose.yml`).
Share it on the store network with Samba (Ubuntu/Debian):

```bash
sudo apt install samba
sudo useradd -M -s /usr/sbin/nologin escaner && sudo smbpasswd -a escaner     # choose a password
sudo chown escaner ~/tcg-store/scans
sudo tee -a /etc/samba/smb.conf >/dev/null <<CONF

[scans]
   path = /home/<you>/tcg-store/scans
   valid users = escaner
   read only = no
   browseable = no
   hosts allow = 192.168. 127.
CONF
sudo systemctl restart smbd
```

- `hosts allow` keeps it to the store network; change it if the store uses `10.x`.
  Never forward port 445 on the router.
- On the Windows PC: File Explorer → `\\<server-ip>\scans` → sign in as `escaner`, tick
  «Recordar mis credenciales». Optionally map it as drive `S:`.
- Test: copy any `.jpg` into the share; with no batch open it moves to `data/scans/unassigned/`
  within a couple of seconds (Escanear shows the count).

## 2. PaperStream Capture profile «Cartas»

Create a new profile (copy the default color one) and set the following. Menu names vary a little
between PaperStream versions; the setting is what matters.

| Setting | Value |
|---|---|
| Image mode | Color (24-bit) |
| Resolution | **300 dpi** |
| Paper size | **Automatic page size detection** (crops to the card) with **deskew** on |
| Scan side | **Front only** (simplex) |
| Feeding | Cards **face down, top edge first** (the edge with the card's name goes in first) |
| Multifeed detection | **Overlap (ultrasonic)**, action: stop and ask |
| Blank page skip | Off |
| Image processing | Leave defaults (no sharpening, no colour dropout) |
| File format | **JPEG**, quality ~85 (compression "medium") |
| Destination | **Save to folder** `\\<server-ip>\scans` (or `S:\`) |
| File name | Prefix `scan_` + counter (`scan_0001.jpg`, …); "overwrite" off |
| After scanning | Don't open a viewer; don't ask for a file name |

Check with one card: the file in the share should be about 745×1040 px and 150–300 KB. If it's
A4-sized (2480×3508), automatic size detection is off; the server still finds the card, but more slowly.

## 3. Daily use

1. Sort the pile: **one game, one condition, one language** per pile (penny-sleeved is fine;
   no toploaders or thick sleeves).
2. In the app, **Escanear → Nuevo lote**: game, condition, language, how many cards (optional).
3. Feed the pile with the «Cartas» profile. Each card appears in the batch within ~1 s.
4. If PaperStream stops for a double feed, take both cards out, put them back at the top of the
   remaining pile, and continue.
5. Review and commit in the app (task 11).

## 4. Pending: calibration, once the scanner is set up

> **Status 2026-12-30:** the tools are built; the scans aren't. Recognition was tuned on only 15 test
> scans (all correct, but too few to trust). Do this once sections 1–2 work on the real hardware.

Checklist:

1. [ ] **First test pile (~20 cards)** of one game with the «Cartas» profile. Check: files arrive in the
   batch, crop is ~745×1040, no false double-feed stops. Note how long it took.
2. [ ] **Calibration piles, about 200 cards per game** (Riftbound, MTG, Pokémon). Mix in: foils,
   reprints and promos, MTG tokens and pre-2015 frames, **Spanish and Japanese** cards, and
   **penny-sleeved** cards. Pokémon has never been tested.
3. [ ] **Review each pile carefully**, then on **Confirmar al inventario** tick **«Guardar todas para
   calibración»**. (Single cards: «Guardar para calibración» or key `e` in the review panel.)
   Progress shows in the «Calibración» card on Escanear lotes (x / 200 per game).
4. [ ] **Check the labels:** «Calibración → Ver y corregir» shows every saved scan with its card;
   **Quitar** anything wrong. A wrong label makes the thresholds worse.
5. [ ] **Measure** on the server:
   ```bash
   docker compose exec backend python -m scripts.eval_code_reader - db
   ```
   Per game it prints how many codes were read, how many found the right card, and the time per card.
   Lines marked `XX` / `AMB` are the cards to look at.
6. [ ] **Ask for the threshold update** (send the eval output): `recognition_image_min` (0.56) and
   `recognition_image_margin` (0.08) in Configuración → Ubicaciones get set so accepted cards are
   ≥ 99.5 % correct, and the image check is recalibrated (E5 task 1, `SCANNING-WORKFLOW.md`).
7. [ ] **Card backs:** save one scanned back per game as `data/recognition/backs/<game>.jpg` (section 5).

Things to write down while doing it: false multifeed stops on penny sleeves, glare on the code strip,
roller marks, cards per minute.

Scans from elsewhere (already labeled) can be imported instead:
`python -m scripts.import_calibration <folder> <folder>/labels.json`, where labels.json maps each file
to `[game_id, card_id]`, like `backend/tests/fixtures/scans/labels.json`.

## 5. Card backs (optional)

If a card ever goes in face up, the system recognizes it as a back when it has a reference: scan one
back of each game with the profile and save it as `data/recognition/backs/<game>.jpg` on the server
(`mtg.jpg`, `riftbound.jpg`, `pokemon.jpg`). Without it, a back simply shows "no code found".
