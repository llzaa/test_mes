#!/usr/bin/env bash

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

DEV_COMPOSE_FILE="${REPO_ROOT}/docker-compose.yml"
PROD_COMPOSE_FILE="${REPO_ROOT}/docker-compose.prod.yml"

resolve_repo_path() {
  local path="$1"

  if [[ "$path" = /* ]]; then
    printf '%s\n' "$path"
    return
  fi

  printf '%s\n' "${REPO_ROOT}/${path}"
}

detect_prod_env_file() {
  if [ -n "${MES_PROD_ENV_FILE:-}" ]; then
    resolve_repo_path "${MES_PROD_ENV_FILE}"
    return
  fi

  if [ -f "${REPO_ROOT}/.envs/prod.env" ]; then
    printf '%s\n' "${REPO_ROOT}/.envs/prod.env"
    return
  fi

  printf '%s\n' "${REPO_ROOT}/.env"
}

detect_dev_env_file() {
  if [ -n "${MES_DEV_ENV_FILE:-}" ]; then
    resolve_repo_path "${MES_DEV_ENV_FILE}"
    return
  fi

  printf '%s\n' "${REPO_ROOT}/.envs/dev.env"
}

DEV_ENV_FILE="$(detect_dev_env_file)"
PROD_ENV_FILE="$(detect_prod_env_file)"

require_file() {
  local path="$1"
  local label="$2"

  if [ -f "${path}" ]; then
    return
  fi

  echo "${label} not found: ${path}" >&2
  exit 1
}

docker_compose_dev() {
  require_file "${DEV_COMPOSE_FILE}" "Dev compose file"
  require_file "${DEV_ENV_FILE}" "Dev env file"

  MES_DEV_ENV_FILE="${DEV_ENV_FILE}" \
    docker compose -f "${DEV_COMPOSE_FILE}" --env-file "${DEV_ENV_FILE}" "$@"
}

docker_compose_prod() {
  require_file "${PROD_COMPOSE_FILE}" "Prod compose file"
  require_file "${PROD_ENV_FILE}" "Prod env file"

  MES_PROD_ENV_FILE="${PROD_ENV_FILE}" \
    docker compose -f "${PROD_COMPOSE_FILE}" --env-file "${PROD_ENV_FILE}" "$@"
}
