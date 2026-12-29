#!/usr/bin/env bash
# Install the systemd unit so the store starts at boot (E6 R6.1).
#   sudo deploy/install-service.sh            # install, enable, start
#   sudo deploy/install-service.sh --remove   # stop and remove
set -euo pipefail

UNIT=/etc/systemd/system/tcg-store.service
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo." >&2
  exit 1
fi

if [[ "${1:-}" == "--remove" ]]; then
  systemctl disable --now tcg-store.service 2>/dev/null || true
  rm -f "$UNIT"
  systemctl daemon-reload
  echo "Removed tcg-store.service. The containers are stopped; data volumes are kept."
  exit 0
fi

command -v docker >/dev/null || { echo "Docker is not installed." >&2; exit 1; }
docker compose version >/dev/null || { echo "The docker compose plugin is missing." >&2; exit 1; }
[[ -f "$REPO/docker-compose.yml" ]] || { echo "No docker-compose.yml in $REPO" >&2; exit 1; }
[[ -f "$REPO/backend/.env" ]] || echo "Warning: $REPO/backend/.env is missing (see docs/DEPLOYMENT.md §2)." >&2

sed "s|@REPO@|$REPO|" "$REPO/deploy/tcg-store.service" > "$UNIT"
systemctl daemon-reload
systemctl enable docker.service >/dev/null
systemctl enable --now tcg-store.service
echo "Installed $UNIT (repo: $REPO)."
echo "Check:   systemctl status tcg-store   ·   journalctl -u tcg-store -f"
