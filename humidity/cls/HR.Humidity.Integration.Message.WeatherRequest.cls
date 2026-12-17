/// One weather CSV line (request message of the weather integration).
Class HR.Humidity.Integration.Message.WeatherRequest Extends Ens.Request
{

Property locationId As %String;

Property validAt As %String;

Property kind As %String;

Property issuedAt As %String;

Property temperatureC As %Numeric(SCALE = 1);

Property relativeHumidityPct As %Numeric(SCALE = 1);

Property dewPointC As %Numeric(SCALE = 1);

Property source As %String;

Property scenario As %String;

}
