/// REST API /api/hr/humidity (SYNTHETIC zone model, see README).
///   GET  /zones?asOf=<ISO UTC>  zone status of a completed cycle (default: current cycle); read-only, 404 if not computed
///   POST /run[?asOf=<ISO UTC>]  run one cycle (model, cube, issue update)
Class HR.Humidity.API Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/zones" Method="GET" Call="Zones" />
<Route Url="/run" Method="POST" Call="Run" />
</Routes>
}

ClassMethod Fail(pStatus As %String, pMessage As %String) As %Status
{
    Set %response.Status = pStatus
    Write {"error": (pMessage)}.%ToJSON()
    Quit $$$OK
}

ClassMethod Zones() As %Status
{
    Set tAsOf = %request.Get("asOf")
    If (tAsOf '= ""), '##class(HR.Humidity.Model).IsIso(tAsOf) Quit ..Fail("400 Bad Request", "asOf must be YYYY-MM-DDTHH:MM:SSZ")
    // Shared lock: a running cycle (exclusive lock in HR.Humidity.Cycle.Run) is never read half-done.
    Lock +^HR.Humidity.Lock#"S":5
    If '$Test Quit ..Fail("503 Service Unavailable", "humidity cycle in progress; retry")
    Try { Set tSC = ..ZonesLocked(tAsOf) } Catch ex { Set tSC = ex.AsStatus() }
    Lock -^HR.Humidity.Lock#"S"
    Quit tSC
}

ClassMethod ZonesLocked(tAsOf As %String) As %Status [ Private ]
{
    Set tCurrent = ##class(HR.Humidity.LotRisk).Current()
    // Current is valid only if model, cube and completed-cycle marker agree.
    If (tCurrent '= ""), (##class(HR.Humidity.LotRisk).CubeAsOf() '= tCurrent) || '##class(HR.Humidity.Model).IsComputed(tCurrent) Set tCurrent = ""
    If tAsOf = "" Set tAsOf = tCurrent
    If tAsOf = "" Quit ..Fail("404 Not Found", "no completed cycle; run POST /run first")
    // Read-only: never compute on GET; cycles run only via POST /run or the production.
    If '##class(HR.Humidity.Model).IsComputed(tAsOf) Quit ..Fail("404 Not Found", "no completed cycle for asOf " _ tAsOf _ "; run POST /run first")

    Set tOut = {"synthetic": true, "generatorVersion": (##class(HR.Humidity.Model).#GENERATORVERSION), "locationId": (##class(HR.Humidity.Model).#WAREHOUSE), "asOf": (tAsOf), "zones": []}
    Do tOut.%Set("current", tAsOf = tCurrent, "boolean")
    Set tZones = ##class(HR.Humidity.Model).ZoneIds()
    For z = 1:1:$ListLength(tZones) {
        Set tZone = $List(tZones, z)
        Set tObj = {"zoneId": (tZone), "draftFactor": (+##class(HR.Humidity.Model).ZoneAttr(tZone, 2)), "setpointC": (+##class(HR.Humidity.Model).ZoneAttr(tZone, 3))}

        Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT validAt, outdoorTempC, outdoorDewC, zoneTempC, indoorDewC, zoneRH, marginC FROM HR_Humidity.ZoneReading WHERE asOf = ? AND zoneId = ? AND kind = 'observation'", tAsOf, tZone)
        If tRS.%Next() {
            Set tObj.current = {"validAt": (tRS.%GetData(1)), "outdoorTempC": (+tRS.%GetData(2)), "outdoorDewPointC": (+tRS.%GetData(3)), "tempC": (+tRS.%GetData(4)), "dewPointC": (+tRS.%GetData(5)), "rh": (+tRS.%GetData(6)), "marginC": (+tRS.%GetData(7))}
        }
        Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT MAX(zoneRH), MIN(marginC), COUNT(*) FROM HR_Humidity.ZoneReading WHERE asOf = ? AND zoneId = ? AND kind = 'forecast'", tAsOf, tZone)
        Do tRS.%Next()
        Set tFcCount = +tRS.%GetData(3)
        Set tFcObj = {"readings": (tFcCount)}
        If tFcCount > 0 {
            Set tFcObj.maxRH = +tRS.%GetData(1)
            Set tFcObj.minMarginC = +tRS.%GetData(2)
        } Else {
            Do tFcObj.%Set("maxRH", "", "null")
            Do tFcObj.%Set("minMarginC", "", "null")
        }
        Set tObj.forecast48h = tFcObj

        // Zone status = worst lot risk in the zone.
        Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT risk, COUNT(*) FROM HR_Humidity.LotRisk WHERE asOf = ? AND zoneId = ? GROUP BY risk", tAsOf, tZone)
        Kill tN  While tRS.%Next() { Set tN(tRS.%GetData(1)) = tRS.%GetData(2) }
        Set tObj.status = $Select($Get(tN("alert")): "alert", $Get(tN("watch")): "watch", 1: "ok")
        Set tObj.lotsAlert = +$Get(tN("alert")), tObj.lotsWatch = +$Get(tN("watch")), tObj.lotsOk = +$Get(tN("ok"))
        Set tObj.lotsAtRisk = tObj.lotsAlert + tObj.lotsWatch

        // Open SCO issues of the alert lots. Issue state is live, so it is reported only
        // for the current cycle; a historical cycle returns risks without issue state.
        If tAsOf '= tCurrent { Do tOut.zones.%Push(tObj)  Continue }
        Set tObj.openIssueUids = []
        Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT i.uid FROM SC_Data.Issue i JOIN HR_Humidity.LotRisk r ON r.lotUid = i.impactedObjectId WHERE r.asOf = ? AND r.zoneId = ? AND r.risk = 'alert' AND i.triggerObjectId = ? AND i.status = 'open' ORDER BY i.uid", tAsOf, tZone, ##class(HR.Humidity.Cycle).#KPINAME)
        While tRS.%Next() { Do tObj.openIssueUids.%Push(tRS.%GetData(1)) }
        Do tOut.zones.%Push(tObj)
    }
    Write tOut.%ToJSON()
    Quit $$$OK
}

ClassMethod Run() As %Status
{
    // A run rewrites zone data and issues; read-only API users must not trigger it.
    If '$System.Security.Check("%Admin_Manage", "USE") Quit ..Fail("403 Forbidden", "humidity run requires %Admin_Manage:USE")
    Set tAsOf = %request.Get("asOf")
    If (tAsOf '= ""), '##class(HR.Humidity.Model).IsIso(tAsOf) Quit ..Fail("400 Bad Request", "asOf must be YYYY-MM-DDTHH:MM:SSZ")
    Set tSC = ##class(HR.Humidity.Cycle).Run(tAsOf, .tResult)
    // Full status goes to the Interoperability event log (Ens_Util.Log); the client gets a stable text only.
    If $$$ISERR(tSC) Do ##class(Ens.Util.Log).LogStatus($ClassName(), "Run", tSC)  Quit ..Fail("500 Internal Server Error", "humidity cycle failed; see server log")
    Write tResult.%ToJSON()
    Quit $$$OK
}

}
