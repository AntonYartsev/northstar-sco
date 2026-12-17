#!/bin/sh
# Load HR.PeggingAPI into namespace SC and register web app /api/hr/v1 (idempotent; fails if an existing /api/hr/v1 has a different config).
set -e
C=${SCO_CONTAINER:-sco-ce-setup-sco-1}
docker cp "$(dirname "$0")/HR.PeggingAPI.cls" "$C":/tmp/PeggingAPI.cls
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc = $system.OBJ.Load("/tmp/PeggingAPI.cls", "ck") if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
zn "%SYS"
set p("NameSpace")="SC", p("DispatchClass")="HR.PeggingAPI", p("AutheEnabled")=32, p("Enabled")=1, p("Type")=2
if '##class(Security.Applications).Exists("/api/hr/v1") { set sc = ##class(Security.Applications).Create("/api/hr/v1", .p) if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1) }
set sc = ##class(Security.Applications).Get("/api/hr/v1", .a) if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
set k="" for { set k=$order(p(k)) quit:k=""  if $get(a(k))'=p(k) write "conflict: /api/hr/v1 ",k,"=",$get(a(k))," want ",p(k),! do $system.Process.Terminate(, 1) }
write "installed",!
halt
OS
