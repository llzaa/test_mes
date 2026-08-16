#!/usr/bin/env bash
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

# Wipe all dev data (volumes) and start fresh.
docker_compose_dev down --volumes --remove-orphans
docker_compose_dev up --build --remove-orphans "$@"
