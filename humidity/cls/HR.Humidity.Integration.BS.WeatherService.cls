/// Picks up weather_*.csv files, sends each line to the BPL, archives the file and,
/// once per stored file, runs one humidity cycle (HR.Humidity.Cycle.Run).
Class HR.Humidity.Integration.BS.WeatherService Extends Ens.BusinessService
{

Parameter ADAPTER = "EnsLib.File.InboundAdapter";

Method OnInit() As %Status
{
    Set ..Adapter.FilePath = "/external/hr-weather/in"
    Set ..Adapter.FileSpec = "weather_*.csv"
    Set ..Adapter.ArchivePath = "/external/hr-weather/done"
    Set ..Adapter.DeleteFromServer = 1
    Set ..Adapter.ConfirmComplete = 0
    Set ..Adapter.CallInterval = 2
    Quit $$$OK
}

Method OnProcessInput(pInput As %FileCharacterStream, Output pOutput As %RegisteredObject) As %Status
{
    Set tSC = $$$OK
    Set tResponse = ""
    Set tOk = 0, tFailed = 0, tAsOf = "", tLoc = ""
    Try {
        Set pInput.LineTerminator = $Char(10)
        While 'pInput.AtEnd {
            Set tLine = $ZStrip(pInput.ReadLine(), "<>WC")
            Continue:tLine=""
            If '$Data(tHeaderMap) {
                For i=1:1:$Length(tLine, ",") {
                    Set tCol = $ZStrip($Piece(tLine, ",", i), "<>WC")
                    Set:tCol'="" tHeaderMap(tCol) = i
                }
                For tName = "locationId","validAt","kind","issuedAt","temperatureC","relativeHumidityPct","dewPointC","source","scenario" {
                    If '$Data(tHeaderMap(tName)) { Set tSC = $$$ERROR($$$GeneralError, "column '"_tName_"' not found in header")  Quit }
                }
                Quit:$$$ISERR(tSC)
                Continue
            }
            Set tRequest = ##class(HR.Humidity.Integration.Message.WeatherRequest).%New()
            Set tRequest.locationId = $ZStrip($Piece(tLine, ",", tHeaderMap("locationId")), "<>WC")
            Set tRequest.validAt = $ZStrip($Piece(tLine, ",", tHeaderMap("validAt")), "<>WC")
            Set tRequest.kind = $ZStrip($Piece(tLine, ",", tHeaderMap("kind")), "<>WC")
            Set tRequest.issuedAt = $ZStrip($Piece(tLine, ",", tHeaderMap("issuedAt")), "<>WC")
            Set tRequest.temperatureC = $ZStrip($Piece(tLine, ",", tHeaderMap("temperatureC")), "<>WC")
            Set tRequest.relativeHumidityPct = $ZStrip($Piece(tLine, ",", tHeaderMap("relativeHumidityPct")), "<>WC")
            Set tRequest.dewPointC = $ZStrip($Piece(tLine, ",", tHeaderMap("dewPointC")), "<>WC")
            Set tRequest.source = $ZStrip($Piece(tLine, ",", tHeaderMap("source")), "<>WC")
            Set tRequest.scenario = $ZStrip($Piece(tLine, ",", tHeaderMap("scenario")), "<>WC")
            Set tSC = ..SendRequestSync("HR.Humidity.Integration.BP.WeatherProcess", tRequest, .tResponse)
            If $$$ISOK(tSC) { Set tOk = tOk + 1 } Else { Set tFailed = tFailed + 1 }
            Quit:$$$ISERR(tSC)
            Set tLoc = tRequest.locationId
            Set:tRequest.issuedAt]tAsOf tAsOf = tRequest.issuedAt
        }
        Set:($IsObject(tResponse)) pOutput = tResponse
    } Catch ex {
        Set tSC = ex.AsStatus()
    }
    // One humidity cycle per fully stored warehouse file.
    If $$$ISOK(tSC), tOk, (tLoc = ##class(HR.Humidity.Model).#WAREHOUSE) {
        Set tCycleSC = ##class(HR.Humidity.Cycle).Run(tAsOf, .tResult)
        If $$$ISOK(tCycleSC) {
            Do ##class(Ens.Util.Log).LogInfo($classname(), "OnProcessInput", "Humidity cycle "_tAsOf_" "_tResult.%ToJSON())
        } Else {
            Do ##class(Ens.Util.Log).LogError($classname(), "OnProcessInput", "Humidity cycle "_tAsOf_" failed - "_$System.Status.GetErrorText(tCycleSC))
        }
    }
    Quit tSC
}

}
