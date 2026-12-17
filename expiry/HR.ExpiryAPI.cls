/// Task 2: next-expiring eligible lot for a product.
/// Eligible: quantity > 0 and expirationDate >= asOf + 21 days.
/// Lot id = ProductInventory.uid (CrunchCo data has no lotNumber).
Class HR.ExpiryAPI Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

/// Contest "today" (Dec 11, 2026); override with ?asOf=
Parameter DEFAULTASOF = "2026-12-11 00:00:00";

Parameter WINDOWDAYS = 21;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/next-lot/:productId" Method="GET" Call="NextLot"/>
</Routes>
}

ClassMethod NextLot(productId As %String) As %Status
{
	set asOf = $get(%request.Data("asOf",1), ..#DEFAULTASOF)
	if $length(asOf)=10 set asOf = asOf_" 00:00:00"
	set h = $zdatetimeh(asOf, 3, 1, , , , , , , "")
	if h="" quit ..Reply(400, {"error":"asOf must be YYYY-MM-DD or YYYY-MM-DD HH:MM:SS", "asOf":(asOf)})
	set cutoff = $zdatetime(($piece(h,",")+..#WINDOWDAYS)_","_$piece(h,",",2), 3)

	set sql = "SELECT TOP 1 uid, productId, siteLocationId, expirationDate, quantity, quantityUom"
		_" FROM SC_Data.ProductInventory WHERE productId = ? AND quantity > 0 AND expirationDate >= ?"
	set args = 2, args(1) = productId, args(2) = cutoff
	set locationId = $get(%request.Data("locationId",1))
	if locationId'="" set sql = sql_" AND siteLocationId = ?", args = 3, args(3) = locationId
	set rs = ##class(%SQL.Statement).%ExecDirect(, sql_" ORDER BY expirationDate, uid", args...)
	if rs.%SQLCODE<0 {
		// SQL details go to messages.log only, never to the client
		do ##class(%SYS.System).WriteToConsoleLog("HR.ExpiryAPI SQLCODE="_rs.%SQLCODE_" "_rs.%Message, , 2)
		quit ..Reply(500, {"error":"internal error"})
	}

	set result = {"productId":(productId), "asOf":($zdatetime(h,3)), "cutoff":(cutoff)}
	if locationId'="" set result.locationId = locationId
	if 'rs.%Next() {
		set result.error = "no eligible lot"
		quit ..Reply(404, result)
	}
	set result.lot = {
		"lotId":(rs.uid), "siteLocationId":(rs.siteLocationId), "expirationDate":(rs.expirationDate),
		"quantity":(+rs.quantity), "quantityUom":(rs.quantityUom)
	}
	quit ..Reply(200, result)
}

ClassMethod Reply(status As %Integer, body As %DynamicObject) As %Status
{
	set %response.Status = $case(status, 200:"200 OK", 400:"400 Bad Request", 404:"404 Not Found", :"500 Internal Server Error")
	write body.%ToJSON()
	quit $$$OK
}

}
