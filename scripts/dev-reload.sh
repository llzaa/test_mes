#!/usr/bin/env bash
set -euo pipefail

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"

# Rebuild images and restart containers without wiping data.
# Use after adding dependencies (npm/pip) or changing Dockerfile.
docker_compose_dev up -d --build --remove-orphans "$@"
