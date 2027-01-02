#!/usr/bin/env bash
# Sector Seven · set up a store server step by step. Asks for what it needs, writes ./.env and backend/.env,
# builds and starts the containers, then either restores a data bundle (scripts.export_data) or starts an empty
# store and downloads the catalogs. Safe to run again: existing .env files are kept as .env.bak-<time>.
#
#   deploy/setup.sh                 interactive
#   deploy/setup.sh --env-only      only write the .env files (nothing is started)
#
# Follows docs/DEPLOYMENT.md sections 1–3 and 10. It never opens router ports and never pushes anything.
set -euo pipefail
cd "$(dirname "$0")/.."

ENV_ONLY=0
LOCAL_URL="${SETUP_LOCAL_URL:-http://localhost}"   # where this machine answers (tests use another port)
[[ "${1:-}" == "--env-only" ]] && ENV_ONLY=1

bold() { printf '\n\033[1m%s\033[0m\n' "$*"; }
info() { printf '  %s\n' "$*"; }
fail() { printf '\n\033[31mError:\033[0m %s\n' "$*" >&2; exit 1; }
ask() {            # ask VAR "question" "default"
  local __v="$1" q="$2" d="${3:-}" a
  if [[ -n "$d" ]]; then read -r -p "  $q [$d]: " a || true; else read -r -p "  $q: " a || true; fi
  printf -v "$__v" '%s' "${a:-$d}"
}
ask_secret() {
  local __v="$1" q="$2" a
  read -r -s -p "  $q: " a || true; echo
  printf -v "$__v" '%s' "$a"
}
yes_no() {         # yes_no "question" y|n  → 0 for yes
  local a d="$2"
  read -r -p "  $1 [$( [[ $d == y ]] && echo S/n || echo s/N )]: " a || true
  a="${a:-$d}"; [[ "$a" =~ ^[sSyY] ]]
}
current() {        # current FILE KEY → value already in that file, if any
  [[ -f "$1" ]] && grep -E "^$2=" "$1" | tail -1 | cut -d= -f2- || true
}

bold "1. Revisar la máquina"
command -v docker >/dev/null || fail "Docker no está instalado (docs/DEPLOYMENT.md §1)."
docker compose version >/dev/null 2>&1 || fail "Falta 'docker compose' (plugin de Compose)."
command -v openssl >/dev/null || fail "Falta openssl (para generar la clave secreta)."
info "Docker: $(docker --version | cut -d, -f1)"
info "Espacio libre aquí: $(df -h . | awk 'NR==2{print $4}')"

bold "2. Modo"
info "production = la tienda real o un demo público; development = pruebas locales (sin correos reales)."
ask MODE "Modo (production/development)" "$(current backend/.env TCG_ENV || true)"
MODE="${MODE:-production}"
[[ "$MODE" == production || "$MODE" == development ]] || fail "Modo inválido: $MODE"

bold "3. Dirección pública"
info "La que escriben los clientes (se usa en correos, sitemap y SEO)."
DEF_URL="$(current backend/.env TCG_PUBLIC_BASE_URL)"
[[ -z "$DEF_URL" ]] && DEF_URL=$([[ $MODE == production ]] && echo https://sectorseven.mx || echo http://localhost)
ask PUBLIC_URL "URL pública" "$DEF_URL"
[[ "$PUBLIC_URL" =~ ^https?:// ]] || fail "La URL debe empezar con http:// o https://"

bold "4. Clave secreta"
OLD_KEY="$(current backend/.env TCG_SECRET_KEY)"
if [[ -n "$OLD_KEY" ]] && yes_no "Ya hay una clave. ¿Conservarla? (si cambia, todos deben volver a entrar)" y; then
  SECRET_KEY="$OLD_KEY"
else
  info "Si vienes de otro servidor, pega su TCG_SECRET_KEY para que nadie tenga que volver a entrar."
  ask_secret SECRET_KEY "Clave anterior (vacío = generar una nueva)"
  [[ -z "$SECRET_KEY" ]] && SECRET_KEY="$(openssl rand -hex 32)" && info "Generada."
fi

bold "5. Correo"
info "file = los correos se guardan en data/outbox sin enviarse; brevo = envío real (API de Brevo); smtp = cualquier servidor SMTP."
ask EMAIL_BACKEND "Forma de enviar (file/brevo/smtp)" "$(current backend/.env TCG_EMAIL_BACKEND || true)"
EMAIL_BACKEND="${EMAIL_BACKEND:-$([[ $MODE == production ]] && echo brevo || echo file)}"
BREVO_KEY=""; SMTP_HOST=""; SMTP_PORT=""; SMTP_USER=""; SMTP_PASS=""
case "$EMAIL_BACKEND" in
  brevo) ask_secret BREVO_KEY "API key de Brevo (xkeysib-…; vacío = conservar la actual)"
         BREVO_KEY="${BREVO_KEY:-$(current backend/.env TCG_BREVO_API_KEY)}"
         [[ -n "$BREVO_KEY" ]] || fail "Brevo necesita una API key." ;;
  smtp)  ask SMTP_HOST "Servidor SMTP" "$(current backend/.env TCG_SMTP_HOST)"
         ask SMTP_PORT "Puerto" "$(current backend/.env TCG_SMTP_PORT || echo 587)"; SMTP_PORT="${SMTP_PORT:-587}"
         ask SMTP_USER "Usuario" "$(current backend/.env TCG_SMTP_USER)"
         ask_secret SMTP_PASS "Contraseña" ;;
  file)  ;;
  *) fail "Forma de correo inválida: $EMAIL_BACKEND" ;;
