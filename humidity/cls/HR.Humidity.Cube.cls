/// Cube over SC.Data.ProductInventory that carries the SYNTHETIC humidity zone and
/// risk of every lot (from HR.Humidity.LotRisk, current cycle). The source class MUST
/// stay SC.Data.ProductInventory: SCO maps KPI listing rows back to inventory lots by
/// the cube fact source %ID. Rebuilt by HR.Humidity.Cycle.Run every cycle.
Class HR.Humidity.Cube Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.ProductInventory, HR.Humidity.LotRisk), ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="HRHumidity" displayName="HRHumidity" description="Humidity zone and risk per inventory lot (synthetic zone model)" disabled="false" abstract="false" sourceClass="SC.Data.ProductInventory" namedFactNums="false" countMeasureName="%COUNT" bucketSize="8" bitmapChunkInMemory="false" defaultListing="HRHumidityListing" precompute="0" disableListingGroups="false" enableSqlRestrict="false">
  <dimension name="zone" displayName="Zone" description="Warehouse zone (synthetic)" disabled="false" hasAll="false" allCaption="All zone" allDisplayName="zone" type="data" hidden="false" showHierarchies="default">
    <hierarchy name="H1" disabled="false" hidden="false">
      <level name="zone" displayName="Zone" disabled="false" sourceExpression="##class(HR.Humidity.LotRisk).ZoneOf(%source.uid)" list="false" nullReplacement="Unmapped" useDisplayValue="true" useAsFilter="true" hidden="false" factNumber="2">
      </level>
    </hierarchy>
  </dimension>
  <dimension name="risk" displayName="Humidity risk" description="ok / watch / alert (synthetic)" disabled="false" hasAll="false" allCaption="All risk" allDisplayName="risk" type="data" hidden="false" showHierarchies="default">
    <hierarchy name="H1" disabled="false" hidden="false">
      <level name="risk" displayName="Risk" disabled="false" sourceExpression="##class(HR.Humidity.LotRisk).RiskOf(%source.uid)" list="false" nullReplacement="Unmapped" useDisplayValue="true" useAsFilter="true" hidden="false" factNumber="3">
      </level>
    </hierarchy>
  </dimension>
  <measure name="quantity" displayName="Quantity" disabled="false" sourceProperty="quantity" aggregate="SUM" type="number" hidden="false" searchable="false">
  </measure>
  <listing name="HRHumidityListing" disabled="false" listingType="table" fieldList="uid,productId,quantity">
  </listing>
</cube>
}

Parameter DOMAIN;

}
