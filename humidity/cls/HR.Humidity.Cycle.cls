/// One humidity cycle: model -> cube rebuild -> SCO issue update.
Class HR.Humidity.Cycle
{

/// Name of the SCO issue KPI (created by install.sh).
Parameter KPINAME = "HRHumidityAlert";

Parameter CUBENAME = "HRHumidity";

/// Run one cycle for pAsOf (default: latest issuedAt in HR.Humidity.Weather).
/// pResult: {"asOf", "kpiissues": {totalImpactedRecords,newIssue,existIssue,closedIssue}}
ClassMethod Run(pAsOf As %String = "", Output pResult As %DynamicObject) As %Status
{
    Set tSC = $$$OK, tLocked = 0
    Try {
        Lock +^HR.Humidity.Lock:60
        If '$Test Throw ##class(%Exception.General).%New("Busy", 5001, , "another humidity cycle is running")
        Set tLocked = 1
        If pAsOf = "" Set pAsOf = ##class(HR.Humidity.Model).LatestIssuedAt()
        If pAsOf = "" Throw ##class(%Exception.General).%New("NoWeather", 5001, , "no weather data in HR.Humidity.Weather")

        // Unpublish until the whole cycle succeeds. Current is cleared for any asOf:
        // this cycle changes shared issue state, so a failure must not leave an older
        // cycle published next to issues that no longer match it.
        Kill ^HR.Humidity.Done(pAsOf), ^HR.Humidity.Current
        $$$ThrowOnError(##class(HR.Humidity.Model).Compute(pAsOf))
        Set ^HR.Humidity.CubeAsOf = pAsOf
        $$$ThrowOnError(##class(%DeepSee.Utils).%BuildCube(..#CUBENAME, 0, 0))

        Set tKpi = ##class(SC.Core.Analytics.KPI.KpiDefinition).nameIDXOpen(..#KPINAME)
        If '$IsObject(tKpi) Throw ##class(%Exception.General).%New("NoKpi", 5001, , "KPI " _ ..#KPINAME _ " not found; run install.sh")
        // Workaround for SCO CE 2026.1-1.7.3 defect: KpiIssueUtil.checkKpiIssueExist
        // returns 1 for closed (noLongerValid) issues, blocking re-creation on a later storm.
        Do ..ReopenRecurringIssues(pAsOf)
        $$$ThrowOnError(##class(SC.Core.Util.KpiIssueUtil).updateIssuesForKpi(tKpi, .tTotal, .tNew, .tExist, .tClosed))
        // Publish only now: model, cube and issues reflect pAsOf.
        Set ^HR.Humidity.Done(pAsOf) = 1, ^HR.Humidity.Current = pAsOf

        Set pResult = {"asOf": (pAsOf), "kpiissues": {"totalImpactedRecords": (+$Get(tTotal)), "newIssue": (+$Get(tNew)), "existIssue": (+$Get(tExist)), "closedIssue": (+$Get(tClosed))}}
    } Catch ex {
        Set tSC = ex.AsStatus()
    }
    If tLocked Lock -^HR.Humidity.Lock
    Quit tSC
}

/// Reopen the prior HRHumidityAlert issue of a lot that is in alert again and has no
/// active HRHumidityAlert issue. KpiIssueUtil then counts it as existing.
/// Only the lot's latest issue (highest ID) is a candidate, and only if it was closed
/// automatically (resolutionType = noLongerValid): an operator's manual closure is kept.
/// Same issue uid is kept; no SC_Data.Issue row is deleted.
ClassMethod ReopenRecurringIssues(pAsOf As %String) [ Private ]
{
    Set tKpi = ..#KPINAME
    Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT i.ID FROM SC_Data.Issue i JOIN HR_Humidity.LotRisk r ON r.lotUid = i.impactedObjectId WHERE r.asOf = ? AND r.risk = 'alert' AND i.triggerObjectId = ? AND i.status = 'closed' AND i.resolutionType = 'noLongerValid' AND NOT EXISTS (SELECT 1 FROM SC_Data.Issue o WHERE o.triggerObjectId = ? AND o.impactedObjectId = i.impactedObjectId AND o.status <> 'closed') AND i.ID = (SELECT MAX(m.ID) FROM SC_Data.Issue m WHERE m.triggerObjectId = ? AND m.impactedObjectId = i.impactedObjectId)", pAsOf, tKpi, tKpi, tKpi)
    While tRS.%Next() {
        Set tIssue = ##class(SC.Data.Issue).%OpenId(tRS.%GetData(1))
        Continue:'$IsObject(tIssue)
        Set tIssue.status = "open", tIssue.resolutionType = "", tIssue.closeTime = ""
        Set tIssue.lastUpdatedTime = $ZDateTime($ZTimeStamp, 3, 1, 3)
        $$$ThrowOnError(tIssue.%Save())
    }
}

}
