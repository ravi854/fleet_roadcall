import frappe
from frappe.utils import cint, flt

def execute(filters=None):
    filters = filters or {}
    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    contract_type = filters.get("contract_type")

    columns = [
        {"label": "Reg No", "fieldname": "reg_no", "fieldtype": "Data", "width": 105},
        {"label": "Vehicle Unit", "fieldname": "vehicle", "fieldtype": "Link", "options": "Vehicle Unit", "width": 135},
        {"label": "Make & Model", "fieldname": "make_model", "fieldtype": "Data", "width": 145},
        {"label": "Contract Type", "fieldname": "contract_type", "fieldtype": "Data", "width": 145},
        {"label": "KM Driven", "fieldname": "km_driven", "fieldtype": "Int", "width": 95},
        {"label": "Revenue (R)", "fieldname": "revenue", "fieldtype": "Currency", "width": 120},
        {"label": "Fuel (R)", "fieldname": "fuel_cost", "fieldtype": "Currency", "width": 110},
        {"label": "Workshop (R)", "fieldname": "workshop_cost", "fieldtype": "Currency", "width": 115},
        {"label": "Tyres & Batt (R)", "fieldname": "tyre_batt_cost", "fieldtype": "Currency", "width": 120},
        {"label": "3rd-Party Callout (R)", "fieldname": "callout_cost", "fieldtype": "Currency", "width": 130},
        {"label": "Tolls & Fines (R)", "fieldname": "tolls_fines_cost", "fieldtype": "Currency", "width": 120},
        {"label": "Total TCO (R)", "fieldname": "total_tco", "fieldtype": "Currency", "width": 125},
        {"label": "Total CPK (R/km)", "fieldname": "cpk", "fieldtype": "Currency", "width": 110},
        {"label": "Net Profit (R)", "fieldname": "net_profit", "fieldtype": "Currency", "width": 125},
        {"label": "Margin %", "fieldname": "margin_pct", "fieldtype": "Percent", "width": 90},
    ]

    veh_filters = {"ownership_type": ["!=", "Sold"]}
    if contract_type:
        veh_filters["contract_type"] = contract_type

    vehicles = frappe.get_all(
        "Vehicle Unit",
        filters=veh_filters,
        fields=["name", "registration_number", "make", "model", "contract_type"],
        order_by="registration_number asc, name asc"
    )
    if not vehicles:
        return columns, [], None, None, []

    # 1. Fuel Cost & KM from Fleet Fuel Log
    fuel_map = {}
    fuel_km_map = {}
    if frappe.db.exists("DocType", "Fleet Fuel Log"):
        f_conds = ["1=1"]
        f_vals = {}
        if from_date:
            f_conds.append("DATE(log_datetime) >= %(from_date)s")
            f_vals["from_date"] = from_date
        if to_date:
            f_conds.append("DATE(log_datetime) <= %(to_date)s")
            f_vals["to_date"] = to_date
        for r in frappe.db.sql(f"""
            SELECT vehicle_unit, COALESCE(SUM(total_fuel_cost), 0) AS f_cost, COALESCE(SUM(km_since_last_fill), 0) AS f_km
            FROM `tabFleet Fuel Log`
            WHERE {" AND ".join(f_conds)}
            GROUP BY vehicle_unit
        """, f_vals, as_dict=True):
            fuel_map[r.vehicle_unit] = flt(r.f_cost)
            fuel_km_map[r.vehicle_unit] = cint(r.f_km)

    # 2. Trip KM, Trip Revenue, Tolls & Driver Allowances from Fleet Trip
    trip_km_map = {}
    trip_rev_map = {}
    trip_exp_map = {}
    if frappe.db.exists("DocType", "Fleet Trip"):
        t_conds = ["trip_status != 'Cancelled'"]
        t_vals = {}
        if from_date:
            t_conds.append("trip_date >= %(from_date)s")
            t_vals["from_date"] = from_date
        if to_date:
            t_conds.append("trip_date <= %(to_date)s")
            t_vals["to_date"] = to_date
        for r in frappe.db.sql(f"""
            SELECT vehicle_unit,
                   COALESCE(SUM(COALESCE(NULLIF(actual_km_driven, 0), ROUND(optimized_distance_km))), 0) AS t_km,
                   COALESCE(SUM(trip_revenue), 0) AS t_rev,
                   COALESCE(SUM(expenses_cost_total), 0) AS t_exp
            FROM `tabFleet Trip`
            WHERE {" AND ".join(t_conds)}
            GROUP BY vehicle_unit
        """, t_vals, as_dict=True):
            trip_km_map[r.vehicle_unit] = cint(r.t_km)
            trip_rev_map[r.vehicle_unit] = flt(r.t_rev)
            trip_exp_map[r.vehicle_unit] = flt(r.t_exp)

    # 3. Workshop Repairs vs. Serialized Tyres/Batteries from Workshop Job Card
    ws_cost_map = {}
    tyre_batt_map = {}
    if frappe.db.exists("DocType", "Workshop Job Card"):
        w_conds = ["jc.docstatus < 2"]
        w_vals = {}
        if from_date:
            w_conds.append("DATE(jc.creation) >= %(from_date)s")
            w_vals["from_date"] = from_date
        if to_date:
            w_conds.append("DATE(jc.creation) <= %(to_date)s")
            w_vals["to_date"] = to_date

        # Parts split: serialized tyres/batteries vs general parts
        if frappe.db.exists("DocType", "Job Card Part"):
            has_serial_col = frappe.db.has_column("Job Card Part", "serial_or_dot_no")
            serial_expr = "CASE WHEN COALESCE(p.serial_or_dot_no, '') != '' THEN p.qty * p.cost_rate ELSE 0 END" if has_serial_col else "0"
            gen_expr = "CASE WHEN COALESCE(p.serial_or_dot_no, '') = '' THEN p.qty * p.cost_rate ELSE 0 END" if has_serial_col else "p.qty * p.cost_rate"
            for r in frappe.db.sql(f"""
                SELECT jc.vehicle,
                       COALESCE(SUM({serial_expr}), 0) AS tb_cost,
                       COALESCE(SUM({gen_expr}), 0) AS gen_parts_cost
                FROM `tabJob Card Part` p
                INNER JOIN `tabWorkshop Job Card` jc ON p.parent = jc.name
                WHERE {" AND ".join(w_conds)} AND COALESCE(p.is_returned, 0) = 0
                GROUP BY jc.vehicle
            """, w_vals, as_dict=True):
                tyre_batt_map[r.vehicle] = flt(r.tb_cost)
                ws_cost_map[r.vehicle] = flt(r.gen_parts_cost)

        # Sublet & Sundry costs on Job Cards
        for tbl in ("Job Card Sublet", "Job Card Sundry"):
            if frappe.db.exists("DocType", tbl):
                for r in frappe.db.sql(f"""
                    SELECT jc.vehicle, COALESCE(SUM(s.cost_amount), 0) AS extra_cost
                    FROM `tab{tbl}` s
                    INNER JOIN `tabWorkshop Job Card` jc ON s.parent = jc.name
                    WHERE {" AND ".join(w_conds)}
                    GROUP BY jc.vehicle
                """, w_vals, as_dict=True):
                    ws_cost_map[r.vehicle] = flt(ws_cost_map.get(r.vehicle)) + flt(r.extra_cost)

    # 4. 3rd-Party Roadside Callout Purchase Orders via HD Ticket
    callout_map = {}
    if frappe.db.exists("DocType", "HD Ticket") and frappe.db.has_column("HD Ticket", "provider_po"):
        c_conds = ["t.vehicle_unit IS NOT NULL", "t.provider_po IS NOT NULL", "po.docstatus < 2"]
        c_vals = {}
        if from_date:
            c_conds.append("po.transaction_date >= %(from_date)s")
            c_vals["from_date"] = from_date
        if to_date:
            c_conds.append("po.transaction_date <= %(to_date)s")
            c_vals["to_date"] = to_date
        for r in frappe.db.sql(f"""
            SELECT t.vehicle_unit, COALESCE(SUM(po.net_total), 0) AS po_cost
            FROM `tabHD Ticket` t
            INNER JOIN `tabPurchase Order` po ON t.provider_po = po.name
            WHERE {" AND ".join(c_conds)}
            GROUP BY t.vehicle_unit
        """, c_vals, as_dict=True):
            callout_map[r.vehicle_unit] = flt(r.po_cost)

    # 5. Unrecovered AARTO Fines & Accident Costs from Fleet Incident and Fine
    fines_map = {}
    if frappe.db.exists("DocType", "Fleet Incident and Fine"):
        i_conds = ["liability_party != 'Client Rechargeable (Invoice Client)'"]
        i_vals = {}
        if from_date:
            i_conds.append("incident_date >= %(from_date)s")
            i_vals["from_date"] = from_date
        if to_date:
            i_conds.append("incident_date <= %(to_date)s")
            i_vals["to_date"] = to_date
        for r in frappe.db.sql(f"""
            SELECT vehicle_unit,
                   COALESCE(SUM(CASE WHEN record_type = 'AARTO Traffic Fine' THEN fine_amount ELSE COALESCE(NULLIF(insurance_excess_amount, 0), estimated_repair_cost) END), 0) AS inc_cost
            FROM `tabFleet Incident and Fine`
            WHERE {" AND ".join(i_conds)}
            GROUP BY vehicle_unit
        """, i_vals, as_dict=True):
            fines_map[r.vehicle_unit] = flt(r.inc_cost)

    # 6. Direct Vehicle Sales Invoices Revenue (excl. VAT)
    si_rev_map = {}
    if frappe.db.has_column("Sales Invoice", "custom_vehicle"):
        s_conds = ["docstatus = 1", "custom_vehicle IS NOT NULL"]
        s_vals = {}
        if from_date:
            s_conds.append("posting_date >= %(from_date)s")
            s_vals["from_date"] = from_date
        if to_date:
            s_conds.append("posting_date <= %(to_date)s")
            s_vals["to_date"] = to_date
        for r in frappe.db.sql(f"""
            SELECT custom_vehicle, COALESCE(SUM(net_total), 0) AS inv_rev
            FROM `tabSales Invoice`
            WHERE {" AND ".join(s_conds)}
            GROUP BY custom_vehicle
        """, s_vals, as_dict=True):
            si_rev_map[r.custom_vehicle] = flt(r.inv_rev)

    data = []
    for v in vehicles:
        vid = v.name
        km = max(cint(trip_km_map.get(vid)), cint(fuel_km_map.get(vid)))
        rev = round(flt(trip_rev_map.get(vid)) + flt(si_rev_map.get(vid)), 2)
        f_c = round(flt(fuel_map.get(vid)), 2)
        w_c = round(flt(ws_cost_map.get(vid)), 2)
        tb_c = round(flt(tyre_batt_map.get(vid)), 2)
        co_c = round(flt(callout_map.get(vid)), 2)
        tf_c = round(flt(trip_exp_map.get(vid)) + flt(fines_map.get(vid)), 2)

        tco = round(f_c + w_c + tb_c + co_c + tf_c, 2)
        cpk = round(tco / km, 2) if km > 0 else 0.0
        profit = round(rev - tco, 2)
        margin = round((profit / rev) * 100.0, 1) if rev > 0 else 0.0

        data.append({
            "reg_no": v.registration_number or vid,
            "vehicle": vid,
            "make_model": f"{v.make or ''} {v.model or ''}".strip(),
            "contract_type": v.contract_type or "Ad-Hoc / Spot Rate",
            "km_driven": km,
            "revenue": rev,
            "fuel_cost": f_c,
            "workshop_cost": w_c,
            "tyre_batt_cost": tb_c,
            "callout_cost": co_c,
            "tolls_fines_cost": tf_c,
            "total_tco": tco,
            "cpk": cpk,
            "net_profit": profit,
            "margin_pct": margin,
        })

    tot_tco = sum(r["total_tco"] for r in data)
    tot_km = sum(r["km_driven"] for r in data)
    tot_rev = sum(r["revenue"] for r in data)
    tot_profit = tot_rev - tot_tco
    avg_cpk = round(tot_tco / tot_km, 2) if tot_km > 0 else 0.0

    summary = [
        {"value": tot_rev, "indicator": "Blue", "label": "Total Fleet Revenue", "datatype": "Currency"},
        {"value": tot_tco, "indicator": "Orange", "label": "Total Fleet TCO Cost", "datatype": "Currency"},
        {"value": avg_cpk, "indicator": "Purple", "label": "Fleet Average CPK (R/km)", "datatype": "Currency"},
        {"value": tot_profit, "indicator": "Green" if tot_profit >= 0 else "Red", "label": "Net Fleet P&L Profit", "datatype": "Currency"},
    ]

    return columns, data, None, None, summary
