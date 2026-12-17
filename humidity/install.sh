#!/bin/sh
# Idempotent installer for Holiday Rush Task 3 (Humidity) on local SCO CE.
# Loads HR.Humidity.* classes into namespace SC, creates /external/hr-weather/{in,done},
# registers production items, web app /api/hr/humidity, builds HRHumidity cube,
# and creates issue KPI HRHumidityAlert via REST if absent.
set -eu

DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
C=${SCO_CONTAINER:-sco-ce-setup-sco-1}
BASE_URL=${SCO_BASE_URL:-http://127.0.0.1:52773}
AUTH=${SCO_AUTH:-superuser:SYS}

echo "[1/5] Preparing container staging dir and /external/hr-weather/{in,done}..."
docker exec -u root "$C" sh -c 'rm -rf /tmp/hr-humidity-cls && mkdir -p /tmp/hr-humidity-cls /external/hr-weather/in /external/hr-weather/done && chmod 777 /external/hr-weather /external/hr-weather/in /external/hr-weather/done'
docker cp "$DIR/cls/." "$C":/tmp/hr-humidity-cls/
docker exec -u root "$C" chmod -R a+rX /tmp/hr-humidity-cls

echo "[2/5] Loading and compiling HR.Humidity.* classes in namespace SC..."
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc = $system.OBJ.LoadDir("/tmp/hr-humidity-cls", "ck", , 1)
if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
write "classes compiled",!
halt
OS

echo "[3/5] Registering web app /api/hr/humidity and building cube HRHumidity..."
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc = ##class(HR.Humidity.Install).WebApp()
if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
set sc = ##class(HR.Humidity.Install).Cube()
if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
write "webapp+cube ready",!
halt
OS

echo "[4/5] Registering integration items on SC.Core.BP.SCDefaultProduction..."
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc = ##class(HR.Humidity.Install).Production()
if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
write "production items ready",!
halt
OS

echo "[5/5] Ensuring KPI HRHumidityAlert exists via REST..."
KPI_EXISTS=$(curl -sS -u "$AUTH" "$BASE_URL/api/SC/scbi/v1/kpi/definitions" | python3 -c '
import json, sys
data = json.load(sys.stdin)
items = data if isinstance(data, list) else data.get("content", [])
print("1" if any(isinstance(x, dict) and x.get("name") == "HRHumidityAlert" for x in items) else "0")
')

if [ "$KPI_EXISTS" = "1" ]; then
  echo "KPI HRHumidityAlert already exists"
else
  HTTP_CODE=$(curl -sS -o /tmp/hr-kpi-create.out -w '%{http_code}' \
    -u "$AUTH" \
    -H 'Content-Type: application/json' \
    -X POST "$BASE_URL/api/SC/scbi/v1/kpi/definitions" \
    --data-binary "@$DIR/kpi-definition.json")
  cat /tmp/hr-kpi-create.out
  echo ""
  case "$HTTP_CODE" in
    2*) echo "KPI HRHumidityAlert created (HTTP $HTTP_CODE)" ;;
    *) echo "ERROR: failed to create KPI HRHumidityAlert (HTTP $HTTP_CODE)" >&2; exit 1 ;;
  esac
fi

echo "HR.Humidity installed successfully."
