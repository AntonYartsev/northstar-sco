/// SYNTHETIC warehouse zone humidity model for Holiday Rush Task 3.
/// Every number below is an ASSUMPTION, not a measurement. Deterministic: same
/// weather + same lots give the same result (no random numbers).
///
/// Indoor dew point = baseline + draftFactor * (outdoor dew point - baseline)
/// Zone RH = Magnus(indoor dew point, zone setpoint temperature)
/// Lot risk: alert = current reading breaches the category limit;
///           watch = only the 48 h forecast breaches; ok = no breach.
Class HR.Humidity.Model Extends %RegisteredObject
{

Parameter GENERATORVERSION = "hr-humidity-synthetic-1";

/// The one warehouse this model covers.
Parameter WAREHOUSE = "LOC-WARE-001";

/// Indoor baseline dew point, C (assumption).
Parameter BASELINEDEW = 2;

/// Forecast horizon, hours.
Parameter HORIZONH = 48;

/// Magnus constants (Sonntag 1990).
Parameter MAGNUSB = 17.62;

Parameter MAGNUSC = 243.12;

/// zoneId:draftFactor:setpointC (assumptions)
Parameter ZONES = "Z-DOCK:0.8:12,Z-BULK:0.4:16,Z-PICK:0.3:18,Z-PACK:0.2:19";

/// risk category : zone. Categories not listed go to DEFAULTZONE.
Parameter CATEGORYZONES = "Chocolate:Z-DOCK,Beverage:Z-DOCK,Candy:Z-BULK,Nuts:Z-BULK,Cookies:Z-PICK,Snacks:Z-PICK,Packaging:Z-PACK";

Parameter DEFAULTZONE = "Z-BULK";

/// category : limit type : limit (assumptions).
/// RH = breach when zone RH % > limit; MARGIN = breach when (zone temp - indoor dew point) < limit C.
Parameter LIMITS = "Candy:RH:40,Cookies:RH:50,Nuts:RH:65,Chocolate:MARGIN:3,Snacks:RH:50,Beverage:RH:50,Packaging:NONE:0";

// ---- time helpers (ISO UTC <-> seconds) ----

ClassMethod IsoToSec(pIso As %String) As %Integer
{
    Set tH = $ZDATETIMEH($Translate($Extract(pIso, 1, 19), "T", " "), 3)
    Quit ($Piece(tH, ",", 1) * 86400) + $Piece(tH, ",", 2)
}

ClassMethod SecToIso(pSec As %Integer) As %String
{
    Quit $Translate($ZDATETIME((pSec \ 86400) _ "," _ (pSec # 86400), 3), " ", "T") _ "Z"
}

ClassMethod IsIso(pIso As %String) As %Boolean
{
    Quit $Match(pIso, "^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
}

// ---- zone / category tables ----

ClassMethod ZoneIds() As %List
{
    Set tList = ""
    For i = 1:1:$Length(..#ZONES, ",") {
        Set tList = tList _ $ListBuild($Piece($Piece(..#ZONES, ",", i), ":", 1))
    }
    Quit tList
}

/// pPos: 2 = draftFactor, 3 = setpointC
ClassMethod ZoneAttr(pZone As %String, pPos As %Integer) As %String
{
    For i = 1:1:$Length(..#ZONES, ",") {
        Set tRec = $Piece(..#ZONES, ",", i)
        If $Piece(tRec, ":", 1) = pZone Quit
    }
    Quit $Piece(tRec, ":", pPos)
}

/// Risk category of a product: the product category, except CrunchCo "Gift Basket"
/// products, which use their product family (family "Mixed" counts as Snacks).
/// Case-insensitive. Unknown products get "Unknown" (no limit, DEFAULTZONE).
ClassMethod CategoryOf(pProductId As %String) As %String
{
    Set tCat = "", tFam = ""
    &sql(SELECT productCategory, productFamily INTO :tCat, :tFam FROM SC_Data.Product WHERE uid = :pProductId)
    Set tCat = $ZConvert($ZStrip(tCat, "<>W"), "U")
    Set tFam = $ZConvert($ZStrip(tFam, "<>W"), "U")
    If tCat = "GIFT BASKET" Set tCat = $Case(tFam, "MIXED": "SNACKS", : tFam)
    Quit $Case(tCat, "CANDY": "Candy", "COOKIES": "Cookies", "NUTS": "Nuts", "CHOCOLATE": "Chocolate", "SNACKS": "Snacks", "BEVERAGE": "Beverage", "PACKAGING": "Packaging", : "Unknown")
}

ClassMethod ZoneOfCategory(pCategory As %String) As %String
{
    For i = 1:1:$Length(..#CATEGORYZONES, ",") {
        Set tRec = $Piece(..#CATEGORYZONES, ",", i)
        If $Piece(tRec, ":", 1) = pCategory Quit
    }
    Quit $Select($Piece(tRec, ":", 1) = pCategory: $Piece(tRec, ":", 2), 1: ..#DEFAULTZONE)
}

/// pPos: 2 = limit type, 3 = limit value. Unknown category: NONE / 0.
ClassMethod LimitAttr(pCategory As %String, pPos As %Integer) As %String
{
    For i = 1:1:$Length(..#LIMITS, ",") {
        Set tRec = $Piece(..#LIMITS, ",", i)
        If $Piece(tRec, ":", 1) = pCategory Quit
    }
    If $Piece(tRec, ":", 1) '= pCategory Quit $Select(pPos = 2: "NONE", 1: 0)
    Quit $Piece(tRec, ":", pPos)
}

// ---- physics ----

/// Indoor state of a zone for one outdoor dew point. All values rounded to 0.1.
ClassMethod ZoneState(pZone As %String, pOutDewC As %Numeric, Output pTempC, Output pDewC, Output pRH, Output pMarginC)
{
    Set tB = ..#MAGNUSB, tC = ..#MAGNUSC
    Set pTempC = ..ZoneAttr(pZone, 3)
    Set tDew = ..#BASELINEDEW + (..ZoneAttr(pZone, 2) * (pOutDewC - ..#BASELINEDEW))
    Set pDewC = $Normalize(tDew, 1)
    Set tRH = 100 * $ZExp((tB * pDewC / (tC + pDewC)) - (tB * pTempC / (tC + pTempC)))
    Set pRH = $Normalize($Select(tRH > 100: 100, 1: tRH), 1)
    Set pMarginC = $Normalize(pTempC - pDewC, 1)
}

ClassMethod Breach(pLimitType As %String, pLimit As %Numeric, pRH As %Numeric, pMarginC As %Numeric) As %Boolean
{
    If pLimitType = "RH" Quit pRH > pLimit
    If pLimitType = "MARGIN" Quit pMarginC < pLimit
    Quit 0
}

// ---- cycle computation ----

/// Latest weather cycle (issuedAt) for the warehouse, or "".
ClassMethod LatestIssuedAt() As %String
{
    Set tWh = ..#WAREHOUSE, tMax = ""
    &sql(SELECT MAX(issuedAt) INTO :tMax FROM HR_Humidity.Weather WHERE locationId = :tWh)
    Quit tMax
}

/// True when a cycle for this asOf completed (model, cube and issues), see HR.Humidity.Cycle.Run.
ClassMethod IsComputed(pAsOf As %String) As %Boolean
{
    Quit ''$Data(^HR.Humidity.Done(pAsOf))
}

/// Compute zone readings and lot risks for pAsOf and store them (replaces any
/// earlier result for the same asOf). Does not touch the cube or issues.
ClassMethod Compute(pAsOf As %String) As %Status
{
    Set tSC = $$$OK
    Try {
        Set tWh = ..#WAREHOUSE
        If '..IsIso(pAsOf) Throw ##class(%Exception.General).%New("BadAsOf", 5001, , "asOf must be YYYY-MM-DDTHH:MM:SSZ")

        // Latest observation at or before asOf.
        Set tObsAt = "", tObsT = "", tObsD = ""
        &sql(SELECT TOP 1 validAt, temperatureC, dewPointC INTO :tObsAt, :tObsT, :tObsD
             FROM HR_Humidity.Weather
             WHERE locationId = :tWh AND kind = 'observation' AND validAt <= :pAsOf
             ORDER BY validAt DESC, issuedAt DESC)
        If SQLCODE'=0 Throw ##class(%Exception.General).%New("NoObservation", 5001, , "no observation at or before " _ pAsOf)

        // Forecast of the latest cycle issued at or before asOf, next HORIZONH hours.
        Set tFcIssued = ""
        &sql(SELECT MAX(issuedAt) INTO :tFcIssued FROM HR_Humidity.Weather
             WHERE locationId = :tWh AND kind = 'forecast' AND issuedAt <= :pAsOf)
        Set tEndIso = ..SecToIso(..IsoToSec(pAsOf) + (..#HORIZONH * 3600))

        &sql(DELETE FROM HR_Humidity.ZoneReading WHERE asOf = :pAsOf)
        &sql(DELETE FROM HR_Humidity.LotRisk WHERE asOf = :pAsOf)

        // Zone readings: one current + forecast rows per zone.
        Set tZones = ..ZoneIds()
        For z = 1:1:$ListLength(tZones) {
            Set tZone = $List(tZones, z)
            Do ..ZoneState(tZone, tObsD, .tTemp, .tDew, .tRH, .tMargin)
            Do ..SaveReading(pAsOf, tZone, "observation", tObsAt, tObsT, tObsD, tTemp, tDew, tRH, tMargin)
            Set tCur(tZone) = $ListBuild(tRH, tMargin)
            Set tFcN(tZone) = 0
        }
        If tFcIssued '= "" {
            Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT validAt, temperatureC, dewPointC FROM HR_Humidity.Weather WHERE locationId = ? AND kind = 'forecast' AND issuedAt = ? AND validAt > ? AND validAt <= ? ORDER BY validAt", tWh, tFcIssued, pAsOf, tEndIso)
            If tRS.%SQLCODE < 0 Throw ##class(%Exception.General).%New("SQL", 5001, , tRS.%Message)
            While tRS.%Next() {
                Set tValid = tRS.%GetData(1), tFT = tRS.%GetData(2), tFD = tRS.%GetData(3)
                Set tAhead = $Normalize((..IsoToSec(tValid) - ..IsoToSec(pAsOf)) / 3600, 1)
                For z = 1:1:$ListLength(tZones) {
                    Set tZone = $List(tZones, z)
                    Do ..ZoneState(tZone, tFD, .tTemp, .tDew, .tRH, .tMargin)
                    Do ..SaveReading(pAsOf, tZone, "forecast", tValid, tFT, tFD, tTemp, tDew, tRH, tMargin)
                    Set tFcN(tZone) = tFcN(tZone) + 1
                    Set tFc(tZone, tFcN(tZone)) = $ListBuild(tAhead, tRH, tMargin)
                }
            }
        }

        // Lot risks.
        Set tRS = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, productId FROM SC_Data.ProductInventory WHERE siteLocationId = ?", tWh)
        If tRS.%SQLCODE < 0 Throw ##class(%Exception.General).%New("SQL", 5001, , tRS.%Message)
        While tRS.%Next() {
            Set tUid = tRS.%GetData(1), tProd = tRS.%GetData(2)
            If '$Data(tCatOf(tProd)) Set tCatOf(tProd) = ..CategoryOf(tProd)
            Set tCat = tCatOf(tProd), tZone = ..ZoneOfCategory(tCat)
            Set tLType = ..LimitAttr(tCat, 2), tLimit = ..LimitAttr(tCat, 3)
            Set tCurRH = $List(tCur(tZone), 1), tCurMargin = $List(tCur(tZone), 2)

            Set tRisk = "ok", tHorizon = ""
            If ..Breach(tLType, tLimit, tCurRH, tCurMargin) {
                Set tRisk = "alert", tHorizon = 0
            } Else {
                For n = 1:1:tFcN(tZone) {
                    If ..Breach(tLType, tLimit, $List(tFc(tZone, n), 2), $List(tFc(tZone, n), 3)) {
                        Set tRisk = "watch", tHorizon = $List(tFc(tZone, n), 1)
                        Quit
                    }
                }
            }
            Set tRow = ##class(HR.Humidity.LotRisk).%New()
            Set tRow.asOf = pAsOf, tRow.lotUid = tUid, tRow.productId = tProd, tRow.category = tCat
            Set tRow.zoneId = tZone, tRow.risk = tRisk, tRow.rh = tCurRH, tRow.limitValue = tLimit
            Set tRow.limitType = $Select(tLType = "RH": "RH>", tLType = "MARGIN": "MARGIN<", 1: "NONE")
            Set tRow.metric = $Select(tLType = "MARGIN": tCurMargin, 1: tCurRH)
            Set tRow.horizonH = tHorizon
            Set tSC = tRow.%Save()
            If $$$ISERR(tSC) Quit
        }
    } Catch ex {
        Set tSC = ex.AsStatus()
    }
    Quit tSC
}

ClassMethod SaveReading(pAsOf, pZone, pKind, pValid, pOutT, pOutD, pTemp, pDew, pRH, pMargin) [ Private ]
{
    Set tRow = ##class(HR.Humidity.ZoneReading).%New()
    Set tRow.asOf = pAsOf, tRow.zoneId = pZone, tRow.kind = pKind, tRow.validAt = pValid
    Set tRow.outdoorTempC = pOutT, tRow.outdoorDewC = pOutD, tRow.zoneTempC = pTemp
    Set tRow.indoorDewC = pDew, tRow.zoneRH = pRH, tRow.marginC = pMargin
    $$$ThrowOnError(tRow.%Save())
}

}
