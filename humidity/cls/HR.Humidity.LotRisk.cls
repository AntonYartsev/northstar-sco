/// Per-cycle humidity risk of one inventory lot. SYNTHETIC: derived from the
/// assumption-based zone model in HR.Humidity.Model, not from sensor data.
Class HR.Humidity.LotRisk Extends %Persistent
{

/// Cycle time this result belongs to (ISO UTC).
Property asOf As %String(MAXLEN = 20) [ Required ];

/// SC.Data.ProductInventory uid.
Property lotUid As %String(MAXLEN = 64) [ Required ];

Property productId As %String(MAXLEN = 64);

/// Risk category used for the limits (see HR.Humidity.Model).
Property category As %String(MAXLEN = 32);

Property zoneId As %String(MAXLEN = 16);

Property risk As %String(VALUELIST = ",ok,watch,alert") [ Required ];

/// Current zone relative humidity, %.
Property rh As %Numeric(SCALE = 1);

/// Limit value: RH % (limitType RH>) or dew-point margin in C (limitType MARGIN<).
Property limitValue As %Numeric(SCALE = 1);

/// RH> | MARGIN< | NONE
Property limitType As %String(MAXLEN = 8);

/// Current value of the limited metric (zone RH, or zone temp minus indoor dew point).
Property metric As %Numeric(SCALE = 1);

/// Hours from asOf to the first breaching reading: 0 = breach now (alert),
/// >0 = first forecast breach (watch), empty = no breach within the horizon.
Property horizonH As %Numeric(SCALE = 1);

Property synthetic As %Boolean [ InitialExpression = 1 ];

Property generatorVersion As %String(MAXLEN = 64) [ InitialExpression = {##class(HR.Humidity.Model).#GENERATORVERSION} ];

Index Key On (asOf, lotUid) [ Unique ];

Index ZoneIdx On (asOf, zoneId);

/// Last completed (published) cycle: model, cube and issues all reflect it.
/// Set by HR.Humidity.Cycle.Run only after the issue update succeeds.
ClassMethod Current() As %String
{
    Quit $Get(^HR.Humidity.Current)
}

/// Cycle the cube is (being) built from; set by HR.Humidity.Cycle.Run before the build.
ClassMethod CubeAsOf() As %String
{
    Quit $Get(^HR.Humidity.CubeAsOf)
}

/// Cube level source: zone of a lot in the current cycle.
ClassMethod ZoneOf(pLotUid As %String) As %String
{
    Set tRow = ..KeyOpen(..CubeAsOf(), pLotUid)
    Quit $Select($IsObject(tRow): tRow.zoneId, 1: "")
}

/// Cube level source: risk (ok/watch/alert) of a lot in the current cycle.
ClassMethod RiskOf(pLotUid As %String) As %String
{
    Set tRow = ..KeyOpen(..CubeAsOf(), pLotUid)
    Quit $Select($IsObject(tRow): tRow.risk, 1: "")
}

}