esac
DEF_FROM="$(current backend/.env TCG_EMAIL_FROM)"
ask EMAIL_FROM "Remitente (debe estar verificado en Brevo)" "${DEF_FROM:-Sector Seven <hola@sectorseven.mx>}"

bold "6. Discos"
info "Imágenes de cartas: ~40 GB. Carpeta en un disco con al menos 60 GB libres (vacío = ./images)."
ask IMAGES_DIR "Carpeta de imágenes" "$(current .env TCG_IMAGES_HOST_DIR)"
info "Respaldos: una carpeta en OTRO disco. Se marca con un archivo .tcg-backup-disk (vacío = sin respaldos por ahora)."
ask BACKUP_DIR "Carpeta de respaldos" "$(current .env TCG_BACKUP_HOST_DIR)"
for d in "$IMAGES_DIR" "$BACKUP_DIR"; do
  [[ -z "$d" || -d "$d" ]] || { yes_no "No existe $d. ¿Crearla?" y && mkdir -p "$d" || fail "Crea $d y vuelve a correr el script."; }
done
if [[ -n "$BACKUP_DIR" && ! -f "$BACKUP_DIR/.tcg-backup-disk" ]]; then
  if yes_no "¿$BACKUP_DIR está en el disco de respaldos? (se crea la marca .tcg-backup-disk)" n; then touch "$BACKUP_DIR/.tcg-backup-disk"; fi
fi

bold "7. Cloudflare Tunnel (opcional)"
info "Publica el sitio sin abrir puertos del router (docs/DEPLOYMENT.md §5). Vacío = solo en la red local."
ask_secret TUNNEL "Token del túnel (vacío = conservar el actual o ninguno)"
TUNNEL="${TUNNEL:-$(current .env TUNNEL_TOKEN)}"

bold "8. Guardar la configuración"
STAMP="$(date +%Y%m%d-%H%M%S)"
for f in backend/.env .env; do [[ -f "$f" ]] && cp -p "$f" "$f.bak-$STAMP" && info "Respaldo: $f.bak-$STAMP"; done
umask 077
{
  echo "# Written by deploy/setup.sh on $(date -u +%Y-%m-%dT%H:%MZ). See backend/.env.example."
  echo "TCG_ENV=$MODE"
  echo "TCG_SECRET_KEY=$SECRET_KEY"
  echo "TCG_PUBLIC_BASE_URL=$PUBLIC_URL"
  echo "TCG_EMAIL_BACKEND=$EMAIL_BACKEND"
  echo "TCG_EMAIL_FROM=$EMAIL_FROM"
  [[ -n "$BREVO_KEY" ]] && echo "TCG_BREVO_API_KEY=$BREVO_KEY"
  if [[ "$EMAIL_BACKEND" == smtp ]]; then
    echo "TCG_SMTP_HOST=$SMTP_HOST"; echo "TCG_SMTP_PORT=$SMTP_PORT"; echo "TCG_SMTP_USER=$SMTP_USER"; echo "TCG_SMTP_PASSWORD=$SMTP_PASS"
  fi
  true
} > backend/.env
{
  echo "# Written by deploy/setup.sh on $(date -u +%Y-%m-%dT%H:%MZ). See .env.example."
  [[ -n "$IMAGES_DIR" ]] && echo "TCG_IMAGES_HOST_DIR=$IMAGES_DIR"
  [[ -n "$BACKUP_DIR" ]] && echo "TCG_BACKUP_HOST_DIR=$BACKUP_DIR"
  [[ -n "$TUNNEL" ]] && echo "TUNNEL_TOKEN=$TUNNEL"
  true
} > .env
chmod 600 backend/.env .env
info "Escritos backend/.env y .env (solo tu usuario puede leerlos)."
[[ $ENV_ONLY == 1 ]] && { bold "Listo (--env-only): no se inició nada."; exit 0; }

