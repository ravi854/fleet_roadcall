frappe.query_reports["Total Fleet Cost-Per-KM and Vehicle PnL"] = {
    filters: [
        { fieldname: "from_date", label: __("From Date"), fieldtype: "Date", default: frappe.datetime.month_start(), reqd: 1 },
        { fieldname: "to_date", label: __("To Date"), fieldtype: "Date", default: frappe.datetime.month_end(), reqd: 1 },
        {
            fieldname: "contract_type",
            label: __("Contract Coverage"),
            fieldtype: "Select",
            options: "\nFull Maintenance Lease (FML)\nStandard Maintenance Contract\nAd-Hoc / Spot Rate"
        }
    ]
};
