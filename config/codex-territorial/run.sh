#!/usr/bin/env bash
set -euo pipefail

team_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
project_dir="$(cd -- "$team_dir/../.." && pwd -P)"
mode="${1:---discover}"

case "$mode" in
  --check|--discover|--implement) ;;
  *) printf 'Uso: %s [--check|--discover|--implement]\n' "$0" >&2; exit 2 ;;
esac
if (( $# > 1 )); then
  printf 'Solo se admite un modo por ejecución.\n' >&2
  exit 2
fi

options=(-C "$project_dir" -c agents.enabled=true -c agents.max_concurrent_threads_per_session=3)
for role in data_source_researcher data_engineer product_developer; do
  definition="$team_dir/agents/$role.toml"
  if [[ ! -r "$definition" ]]; then
    printf 'No se puede leer la definición de %s.\n' "$role" >&2
    exit 1
  fi
  quoted_path="$(python3 -c 'import json, sys; print(json.dumps(sys.argv[1], ensure_ascii=False))' "$definition")"
  case "$role" in
    data_source_researcher) description='Fuentes, cobertura y reutilización territorial' ;;
    data_engineer) description='Validación, deduplicación y agregación territorial' ;;
    product_developer) description='Producto, navegación y pruebas territoriales' ;;
  esac
  options+=(-c "agents.$role.description=\"$description\"" -c "agents.$role.config_file=$quoted_path")
done

case "$mode" in
  --check)
    exec codex "${options[@]}" app-server --strict-config --print-startup-config
    ;;
  --discover) sandbox=read-only ;;
  --implement) sandbox=workspace-write ;;
esac

exec codex "${options[@]}" --strict-config --sandbox "$sandbox" --ask-for-approval never \
  "Asume el rol Product Lead de config/codex-territorial/product_lead.md. Lee AGENTS.md. Espera el objetivo concreto del usuario antes de delegar."
