# Northstar/E1 integration source-stage and operator guide

This package is a review-source candidate, not an installed or published IPM release. Keep the accepted frozen PR19 artifact independent. Work from an approved repository checkout with matching SCO model, source data and authorization. Do not deploy publicly or reimport accepted data simply to run this guide.

## Offline qualification, no SCO writes

From repository root:

    python3 -B release/review-stage/e1_release.py --source-check
    python3 -B -m unittest discover -s release/review-stage -p 'test_*.py'
    python3 -B -m unittest discover -s ingestion -p 'test_*.py'
    python3 -B -m unittest discover -s analytics -p 'test_*.py'

Build a reproducible source-stage archive at an exact reviewed immutable full commit:

    python3 release/review-stage/build.py --repo . --out /path/to/new/private/build --revision FULL_REVIEWED_40_DIGIT_SHA

The default revision is committed HEAD. The manifest records the fully resolved commit SHA and payload hashes; the builder rejects an existing output path. A successful source archive does not prove native IPM installation or full stack readiness.

## Full install from a clean clone

Use a local review instance with Git, Docker with Compose, Python 3.10 or newer, and curl. Run the commands in the same Bash or Zsh session from this repository root. The SCO container name defaults to `sco-ce-setup-sco-1`; export `SCO_CONTAINER` if yours differs.

1. Start SCO CE 2026.1-1.7.3 with the official contest setup. It uses ports 1972 (IRIS), 52773 (WebGateway), and 3000 (Workbench). Keep these ports on a private test host.

        git clone https://github.com/isc-chlangle/sc-developer-contest-setup
        git -C sc-developer-contest-setup checkout --detach 90f15b90705043aab2cd79092db925acc3604a62

   On Linux, prepare the starter's `/external` bind mount before the first start. Docker runs SCO as UID/GID `51773:51773`.

        git clone https://github.com/intersystems-community/sco-community-setup-example.git sc-developer-contest-setup/sco-ce-setup
        sudo install -d -o 51773 -g 51773 sc-developer-contest-setup/sco-ce-setup/external

   Run the setup and wait for IRIS and WebGateway to start before continuing:

        (cd sc-developer-contest-setup && ./setup.sh)

2. Set a new `superuser` password. Fresh SCO requires a password change before `superuser` can authenticate to the API. Run the prompt line on its own and type the new password; input stays hidden.

        printf 'New SCO superuser password: '; read -rs SCO_PASS && export SCO_PASS && printf '\n'

   Then pass it to the container through the environment:

        docker exec -i -e SCO_PASS "${SCO_CONTAINER:-sco-ce-setup-sco-1}" iris session IRIS -U %SYS <<'OS'
        set p("Password")=$system.Util.GetEnviron("SCO_PASS"), p("ChangePassword")=0
        set sc=##class(Security.Users).Modify("superuser",.p) write $select(sc:"superuser ready",1:$system.Status.GetErrorText(sc)),!
        halt
        OS

   Expected: `superuser ready`. Check (expected `200`; before step 2 it is `401`):

        printf 'header = "Authorization: Basic %s"\n' "$(printf 'superuser:%s' "$SCO_PASS" | base64 | tr -d '\n')" |
          curl -K - -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:52773/api/SC/scbi/v1/kpi/definitions

   Alternatively, change the password when prompted in the Management Portal (`http://127.0.0.1:52773/csp/sys/UtilHome.csp`), then enter the same password at the hidden shell prompt for the remaining steps.

3. Point the tools at the instance (same shell):

        ORIGIN=http://127.0.0.1:52773
        export SCO_BASE_URL="$ORIGIN" SCO_AUTH="superuser:$SCO_PASS" HR_SCO_ORIGIN="$ORIGIN" HR_SCO_USER=superuser HR_SCO_PASSWORD="$SCO_PASS"
        DATASET="$PWD/sc-developer-contest-setup/dataset"
        RECEIPTS=$(mktemp -d "${TMPDIR:-/tmp}/northstar-receipts.XXXXXX")
        printf 'Import receipts: %s\n' "$RECEIPTS"

4. Load the CrunchCo dataset (30,938 records in 17 SC_Data tables, about 15 min locally):

        python3 -B ingestion/live.py "$DATASET" --origin "$ORIGIN" --target-id "$ORIGIN/SC/1.7.3" --receipts "$RECEIPTS" --max-rows 30938 --batch-size 100 --apply

   Expected: `PREFLIGHT PASS 17 collections and independent SQL counts`, `Planned complete batches: 321 records: 30938 of 30938`, one line per batch, exit code 0. To resume an interrupted run, reuse the same receipts directory and batch size. Confirm the original loader has stopped before removing a leftover `.loader.lock`. Existing rows that match the requested data report `MATCHED`.

5. Install the Task 1 supplier KPI:

        python3 -B release/review-stage/e1_release.py --dataset "$DATASET" --origin "$ORIGIN" --target-id "$ORIGIN/SC/1.7.3" --receipts "$RECEIPTS" --apply --kpi-only

   Expected: `"status": "E1_KPI_NATIVE_PASS"`, `"onTime": 994`, `"eligible": 1667`.

