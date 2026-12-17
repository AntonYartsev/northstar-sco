/// Weather rows from the external weather feed (one row per CSV line).
/// Columns follow the fixed file contract: weather_<locationId>_<yyyymmddhh>.csv
/// Times are ISO UTC strings (YYYY-MM-DDTHH:MM:SSZ) so they sort as text.
Class HR.Humidity.Weather Extends %Persistent
{

Property locationId As %String(MAXLEN = 64) [ Required ];

Property validAt As %String(MAXLEN = 20) [ Required ];

Property kind As %String(VALUELIST = ",observation,forecast") [ Required ];

Property issuedAt As %String(MAXLEN = 20) [ Required ];

Property temperatureC As %Numeric(SCALE = 1);

Property relativeHumidityPct As %Numeric(SCALE = 1);

Property dewPointC As %Numeric(SCALE = 1);

Property source As %String(MAXLEN = 64);

Property scenario As %String(MAXLEN = 32);

/// Upsert key: one row per (location, cycle, kind, valid time).
Index Key On (locationId, issuedAt, kind, validAt) [ Unique ];

}
