#!/usr/bin/env bash
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

# Wipe all prod data (volumes) and start fresh.
docker_compose_prod down --volumes --remove-orphans
docker_compose_prod up -d --build --remove-orphans "$@"