6. Task 2 expiry API, pegging and late-inbound action queue (Embedded Python), Task 3 humidity (Data Integration, cube, KPI `HRHumidityAlert`):

        sh expiry/install.sh && python3 expiry/check.py "$DATASET/productInventory.csv"
        sh pegging/install.sh && python3 pegging/check.py "$DATASET"
        sh humidity/install.sh && python3 humidity/check.py

   Expected: `installed` and `ALL PASS` for expiry and pegging; `HR.Humidity installed successfully.` and `Summary: 17/17 passed.` for humidity. The humidity check uses the host path of the `/external` bind mount to drop fixture files into `hr-weather/in`. With a custom host layout, export `SCO_WEATHER_DIR` to the host directory containing the humidity `in` and `done` folders. The check finishes with a calm current cycle and no open humidity issues.

   Alternative for step 6: install the same SCO classes and REST apps as the IPM package `northstar-sco` (repository root `module.xml`). The SCO image has no IPM. Install IPM 0.10.10 in `%SYS` and map it to `SC` (the approach from the [Developer Community post on IPM in SCO](https://community.intersystems.com/post/installing-ipm-supply-chain-orchestrator-community-image-and-packaging-sco-app-it)):

        curl -fsSLo zpm-0.10.10.xml https://github.com/intersystems/ipm/releases/download/v0.10.10/zpm-0.10.10.xml
        docker cp zpm-0.10.10.xml "${SCO_CONTAINER:-sco-ce-setup-sco-1}":/tmp/zpm.xml
        docker cp . "${SCO_CONTAINER:-sco-ce-setup-sco-1}":/tmp/northstar-sco
        docker exec -i "${SCO_CONTAINER:-sco-ce-setup-sco-1}" iris session IRIS -U %SYS <<'OS'
        set sc=$SYSTEM.OBJ.Load("/tmp/zpm.xml","ck") write $select(sc:"IPM ready",1:$system.Status.GetErrorText(sc)),!
        zpm "enable -map -ns SC"
        zn "SC"
        zpm "load /tmp/northstar-sco"
        zpm "list"
        halt
        OS

   Expected: every lifecycle phase `SUCCESS` and `northstar-sco 1.0.0` next to the two `isc-supply-chain` modules. The package loads `HR.ExpiryAPI`, `HR.PeggingAPI` and `HR.Humidity.*`, registers `/api/hr/expiry`, `/api/hr/v1` and `/api/hr/humidity` with password authentication, and builds the humidity cube. Then run `sh humidity/install.sh` for the production items, the weather drop folder and the `HRHumidityAlert` KPI, and run the three checks from step 6. `zpm "uninstall northstar-sco"` removes the classes and the three REST apps.

7. Live read-only consumer checks (supplier report, expiry, actions, humidity):

        python3 -B analytics/qualification/check_live_consumers.py --origin "$ORIGIN"

   Expected: every check `PASS` (10 of 10).

8. Start the Task 4 Northstar dashboard with the same environment:

        python3 -B analytics/local_analytics.py --port 8515

   Open <http://127.0.0.1:8515/> and select **Analytics Workbench** to read the native supplier report.

9. Load the native [warehouse dashboard](../../analytics/warehouse-dashboard/workbench-candidate.json) in the starter's SCO Workbench. First synchronize `IssueCube` after the humidity checks:

        docker exec -i "${SCO_CONTAINER:-sco-ce-setup-sco-1}" iris session IRIS -U SC <<'OS'
        set sc=##class(%DeepSee.Utils).%SynchronizeCube("IssueCube",0) write $select(sc:"IssueCube ready",1:$system.Status.GetErrorText(sc)),!
        halt
        OS

   Use the password from step 2 when recreating the local Workbench service. This also sets a token for the dashboard import:

        export HR_WORKBENCH_TOKEN="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
        docker compose -f sc-developer-contest-setup/sco-workbench/docker-compose.yml -f - up -d --no-build <<'YAML'
        services:
          workbench:
            environment:
              SCO_PASSWORD: ${HR_SCO_PASSWORD:?}
              WORKBENCH_API_TOKEN: ${HR_WORKBENCH_TOKEN:?}
        YAML

   Wait for <http://127.0.0.1:3000/healthz> to return HTTP 200. On the fresh Workbench instance, save the five-tile layout:

        python3 -c 'import json,sys; json.dump({"config": json.load(sys.stdin)}, sys.stdout)' < analytics/warehouse-dashboard/workbench-candidate.json |
          curl -fsS -K <(printf 'header = "Authorization: Bearer %s"\n' "$HR_WORKBENCH_TOKEN") \
            -H 'Content-Type: application/json' -X PUT --data-binary @- http://127.0.0.1:3000/api/dashboard/layout

   Expected: `"ok":true`. Open <http://127.0.0.1:3000/> and select **Dashboard**.

## KPI-only on an already populated 17-table E1 SCO

Anton independently qualified the existing guarded KPI installation on a fresh clean-clone SCO: the KPI was created, 994/1667 native supplier parity passed, and live consumer checks were 10/10. To reproduce without reimporting the 30,938 accepted records, an authorized operator may run:

    python3 -B release/review-stage/e1_release.py       --dataset /path/to/sc-developer-contest-setup/dataset       --origin http://127.0.0.1:52773       --target-id http://127.0.0.1:52773/SC/1.7.3       --receipts /path/to/private/receipts       --prompt-credentials --apply --kpi-only

The example loopback address is only valid if it reaches a functioning SCO WebGateway; use the real authorized origin instead. The identity must exactly match that origin plus /SC/1.7.3. The operator must have supported native Data API and SQL permissions. --prompt-credentials uses hidden interactive input; for a noninteractive authorized job, provide HR_SCO_USER and HR_SCO_PASSWORD securely outside Git. Do not put credentials in the command line or version control.

--kpi-only skips the already-accepted loader, but still validates pinned data, 17 entity counts, the absent-only KPI creation contract, and six native supplier ratios. --apply explicitly authorizes the guarded mutation. If --apply is omitted the release check is plan-only. Do not use --kpi-only on a fresh empty instance. First-time ingestion uses the accepted loader and E1 quickstart.

Northstar, Power BI and Streamlit are separate read-only consumers. analytics/HOSTED-MODE.md explains gateway and ingress boundaries. k3s TLS, network policies, secrets and public deployment need their own review and runtime tests.
