# Deploying Sector Seven on the store server

How to run the system on the store's own computer and publish it on
`sectorseven.mx`. One machine runs everything (database, API, site); the
store's devices use it on the local network, and customers reach the same site
through a Cloudflare Tunnel.

```
 Customers (internet) ──► sectorseven.mx ──► Cloudflare ──► tunnel ─┐
                                                                    ▼
 Store devices (POS, kiosk) ──► http://<server-ip> ─────────► nginx :80 ──► API :8000 ──► SQLite
                                                              (frontend)     (backend)     (data volume)
```

- The POS keeps working when the internet is down: store devices talk to the
  server directly, never through Cloudflare.
- Access is gated by login and role, not by network (D8). Staff and the owner
  can use the staff area from anywhere; the API refuses staff actions without a
  staff login.
- Nothing is published on the router: the tunnel is an outgoing connection.

Which section you need:

| Situation | Follow |
|---|---|
| Demo on a laptop or a spare PC (`demo.sectorseven.mx`) | [Demo on a laptop](#demo-on-a-laptop), then sections 2–5 with the changes listed there |
| The store server (first install) | Sections 1–8 and the checklist at the end |
| Moving to a new machine (laptop → store server, or replacing the server) | [10. Moving to a new server](#10-moving-to-a-new-server) |

Home Assistant OS can't run this: it only runs Home Assistant add-ons, not
Docker Compose projects. Use a laptop, a spare PC, or a Linux VM on another machine.

## Demo on a laptop

For showing the system before the store server exists. Same steps as the store
server, with these differences:

- **Docker:** on Linux, install Docker Engine as in section 1. On Windows or
  macOS, install Docker Desktop (it includes Compose) and run the commands in
  a terminal (on Windows, in WSL 2 / Ubuntu so the `deploy/*.sh` scripts work).
- **Keep it awake:** turn off sleep while it's plugged in, or the site goes down
  when the lid closes. The demo is only up while the laptop is on.
- **Its own address and tunnel:** create a second tunnel named `sector-seven-demo`
  (section 5) with the public hostname `demo` · `sectorseven.mx` → `HTTP` →
  `frontend:80`, and set `TCG_PUBLIC_BASE_URL=https://demo.sectorseven.mx`.
  Leave the root domain for the store server. Section 4 (moving DNS to
  Cloudflare) is needed once even for the demo; check the email records there.
- **No real email unless you need it:** keep `TCG_EMAIL_BACKEND=file`; emails
  are written to `data/outbox/` inside the container
  (`docker compose exec backend ls data/outbox`). Set-password links can be
  printed instead with `app.cli create-owner --password`.
- **Production settings anyway:** `TCG_ENV=production` and a generated
  `TCG_SECRET_KEY`. The demo is on the internet like the real site.
- **Test data only:** don't load real customers on the laptop. Products,
  prices and events are fine; they move to the store server with section 10
  if you want to keep them.
- **No backup disk:** skip section 8. The dashboard will warn that there's no
  backup; take a copy now and then with `docker compose exec backend python -m scripts.backup_db`.
- Skip section 7 unless the laptop runs Linux with systemd; start it with
  `docker compose --profile tunnel up -d` when you need it.

## 1. The server

- A small always-on PC or mini-PC with Linux (Ubuntu 24.04 LTS or Debian 12), 8 GB RAM, an SSD for the system and the
  dedicated SATA disk for backups (E6).
- A fixed local IP (reserve it in the router's DHCP settings), so devices can bookmark `http://<server-ip>`.
- Docker Engine with the Compose plugin:
  ```bash
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker $USER   # log out and back in
  ```

## 2. Get the code and configure it

```bash
git clone https://github.com/KassabNova/DataVault.git tcg-store
cd tcg-store
deploy/setup.sh            # asks for everything below, writes both .env files, starts the store (sections 2, 3 and 10)
```

`deploy/setup.sh` is the easy path: it checks Docker, asks for the mode, public address, email, disks and tunnel
token, writes `backend/.env` and `./.env` (`chmod 600`, old ones kept as `.env.bak-<time>`), builds and starts the
containers, and then either restores a data bundle (section 10) or creates the owner, turns on the games and
downloads the catalogs. `deploy/setup.sh --env-only` only writes the files. To do it by hand instead:

```bash
cp backend/.env.example backend/.env && cp .env.example .env
chmod 600 backend/.env .env
```

`backend/.env.example` and `.env.example` show every variable with an example value. Only secrets and
machine-specific paths live there; everything else (prices, markups, store info, texts) is in the database,
under Configuración, and travels in the data bundle.

Edit `backend/.env`:

| Variable | Production value | Why |
|---|---|---|
| `TCG_ENV` | `production` | The app refuses to start without a real secret key |
| `TCG_SECRET_KEY` | output of `openssl rand -hex 32` | Signs sessions. Changing it logs everybody out |
| `TCG_PUBLIC_BASE_URL` | `https://sectorseven.mx` | Links in emails (set password, welcome) |
| `TCG_EMAIL_BACKEND` | `brevo` | Send real email |
| `TCG_BREVO_API_KEY` | a Brevo API key (`xkeysib-…`) | Create a new one for production; don't reuse the one used in development |
| `TCG_EMAIL_FROM` | `SectorSeven <ckassabandre@gmail.com>` | Must be a verified sender in Brevo (see step 6 to use `hola@sectorseven.mx`) |
| `TCG_CORS_ORIGINS` | leave the default | The site and API share one host; this only matters for the Vite dev server |

`backend/.env` never goes into git or into the Docker image; Compose passes it
to the container at start (`env_file`). `TCG_TRUSTED_PROXIES` is set in
`docker-compose.yml` so the API reads the visitor's IP from nginx; don't
change it unless the network layout changes.

## 3. Start it and create the owner

```bash
docker compose up -d --build
docker compose logs -f backend      # wait for "Uvicorn running", Ctrl-C to stop following
docker compose exec backend python -m app.cli create-owner --name "Carlos Kassab" --email ckassabandre@gmail.com --password
```

On a store device, open `http://<server-ip>` → **Entrar** with that email.
Add employees under **Usuarios**; each gets an email to set a password.

First data load (once; afterwards the scheduled jobs keep it current):

```bash
docker compose exec backend python -m scripts.tcgcsv_sync --game riftbound
```

Other games are enabled from **Configuración → Juegos**.

Rules for this deployment:

- **One API process.** The scheduler, the login rate limiter and the scanner
  state live in that process. The Dockerfile pins `--workers 1`; don't scale
  the backend service.
- **The API port (8000) is bound to `127.0.0.1`.** Devices and the tunnel go
  through nginx on port 80. Don't publish 8000 on the network.
- Migrations run automatically on start, after a database backup in
  `data/backups/`.

## 4. Domain: move DNS from Squarespace to Cloudflare

The domain stays registered at Squarespace; only its DNS moves (a free
Cloudflare Tunnel needs Cloudflare to run the domain's DNS).

1. Create a free Cloudflare account → **Add a domain** → `sectorseven.mx` → Free plan.
2. Cloudflare imports the current DNS records. **Compare them with Squarespace's**
   (Domains → `sectorseven.mx` → DNS): anything for email (MX, SPF/DKIM TXT),
   Google Workspace or an existing Squarespace site must be in Cloudflare too.
   Delete Cloudflare's copies of any record that points the root (`@`) or
   `www` at Squarespace if the store server will serve the site.
3. In Squarespace: Domains → `sectorseven.mx` → DNS → **Nameservers** → use
   custom nameservers → enter the two Cloudflare gives you.
4. Wait until Cloudflare shows the domain as **Active** (minutes to a few hours).

From now on every DNS change (Brevo verification, subdomains) is made in
Cloudflare, not Squarespace.

## 5. Cloudflare Tunnel

1. Cloudflare dashboard → **Zero Trust** → **Networks → Tunnels** → **Create a tunnel** →
   type **Cloudflared** → name `sector-seven`.
2. Choose **Docker** and copy the token from the command it shows (the long
   string after `--token`).
3. Put it in the project root `.env` (next to `docker-compose.yml`, git-ignored):
   ```bash
   echo "TUNNEL_TOKEN=<token>" > .env && chmod 600 .env
   ```
4. In the tunnel's **Public hostnames** tab add:
   | Subdomain | Domain | Service |
   |---|---|---|
   | *(empty)* | `sectorseven.mx` | `HTTP` → `frontend:80` |
   | `www` | `sectorseven.mx` | `HTTP` → `frontend:80` |
5. Start the tunnel with the rest of the stack:
   ```bash
   docker compose --profile tunnel up -d
   ```
6. Check from a phone on mobile data: `https://sectorseven.mx` shows the shop;
   `https://sectorseven.mx/tienda` asks for a login.

Cloudflare provides HTTPS. The session cookie is marked `Secure` whenever the
visit arrived over HTTPS (Cloudflare tells the app with `X-Forwarded-Proto`),
and not on `http://<server-ip>`, so store devices keep logging in on the local
network when the internet is down.

## 6. Email from your own domain (optional, recommended)

To send from `hola@sectorseven.mx` instead of a Gmail address:

1. Brevo → **Senders, domains & dedicated IPs** → **Domains** → add `sectorseven.mx`.
2. Brevo shows DNS records (a TXT code, DKIM and DMARC). Add them in **Cloudflare DNS**
   with proxy **off** (grey cloud).
3. After Brevo marks the domain authenticated, add the sender `hola@sectorseven.mx`
   and set `TCG_EMAIL_FROM=Sector Seven <hola@sectorseven.mx>` in `backend/.env`,
   then `docker compose up -d`.

## 7. Start at boot and updating

### Start at boot (once)

```bash
sudo deploy/install-service.sh
systemctl status tcg-store          # active (running)
journalctl -u tcg-store -f          # stack logs; also: docker compose logs -f backend
```

The `tcg-store` service runs `docker compose up` when the server boots and
restarts it if it stops. To run the Cloudflare Tunnel with it, add
`COMPOSE_PROFILES=tunnel` to `./.env` (next to `docker-compose.yml`).
Remove the service with `sudo deploy/install-service.sh --remove`.

Test it once: `sudo reboot`, then open the site from a phone on mobile data.

### Updating

```bash
deploy/update.sh
```

It refuses to run with uncommitted local changes, then:

1. backs up the database (`data/backups/store-manual-*.db`) and notes its schema revision;
2. remembers the running images;
3. `git pull --ff-only`, builds, restarts (migrations run on start);
4. waits up to 2 minutes for `/health` to answer with the new commit.

If any step fails it puts the previous images back, and if the update had
already changed the database schema it restores the backup from step 1
(anything sold in those minutes is lost, so update outside store hours). It
prints what it did. `deploy/update.sh --check` only checks the running site;
`--no-pull` rebuilds the current checkout.

`/health` answers 200 with `{"status":"ok","version":"<commit>"}` only when the
database responds; Docker also marks the backend unhealthy when it doesn't.

## 8. Backups

Every night at 04:00 (Mexico City) the `nightly_backup` job copies the
database to the backup disk, checks it with `PRAGMA integrity_check`, and
compresses it. It also copies new TCGCSV archive files (and, with E7, image
originals). It never deletes files from the backup except old database copies:
it keeps 14 daily, 8 weekly and 12 monthly (Configuración → Respaldos).

### Set up the backup disk (once)

Use the second SATA disk, not a folder on the main disk. Replace `sdb` with
your disk (`lsblk` shows it). This erases the disk.

```bash
sudo mkfs.ext4 -L tcg-backup /dev/sdb1
sudo mkdir -p /mnt/backup
sudo blkid /dev/sdb1                      # copy the UUID
echo 'UUID=<uuid> /mnt/backup ext4 defaults,nofail 0 2' | sudo tee -a /etc/fstab
sudo mount -a && mountpoint /mnt/backup   # must print "is a mountpoint"
sudo touch /mnt/backup/.tcg-backup-disk   # marker: "this is the backup disk"
```

Then in the repo's `.env` (next to `docker-compose.yml`):

```
TCG_BACKUP_HOST_DIR=/mnt/backup
```

and `docker compose up -d`. Run it once by hand from **Configuración → Tareas
programadas → Respaldo nocturno → Ejecutar** and check that
`/mnt/backup/LAST_BACKUP.json` says `"status": "ok"`.

The job refuses to write when the marker is missing (disk not mounted) or the
folder is on the same disk as the data, and the dashboard shows an alert. It
also alerts when there's been no good backup for 36 hours.

Optional off-site copy: install `rclone` in the backend image, configure a
remote, and set `TCG_RCLONE_REMOTE=<remote>:<path>`. Off by default.

### Restore

```bash
docker compose stop backend
docker compose run --rm backend python -m scripts.restore_db --list
docker compose run --rm backend python -m scripts.restore_db store-20261229.db.gz --yes
docker compose start backend
```

The restore checks the backup first, saves the current database to
`data/backups/store-pre-restore-*.db`, replaces it and runs the migrations.

A manual copy at any time (safe while the app runs):

```bash
docker compose exec backend python -m scripts.backup_db
```

## Scanner

The fi-8170 setup (Samba share of `scans/`, PaperStream profile) is in [SCANNER.md](SCANNER.md).

## 9. Recovering access

- Owner forgot the password: `docker compose exec backend python -m app.cli reset-staff-password --email <email>`
  prints a one-time link (or add `--password` to set it directly).
- Too many failed logins: the limit (5 failures per IP or per email in 15 minutes)
  clears by itself; restarting the backend also clears it.
- Rotating `TCG_SECRET_KEY` logs everyone out; do it if you think a session was stolen.

## 10. Moving to a new server

Two ways. **A bundle** (recommended) keeps everything: sales, customers, stock, settings, the price history and the
price archive. **From scratch** gives an empty store that downloads the catalogs again; use it only for a new test
machine.

### A. Move with a bundle

The bundle holds what can't be downloaded again: `store.db` and `history.db` (checked copies, made while the app
runs), the TCGCSV day archive (the only raw price history, since TCGCSV removed its own), the daily Scryfall price
files, product and Taller photos, set icons and the scanner calibration samples. It leaves out `data/backups`, scans
in progress, the Scryfall bulk file and the image variants (all rebuilt or re-downloaded). Measured 2027-01-01:
~1.3 GB without images.

On the **old** machine, in the repo folder:

```bash
docker compose exec backend python -m scripts.export_data          # add --with-images to carry the E7 images too
docker compose cp backend:/app/data/exports/. ./exports/           # tcg-data-<time>.tar now in ./exports
```

For the last move before switching, run it outside store hours and stop selling on the old machine afterwards:
anything sold after the export is not in the bundle. Without `--with-images` the new machine downloads the images
again (section 11, ~1½ days); with it the bundle is ~30 GB larger.

Copy the `.tar`, `backend/.env` and `.env` (tunnel token, backup folder) to the new machine (USB disk or `scp`).
The `.env` files hold secrets: delete the copies afterwards.

On the **new** machine:

1. Sections 1–2: Docker, `git clone`, then put the copied `backend/.env` and `.env` in place (`chmod 600` both).
   Change `TCG_PUBLIC_BASE_URL` if the address changes. Keeping the same `TCG_SECRET_KEY` keeps everyone logged in.
   Set `TCG_IMAGES_HOST_DIR` now if the images go on another disk.
2. Put the data in before the first start:
   ```bash
   docker compose build
   docker compose run --rm --no-deps -v "$PWD/exports":/in backend python -m scripts.import_data /in/tcg-data-<time>.tar
   # or simply: deploy/setup.sh → option 1 (asks for the .tar)
   docker compose up -d                            # migrations run on start, after a backup
   ```
   `import_data` refuses to overwrite an existing `store.db` (`--force` replaces it and keeps the old one as
   `store.db.before-import`) and checks both databases against the bundle's checksums.
3. Stop the old machine (`docker compose down`) **before** starting the tunnel on the new one.
4. Tunnel: the same token works (`docker compose --profile tunnel up -d`).
5. Section 7 (start at boot) and section 8 (backup disk), then in **Configuración → Tareas programadas** run
   `scryfall_sync` and `tcgcsv_sync` once to bring prices up to today, and `image_variants` if you carried images.
   Then the checklist below.

An export is also a good extra copy to keep somewhere else (it's one file). The nightly backup stays the way to
recover on the same machine (`restore_db`).

### B. Start from scratch (empty store)

`deploy/setup.sh`, option 2, does all of this (owner account, games, first downloads). By hand: sections 1–3, then
in **Configuración → Juegos** turn on the games, and in **Tareas programadas** run, in order (from a shell:
`docker compose exec backend python -m app.cli run-job <job> [--params '{"force": true, "window_seconds": 0}']`;
`window_seconds: 0` skips the normal 60-minute pacing of TCGCSV requests for the first load):

| Job | What it does | Time |
|---|---|---|
| `scryfall_sync` | Magic catalog, set symbols and prices (~110k cards) | ~5 min |
| `tcgcsv_sync` (with `force`) | every other game's catalog, sealed and prices; MTG sealed and secondary prices | ~15 min |
| `menu_newest_sets` | the TCG menu's newest sets | seconds |
| `image_mirror_plan` | plans the image download (only on the store server, section 11) | ~1 min |

Price history starts on that day: the TCGCSV day archive and the Scryfall files only exist on the old machine.
If you have them, copy `data/tcgcsv/archive` over and run `price_history_backfill` (it replays the TCGCSV days; the Scryfall files are kept for a future replay but aren't read yet).

## 11. Card images (local copy)

The store keeps its own copy of every card and product image (E7), so the site doesn't depend on Scryfall or
TCGplayer to show them. Only on the store server, never on a development machine.

**Size and time** (measured on 200 images per source, 2027-01-01):

| What | Images | Kept on disk | Download |
|---|---|---|---|
| Magic from Scryfall (kept as WebP 90, D14) | ~110,000 | ~13.5 GB | ~100 GB, about 6 h |
| Other games' cards and all sealed, from TCGplayer | ~109,000 | ~7 GB | about 15 h at 2/s |
| TCGplayer backup copy of each Magic card (optional) | ~103,000 | ~7 GB | about 14 h more |
| Web sizes (made locally, primary images only) | ~220,000 | ~13 GB | none |
| **Total** | | **~40 GB** (~33 GB without the backup copy) | **about 1½ days**; the hosts download in parallel, TCGplayer is the long one |

1. Put the images on the large disk: in `./.env` set `TCG_IMAGES_HOST_DIR=/mnt/datos/images` (a folder on a disk
   with at least 60 GB free) and run `docker compose up -d`. Without it they go to `./images` next to the code.
   The database stays where it is.
2. In **Configuración → Imágenes (espejo local)**:
   - **Horas de descarga:** set the hours the store is closed (e.g. `22-10`, store time) so the download doesn't
     slow the store's internet while it's open. At 5 MB/s it uses about 40 Mbps.
   - **Copia de respaldo de TCGplayer para Magic:** on by default. It is only a backup (the site shows Scryfall's
     image) and adds ~7 GB and ~14 h. Turn it off if you don't want it; it can be turned on later.
   - **Correo de contacto en las descargas:** the address Scryfall and TCGplayer see in each request.
   - Then turn on **Descargar imágenes al servidor**.
3. **Sistema → Imágenes** shows progress per source, time left, disk use and errors, with Pausar / Reanudar /
   Reintentar errores. Games go in the order of **Orden de descarga por juego** (Riftbound first, then Magic).
4. When it finishes, run **image_mirror_verify** once (Tareas programadas): it re-hashes every file and writes a
   manifest. Note the time, size and failures per source in E7 task 9.

Downloads stop by themselves when free space drops below **Espacio libre mínimo** (20 GB by default) and the
Dashboard shows an alert. A changed image is saved as a new file; Scryfall images are re-encoded once as WebP 90
when downloaded (D14) and checked against that WebP's own hash. The nightly backup copies new originals to the
backup disk by itself (item «Imágenes originales»; allow ~30 GB there). The `variants/` folder is not backed up:
it can be deleted at any time and rebuilt with the `image_variants` task.

## Checklist before opening to the public

State checked on the development server on 2027-01-01. Open items after opening are in [NEXT.md](NEXT.md).

### Server and `backend/.env`
- [ ] `TCG_ENV=production` (was `development`)
- [ ] A generated `TCG_SECRET_KEY` (the app refuses to start in production without it)
- [ ] `TCG_PUBLIC_BASE_URL=https://sectorseven.mx` (was `http://localhost:8080`; email links, sitemap and SEO use it)
- [ ] New Brevo API key (not the development one); sender verified on the domain
- [ ] DNS pointed and the Cloudflare Tunnel running (sections 5–6)
- [ ] Start at boot: `deploy/install-service.sh` (section 7)
- [ ] Backup disk mounted at the backup folder with its `.tcg-backup-disk` marker; a manual run of the nightly backup says ok (section 8). On Sundays it also copies `history.db` (keeps 8)
- [ ] Images: `TCG_IMAGES_HOST_DIR` on a disk with ≥ 60 GB free, then **Descargar imágenes al servidor** on (section 11, ~1½ days); run `image_mirror_verify` when it finishes

### Store settings and content (Configuración)
- [x] Store address and phone (Tienda online · Visítanos)
- [ ] Confirm the exchange rate (19.80 on 2027-01-01): every suggested price depends on it
- [ ] Review the Magic pricing markup (×1.01; Card Kingdom-like prices are about ×1.10)
- [ ] Review the privacy notice, terms and layaway (apartados) texts: they are defaults
- [ ] Private-event prices (empty)
- [ ] Ludoteca included drink product (not set)
- [ ] BoardGameGeek token (not set)
- [ ] Wizards store id: only once the store is in WPN (never another store's id)
- [ ] Condition guide (E15): review the texts, add photos when possible

### Remove test data
- [ ] The demo year: `docker compose exec backend python -m scripts.demo_data purge --yes` (see NEXT.md)
- [ ] The test «Buscamos» posting (Sheoldred DMU #107 at precio completo), live on /vende
- [ ] Test stock: Sheoldred SKUs `CA-MTG-000001…5`, `CA-RB-000001` and the sealed SKUs that aren't real
- [ ] Stock alerts of the test customer (ckassabandre@hotmail.com), the cancelled online quote #1, and that customer if it isn't a real account

### Before opening the doors
- [ ] Phone on mobile data: shop loads, `/tienda` asks for login, login and logout work
- [ ] One online reservation end to end: reserve, pick up and pay in Caja
- [ ] One counter purchase in Compras, paid in cash and once in store credit
- [ ] Print a shelf label and scan its code (`CA-…`, `SE-…`) in Caja
- [ ] Optional: `VACUUM` the main database with the store closed if it grew a lot (it took 22 s for 823 → 602 MB)
