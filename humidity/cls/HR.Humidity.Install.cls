/// Installer helpers called by humidity/install.sh. All methods are idempotent.
Class HR.Humidity.Install
{

Parameter PRODUCTION = "SC.Core.BP.SCDefaultProduction";

/// Register the weather integration hosts on the running production (Workbench
/// style: Ens.Config.Item object API, %Save, UpdateProduction; BP first, BS last).
ClassMethod Production() As %Status
{
    Set tSC = ..AddItem("HR.Humidity.Integration.BP.WeatherProcess")
    If $$$ISOK(tSC) Set tSC = ..AddItem("HR.Humidity.Integration.BS.WeatherService")
    Quit tSC
}

ClassMethod AddItem(pName As %String) As %Status
{
    Set tProd = ##class(Ens.Config.Production).%OpenId(..#PRODUCTION)
    If '$IsObject(tProd) Quit $$$ERROR($$$GeneralError, "production not found: " _ ..#PRODUCTION)
    Set tItem = tProd.FindItemByConfigName(pName)
    Set tExisted = $IsObject(tItem)
    If 'tExisted {
        Set tItem = ##class(Ens.Config.Item).%New()
        Set tItem.Name = pName, tItem.ClassName = pName, tItem.PoolSize = 1, tItem.Enabled = 1
        Do tProd.Items.Insert(tItem)
    } Else {
        Set tItem.ClassName = pName, tItem.Enabled = 1
    }
    Set tSC = tProd.%Save()
    If $$$ISERR(tSC) Quit tSC
    Set tSC = ##class(Ens.Director).UpdateProduction(30)
    If $$$ISERR(tSC) Quit tSC
    // Recompiled host code is only picked up after a restart of that item.
    If tExisted {
        Set tSC = ##class(Ens.Director).EnableConfigItem(pName, 0, 1)
        If $$$ISOK(tSC) Set tSC = ##class(Ens.Director).EnableConfigItem(pName, 1, 1)
    }
    Quit tSC
}

/// REST web app /api/hr/humidity -> HR.Humidity.API (password auth, namespace SC).
ClassMethod WebApp() As %Status
{
    New $Namespace
    Set $Namespace = "%SYS"
    Set tName = "/api/hr/humidity"
    If ##class(Security.Applications).Exists(tName) {
        Set tSC = ##class(Security.Applications).Get(tName, .tProps)
        If $$$ISERR(tSC) Quit tSC
    }
    Set tProps("NameSpace") = "SC", tProps("DispatchClass") = "HR.Humidity.API"
    Set tProps("AutheEnabled") = 32, tProps("Enabled") = 1
    If ##class(Security.Applications).Exists(tName) {
        Quit ##class(Security.Applications).Modify(tName, .tProps)
    }
    Quit ##class(Security.Applications).Create(tName, .tProps)
}

/// Build the cube once so the KPI can be created before the first weather file.
ClassMethod Cube() As %Status
{
    Quit ##class(%DeepSee.Utils).%BuildCube(##class(HR.Humidity.Cycle).#CUBENAME, 0, 0)
}

}
