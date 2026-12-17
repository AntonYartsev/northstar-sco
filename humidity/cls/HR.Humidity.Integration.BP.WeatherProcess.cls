Class HR.Humidity.Integration.BP.WeatherProcess Extends Ens.BusinessProcessBPL [ ClassType = persistent ]
{

XData BPL [ XMLNamespace = "http://www.intersystems.com/bpl" ]
{
<process language='objectscript' request='HR.Humidity.Integration.Message.WeatherRequest' height='2000' width='2000' >
<sequence xend='200' yend='400' >
<scope name='Transform and save Weather' xpos='200' ypos='250' >
<code name='Transform and save' xpos='200' ypos='350' >
<![CDATA[
 Set tTarget = ##class(HR.Humidity.Weather).KeyOpen(request.locationId, request.issuedAt, request.kind, request.validAt)
 If '$IsObject(tTarget) { Set tTarget = ##class(HR.Humidity.Weather).%New() }
 Set status = ##class(HR.Humidity.Integration.DTL.WeatherTransformation).Transform(request, .tTarget)
 If $$$ISOK(status) { Set status = tTarget.%Save() }
 If $$$ISERR(status) { Throw ##class(%Exception.StatusException).CreateFromStatus(status) }
]]>
</code>
<faulthandlers>
<catchall xpos='200' ypos='450' >
<code name='Log skipped request' xpos='200' ypos='550' >
<![CDATA[
 Do ##class(Ens.Util.Log).LogError($classname(), "OnFailure", "Skipped request - "_$System.Status.GetErrorText(..%Context.%LastError))
]]>
</code>
</catchall>
</faulthandlers>
</scope>
</sequence>
</process>
}

}
