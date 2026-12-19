import frappe
from frappe.utils import cint, flt

def execute(filters=None):
    filters = filters or {}
    from_date = filters.get("from_date")
    to_date = filters.get("to_date")

    columns = [
        {"label": "Trip ID", "fieldname": "name", "fieldtype": "Link", "options": "Fleet Trip", "width": 125},
        {"label": "Date", "fieldname": "trip_date", "fieldtype": "Date", "width": 95},
        {"label": "Vehicle", "fieldname": "reg_no", "fieldtype": "Data", "width": 110},
        {"label": "Route", "fieldname": "route", "fieldtype": "Link", "options": "Fleet Route", "width": 160},
        {"label": "KM Driven", "fieldname": "km_driven", "fieldtype": "Int", "width": 90},
        {"label": "Trip Revenue", "fieldname": "trip_revenue", "fieldtype": "Currency", "width": 125},
        {"label": "Fuel Cost", "fieldname": "fuel_cost_total", "fieldtype": "Currency", "width": 115},
        {"label": "Tolls & Allowances", "fieldname": "expenses_cost_total", "fieldtype": "Currency", "width": 135},
        {"label": "Total Trip Cost", "fieldname": "total_trip_cost", "fieldtype": "Currency", "width": 125},
        {"label": "Cost / KM", "fieldname": "cost_per_km", "fieldtype": "Currency", "width": 95},
        {"label": "Net Profit", "fieldname": "net_trip_profit", "fieldtype": "Currency", "width": 125},
        {"label": "Margin %", "fieldname": "trip_margin_pct", "fieldtype": "Percent", "width": 90},
    ]

    conds = ["t.trip_status != 'Cancelled'"]
    vals = {}
    if from_date:
        conds.append("t.trip_date >= %(from_date)s")
        vals["from_date"] = from_date
    if to_date:
        conds.append("t.trip_date <= %(to_date)s")
        vals["to_date"] = to_date

    rows = frappe.db.sql(f"""
        SELECT
            t.name, t.trip_date,
            COALESCE(v.registration_number, t.vehicle_unit) AS reg_no,
            t.route,
            COALESCE(NULLIF(t.actual_km_driven, 0), ROUND(t.optimized_distance_km)) AS km_driven,
            t.trip_revenue, t.fuel_cost_total, t.expenses_cost_total,
            t.total_trip_cost, t.cost_per_km, t.net_trip_profit, t.trip_margin_pct
        FROM `tabFleet Trip` t
        LEFT JOIN `tabVehicle Unit` v ON t.vehicle_unit = v.name
        WHERE {" AND ".join(conds)}
        ORDER BY t.trip_date DESC, t.name DESC
    """, vals, as_dict=True)

    tot_rev = sum(flt(r.trip_revenue) for r in rows)
    tot_cost = sum(flt(r.total_trip_cost) for r in rows)
    tot_profit = tot_rev - tot_cost

    summary = [
        {"value": tot_rev, "indicator": "Blue", "label": "Total Trip Revenue", "datatype": "Currency"},
        {"value": tot_cost, "indicator": "Orange", "label": "Total Fuel + Tolls + Allowances", "datatype": "Currency"},
        {"value": tot_profit, "indicator": "Green" if tot_profit >= 0 else "Red", "label": "Net Fleet Trip Profit", "datatype": "Currency"},
    ]
    return columns, rows, None, None, summary
