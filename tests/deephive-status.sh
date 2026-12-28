#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
chart=charts/deephive
render() {
  helm template deephive "$chart" --set ENV_FILE=dummy --set DEEPHIVE_VERSION=1.4.361 --set VIRTUAL_HOST=example.org "$@"
}
base=$(render)
[[ "$base" != *'path: /status'* && "$base" != *'name: deephive-status'* ]]
pin=ghcr.io/elegantthemes/deephive-status@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
args=(--set teamStatus.image="$pin" --set teamStatus.redisUrl=redis://redis:6379 --set teamStatus.pullSecret=pull)
if render "${args[@]}" --set teamStatus.image=latest >/dev/null 2>&1; then exit 1; fi
enabled=$(render "${args[@]}")
[[ "$enabled" == *'path: /status'* && "$enabled" != *BETTER_STACK_TOKEN* ]]
status() { render "${args[@]}" --set teamStatus.historySecret=history -s templates/status.yml "$@"; }
service=$(status)
[[ "$service" == *BETTER_STACK_TOKEN* && "$service" != *GITHUB_TOKEN* && "$service" != *'name: secrets'* ]]
[[ "$service" == *'maxUnavailable: 0'* && "$service" == *'http://deephive-intake:3000'* ]]
# The dashboard pod template must remain identical across ordinary releases.
[[ "$service" == "$(status --set DEEPHIVE_VERSION=1.4.362 --set ENV_FILE=different)" ]]
[[ "$service" == "$(status --set PREPARED_VERSION=1.4.362)" ]]
# With an independent pin, the staged split release still prepares only intake.
prepared=$(render "${args[@]}" --set PREPARED_VERSION=1.4.362)
[[ "$prepared" == *"value: '1.4.361'"* && "$prepared" == *"value: '1.4.362'"* ]]
echo 'DeepHive status chart checks passed'
