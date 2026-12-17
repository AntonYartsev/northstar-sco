# Northstar hosted adapter (opt-in)

The default `python3 analytics/local_analytics.py --port 8515` stays loopback-only and accepts only `Host: 127.0.0.1:<port>`. No existing local caller needs hosted mode.

## Kubernetes HTTPS ingress

Run in the trusted Northstar/WebGateway pod, with a **working WebGateway listener** reachable on loopback and operator-supplied credentials kept in Kubernetes secrets (never in Git):

```sh
export HR_NORTHSTAR_ALLOWED_HOSTS=northstar.example.org
export HR_NORTHSTAR_BIND=0.0.0.0
python3 analytics/local_analytics.py --hosted --port 8515
```

The ingress should terminate TLS, forward the original public `Host` header unchanged, route to port 8515, and restrict network access to the adapter to ingress traffic. The adapter itself speaks HTTP within the trusted pod network. It does **not** implement TLS, authentication, rate limiting, proxy trust validation or ingress policy. Do not expose the pod port directly to the Internet.

Hosted mode requires an explicit exact Host allowlist. Comma-separated values may include explicit ports if the ingress preserves them. Matching ignores case. Wildcards are rejected. The bind address defaults to `0.0.0.0` only when `--hosted` is supplied; allowed values are `0.0.0.0` and `127.0.0.1`. Host/bind environment settings without `--hosted` fail closed. `X-Forwarded-Host` is never trusted.

The adapter serves GET routes only. POST/PUT/PATCH/DELETE return 405; existing read-only native SCO operations remain backed by SCO, with no fabricated fallback values. This is a transport and routing guard, **not** authorization. Ingress must expose only approved read-only routes, keep management portals, Workbench and native SCO write APIs private, and use least-privilege credentials.

## Container image

`analytics/Dockerfile` packages only the adapter: the Python modules it imports, `ingestion/contracts.json` and `northstar/site`. `analytics/Dockerfile.dockerignore` keeps the build context to those files. The image runs as a non-root user, exposes 8515 and starts `--hosted`. Build from the repository root:

```sh
docker build -f analytics/Dockerfile -t northstar-adapter .
docker run --rm -p 127.0.0.1:8515:8515 \
  -e HR_NORTHSTAR_ALLOWED_HOSTS=northstar.example.org \
  northstar-adapter
curl -H 'Host: northstar.example.org' http://127.0.0.1:8515/
```

The standalone Docker command above is only a **static-site/host-guard smoke test**. Native SCO requests correctly return 503 without an authorized connection; the container's 127.0.0.1 does not refer to another standalone container. Never type a secret value into a `docker run -e KEY=value` command; inject it through the orchestrator's Secret facilities.

In Kubernetes, run the adapter in the **same pod/network namespace as a functioning SCO WebGateway**, which may also be in the SCO pod, and set `HR_SCO_ORIGIN` to that gateway's **loopback** HTTP listener. The NativeAdapter intentionally rejects non-loopback plaintext HTTP; if the WebGateway is in a separate pod, configure a validated HTTPS origin instead. Mount credentials from a Secret, never bake them into the image. The local isolated Windows qualification host qualification passed when co-located with its private WebGateway; the SCO container's standalone built-in port 52773 returned HTTP 500 and is **not** a qualified substitute for the gateway. The image has no `HEALTHCHECK`: every request must carry an allowed `Host`, so an HTTP probe needs `httpHeaders` with `Host: <allowed host>`, or use a `tcpSocket` probe on 8515.

## Checks

```sh
python3 -m unittest discover -s analytics -p 'test_*.py' -v
```

`test_hosted_analytics.py` checks exact allowed and rejected hosts, spoofed forwarded headers, cross-site requests, and non-GET methods. A real HTTPS ingress smoke test and live populated SCO test remain operator-owned and unqualified until run on the target hosting node. No deployment is performed by this change.
