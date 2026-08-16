#!/usr/bin/env bash
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

# Rebuild images and restart prod containers without wiping data.
docker_compose_prod up -d --build --remove-orphans "$@"
