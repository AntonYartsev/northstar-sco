#!/bin/sh
# Load HR.ExpiryAPI into namespace SC and register web app /api/hr/expiry.
set -e
C=${SCO_CONTAINER:-sco-ce-setup-sco-1}
docker cp "$(dirname "$0")/HR.ExpiryAPI.cls" "$C":/tmp/ExpiryAPI.cls
docker exec -i "$C" iris session IRIS -U SC <<'OS'
set sc = $system.OBJ.Load("/tmp/ExpiryAPI.cls", "ck") if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
zn "%SYS"
set p("NameSpace")="SC", p("DispatchClass")="HR.ExpiryAPI", p("AutheEnabled")=32, p("Enabled")=1, p("Type")=2
if '##class(Security.Applications).Exists("/api/hr/expiry") { set sc = ##class(Security.Applications).Create("/api/hr/expiry", .p) if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1) }
set sc = ##class(Security.Applications).Get("/api/hr/expiry", .a) if 'sc do $system.Status.DisplayError(sc) do $system.Process.Terminate(, 1)
set k="" for { set k=$order(p(k)) quit:k=""  if $get(a(k))'=p(k) write "conflict: /api/hr/expiry ",k,"=",$get(a(k))," want ",p(k),! do $system.Process.Terminate(, 1) }
write "installed",!
halt
OS
