/// Per-cycle indoor reading of a warehouse zone. SYNTHETIC: computed from the
/// outdoor weather with the assumption-based model in HR.Humidity.Model.
Class HR.Humidity.ZoneReading Extends %Persistent
{

Property asOf As %String(MAXLEN = 20) [ Required ];

Property zoneId As %String(MAXLEN = 16) [ Required ];

/// observation = latest observation at or before asOf; forecast = next 48 h.
Property kind As %String(VALUELIST = ",observation,forecast") [ Required ];

Property validAt As %String(MAXLEN = 20) [ Required ];

Property outdoorTempC As %Numeric(SCALE = 1);

Property outdoorDewC As %Numeric(SCALE = 1);

/// Zone setpoint temperature (assumption).
Property zoneTempC As %Numeric(SCALE = 1);

Property indoorDewC As %Numeric(SCALE = 1);

Property zoneRH As %Numeric(SCALE = 1);

/// zoneTempC - indoorDewC (condensation margin).
Property marginC As %Numeric(SCALE = 1);

Property synthetic As %Boolean [ InitialExpression = 1 ];

Property generatorVersion As %String(MAXLEN = 64) [ InitialExpression = {##class(HR.Humidity.Model).#GENERATORVERSION} ];

Index Key On (asOf, zoneId, kind, validAt) [ Unique ];

}
