// Import-mode supplier report. Configure the AnalyticsOrigin text parameter.
// Credentials are configured in the approved connection, never in this query.
let
    Source = Json.Document(Web.Contents(AnalyticsOrigin, [RelativePath="api/hr/v1/analytics/supplier-report"])),
    Checked = if Source[schema] = "northstar.report.v1" and Source[mode] = "native" and Source[reportType] = "supplier-performance"
        then Source else error "Unexpected supplier report contract",
    Rows = Table.FromRecords(Checked[rows]),
    Typed = Table.TransformColumnTypes(Rows, {{"supplierId", type text}, {"supplierName", type text},
        {"onTime", Int64.Type}, {"eligible", Int64.Type}, {"nativeReportedPct", type number},
        {"preciseRatioPct", type number}, {"rowSource", type text}}, "en-US"),
    WithId = Table.AddColumn(Typed, "reportId", each Checked[reportId], type text),
    WithSource = Table.AddColumn(WithId, "classification", each Checked[classification], type text),
    WithAsOf = Table.AddColumn(WithSource, "asOf", each Checked[asOf], type nullable text),
    Result = Table.AddColumn(WithAsOf, "generatedAt", each Checked[generatedAt], type text)
in
    Result
