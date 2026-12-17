Class HR.Humidity.Integration.DTL.WeatherTransformation Extends Ens.DataTransformDTL [ DependsOn = (HR.Humidity.Integration.Message.WeatherRequest, HR.Humidity.Weather) ]
{

Parameter IGNOREMISSINGSOURCE = 1;

Parameter REPORTERRORS = 1;

XData DTL [ XMLNamespace = "http://www.intersystems.com/dtl" ]
{
<transform sourceClass='HR.Humidity.Integration.Message.WeatherRequest' targetClass='HR.Humidity.Weather' create='existing' language='objectscript' >
<assign value='source.locationId' property='target.locationId' action='set' />
<assign value='source.validAt' property='target.validAt' action='set' />
<assign value='source.kind' property='target.kind' action='set' />
<assign value='source.issuedAt' property='target.issuedAt' action='set' />
<assign value='source.temperatureC' property='target.temperatureC' action='set' />
<assign value='source.relativeHumidityPct' property='target.relativeHumidityPct' action='set' />
<assign value='source.dewPointC' property='target.dewPointC' action='set' />
<assign value='source.source' property='target.source' action='set' />
<assign value='source.scenario' property='target.scenario' action='set' />
</transform>
}

}
