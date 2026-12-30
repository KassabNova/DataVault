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

## 4. Calibration scans (for task 1)

To measure and tune recognition we need about **200 cards per game** (MTG, Riftbound, Pokémon)
scanned with this profile, including foils, reprints, tokens, old MTG frames, **Spanish and Japanese**
cards and **penny-sleeved** cards. Scan them into a batch as usual; the review screen's
"etiquetar" button will save the correct card for each.

Things to note while doing it: does ultrasonic multifeed trigger falsely on penny sleeves? Do sleeves
add glare on the code strip? Do the rollers leave marks?

## 5. Card backs (optional)

If a card ever goes in face up, the system recognizes it as a back when it has a reference: scan one
back of each game with the profile and save it as `data/recognition/backs/<game>.jpg` on the server
(`mtg.jpg`, `riftbound.jpg`, `pokemon.jpg`). Without it, a back simply shows "no code found".