bold "9. Datos"
info "1 = restaurar un respaldo portátil (tcg-data-*.tar de scripts.export_data): ventas, clientes, inventario, historial."
info "2 = tienda vacía: se descargan los catálogos (Scryfall y TCGCSV)."
ask DATA_MODE "Opción (1/2)" "$(ls exports/tcg-data-*.tar >/dev/null 2>&1 && echo 1 || echo 2)"
BUNDLE=""
if [[ "$DATA_MODE" == 1 ]]; then
  ask BUNDLE "Ruta del .tar" "$(ls -t exports/tcg-data-*.tar 2>/dev/null | head -1)"
  [[ -f "$BUNDLE" ]] || fail "No encuentro $BUNDLE"
fi

bold "10. Construir e iniciar"
GIT_COMMIT="$(git rev-parse --short HEAD 2>/dev/null || echo dev)"
export GIT_COMMIT
docker compose build </dev/null
if [[ -n "$BUNDLE" ]]; then
  dir="$(cd "$(dirname "$BUNDLE")" && pwd)"; name="$(basename "$BUNDLE")"
  FORCE=""
  if docker compose run --rm -T --no-deps backend test -f /app/data/store.db </dev/null 2>/dev/null; then
    yes_no "Este servidor ya tiene datos. ¿Reemplazarlos? (los actuales quedan como store.db.before-import)" n \
      && FORCE="--force" || fail "Cancelado: no se tocó nada."
  fi
  docker compose run --rm -T --no-deps -v "$dir":/in:ro backend python -m scripts.import_data "/in/$name" $FORCE </dev/null
fi
docker compose up -d </dev/null
info "Esperando a que responda…"
for i in $(seq 1 60); do
  curl -fsS "$LOCAL_URL/health" >/dev/null 2>&1 && break
  sleep 3; [[ $i == 60 ]] && fail "El sitio no respondió en 3 minutos: docker compose logs backend"
done
info "Salud: $(curl -fsS "$LOCAL_URL/health")"

if [[ -z "$BUNDLE" ]]; then
  bold "11. Cuenta de dueño"
  ask OWNER_NAME "Tu nombre" ""
  ask OWNER_EMAIL "Tu correo" ""
  [[ -n "$OWNER_NAME" && -n "$OWNER_EMAIL" ]] || fail "Nombre y correo son obligatorios."
  if [[ -t 0 ]]; then
    docker compose exec backend python -m app.cli create-owner --name "$OWNER_NAME" --email "$OWNER_EMAIL" --password
  else              # no keyboard (piped answers): print a one-time set-password link instead
    docker compose exec -T backend python -m app.cli create-owner --name "$OWNER_NAME" --email "$OWNER_EMAIL" </dev/null
  fi

  bold "12. Juegos y catálogos"
  ask GAMES "Juegos a activar (coma)" "riftbound,mtg,pokemon,onepiece,lorcana,yugioh,swu,fab"
  docker compose exec -T backend python -m app.cli enable-games "$GAMES" </dev/null
  if yes_no "¿Descargar los catálogos y precios ahora? (~20 min)" y; then
    [[ ",$GAMES," == *",mtg,"* ]] && docker compose exec -T backend python -m app.cli run-job scryfall_sync </dev/null
    docker compose exec -T backend python -m app.cli run-job tcgcsv_sync --params '{"force": true, "window_seconds": 0}' </dev/null
    docker compose exec -T backend python -m app.cli run-job menu_newest_sets </dev/null
  fi
else
  bold "11. Poner los precios al día"
  if yes_no "¿Actualizar catálogos y precios ahora? (~20 min; si no, corre solo esta noche)" y; then
    docker compose exec -T backend python -m app.cli run-job scryfall_sync </dev/null || true
    docker compose exec -T backend python -m app.cli run-job tcgcsv_sync --params '{"window_seconds": 0}' </dev/null || true
  fi
fi

[[ -n "$TUNNEL" ]] && yes_no "¿Iniciar el Cloudflare Tunnel ahora? (apaga antes el túnel del servidor viejo)" n \
  && docker compose --profile tunnel up -d cloudflared

bold "Listo"
info "Local:   http://$(hostname -I 2>/dev/null | awk '{print $1}')  (o http://localhost)"
info "Público: $PUBLIC_URL"
info "Sigue:   docs/DEPLOYMENT.md → «Checklist before opening to the public»,"
info "         §7 (arranque automático: deploy/install-service.sh) y §11 (descarga de imágenes, solo en la tienda)."
