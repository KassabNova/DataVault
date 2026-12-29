#!/usr/bin/env bash
# Update the store server to the latest code, with a health check and an
# automatic rollback (E6 R6.2).
#
#   deploy/update.sh               git pull, build, restart, check
#   deploy/update.sh --no-pull     rebuild and restart the current checkout
#   deploy/update.sh --check       only check that the running site is healthy
#
# Steps: refuse if the working tree has local changes → back up the database
# (safe while running) → remember the running images and DB revision → pull →
# build → restart (migrations run on start) → wait for /health to report the
# new commit. If that fails: put the previous images back, and if the update
# changed the database schema, restore the backup taken at the start.
# Anything written to the database between the update and the rollback is
# lost in that case (normally a minute or two).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
HEALTH_URL="${TCG_HEALTH_URL:-http://127.0.0.1/health}"
WAIT="${TCG_HEALTH_WAIT:-120}"
PULL=1
CHECK_ONLY=0
SIMULATE_FAILURE=0   # testing the rollback: --simulate-failure
for arg in "$@"; do
  case "$arg" in
    --no-pull) PULL=0 ;;
    --check) CHECK_ONLY=1 ;;
    --simulate-failure) SIMULATE_FAILURE=1 ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "Unknown option $arg" >&2; exit 2 ;;
  esac
done

say() { printf '\n== %s\n' "$*"; }
dc() { docker compose "$@"; }

# Wait until /health answers 200 and reports the expected commit.
wait_healthy() {
  local want="$1" deadline=$((SECONDS + WAIT)) body=""
  while (( SECONDS < deadline )); do
    if body="$(curl -fsS --max-time 4 "$HEALTH_URL" 2>/dev/null)"; then
      if [[ -z "$want" || "$body" == *"\"version\":\"$want\""* ]]; then
        echo "Healthy: $body"
        return 0
      fi
    fi
    sleep 3
  done
  echo "Not healthy after ${WAIT}s. Last answer: ${body:-none}"
  return 1
}

if (( CHECK_ONLY )); then
  wait_healthy ""
  exit $?
fi

if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "There are local changes in $REPO; commit or discard them before updating:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

PREV_COMMIT="$(git rev-parse --short HEAD)"
PREV_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
# What the running site reports now (images built before this script say "dev").
PREV_VERSION="$(curl -fsS --max-time 4 "$HEALTH_URL" 2>/dev/null | sed -n 's/.*"version":"\([^"]*\)".*/\1/p')"

say "Backing up the database"
BACKUP="$(dc exec -T backend python -m scripts.backup_db | tail -1)"
echo "Backup: $BACKUP"
PREV_REV="$(dc exec -T backend alembic current 2>/dev/null | awk '{print $1}' | tail -1)"
echo "Database revision: ${PREV_REV:-unknown}"

say "Remembering the running images"
declare -A IMAGE
for svc in backend frontend; do
  # Read it from the running container: `docker compose images/config <service>`
  # ignore the service name in some Compose versions.
  cid="$(dc ps -q "$svc")"
  [[ -n "$cid" ]] || { echo "$svc is not running; start the stack first (docker compose up -d)." >&2; exit 1; }
  id="$(docker inspect -f '{{.Image}}' "$cid")"
  IMAGE[$svc]="$(docker inspect -f '{{.Config.Image}}' "$cid")"
  docker tag "$id" "tcg-store-rollback-$svc:latest"
  echo "$svc: ${IMAGE[$svc]} (${id:7:12})"
done

if (( PULL )); then
  say "Pulling"
  git pull --ff-only
fi
NEW_COMMIT="$(git rev-parse --short HEAD)"
echo "Code: $PREV_COMMIT → $NEW_COMMIT"
WANT="$NEW_COMMIT"
(( SIMULATE_FAILURE )) && WANT="never-healthy"

rollback() {
  say "Update failed; rolling back to $PREV_COMMIT"
  if [[ "$(git rev-parse --short HEAD)" != "$PREV_COMMIT" ]]; then
    git checkout -q "$PREV_COMMIT"
    echo "Code is back at $PREV_COMMIT (detached). Return to the branch with: git checkout $PREV_BRANCH"
  fi
  for svc in backend frontend; do
    docker tag "tcg-store-rollback-$svc:latest" "${IMAGE[$svc]}"
  done
  local now_rev
  WAIT=60
  now_rev="$(dc exec -T backend alembic current 2>/dev/null | awk '{print $1}' | tail -1 || true)"
  if [[ -n "$PREV_REV" && -n "$now_rev" && "$now_rev" != "$PREV_REV" ]]; then
    say "The update changed the database ($PREV_REV → $now_rev); restoring $BACKUP"
    dc stop backend
    dc run --rm --no-deps backend python -m scripts.restore_db "$BACKUP" --yes
  fi
  dc up -d --no-build
  if wait_healthy "$PREV_VERSION"; then
    echo "Rolled back. The site runs ${PREV_VERSION:-the previous build} again. Check the logs: docker compose logs --tail 100 backend"
  else
    echo "Rollback did not come up healthy either. Restore by hand (docs/DEPLOYMENT.md §8) with: $BACKUP" >&2
  fi
  exit 1
}

say "Building $NEW_COMMIT"
GIT_COMMIT="$NEW_COMMIT" dc build || rollback

say "Restarting"
GIT_COMMIT="$NEW_COMMIT" dc up -d --remove-orphans || rollback

say "Waiting for /health"
wait_healthy "$WANT" || rollback

docker image prune -f >/dev/null 2>&1 || true
say "Updated to $NEW_COMMIT"
