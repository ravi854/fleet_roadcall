import csv
import io
import frappe
from frappe.utils import cint, flt, now_datetime, today

@frappe.whitelist()
def create_accident_job_card(incident_name):
    inc = frappe.get_doc("Fleet Incident and Fine", incident_name)
    if inc.repair_job_card and frappe.db.exists("Workshop Job Card", inc.repair_job_card):
        return inc.repair_job_card

    veh = frappe.get_doc("Vehicle Unit", inc.vehicle_unit)
    jc = frappe.new_doc("Workshop Job Card")
    if frappe.db.has_column("Workshop Job Card", "company") and inc.company:
        jc.company = inc.company
    jc.job_type = "Customer Service / Repair"
    jc.vehicle = veh.name
    jc.customer = getattr(veh, "customer", None)
    jc.odometer_in = getattr(veh, "current_odometer", 0) or 0
    jc.customer_complaint = (
        f"[ACCIDENT / INCIDENT {inc.name}] Date: {inc.incident_date}\n"
        f"SAPS Case: {inc.saps_case_no or 'N/A'} | Claim: {inc.insurance_claim_no or 'N/A'}\n"
        f"Location: {inc.location_details or 'N/A'}\n"
        f"Notes: {inc.notes or inc.offence_description or ''}"
    ).strip()
    jc.insert(ignore_permissions=True)

    frappe.db.set_value("Fleet Incident and Fine", inc.name, {
        "repair_job_card": jc.name,
        "status": "Insurance Claim In Progress"
    }, update_modified=False)
    frappe.db.commit()
    return jc.name

@frappe.whitelist()
def recharge_fine_or_excess_invoice(incident_name):
    inc = frappe.get_doc("Fleet Incident and Fine", incident_name)
    if inc.recharge_invoice and frappe.db.exists("Sales Invoice", inc.recharge_invoice):
        if frappe.db.get_value("Sales Invoice", inc.recharge_invoice, "docstatus") < 2:
            return inc.recharge_invoice

    veh = frappe.get_doc("Vehicle Unit", inc.vehicle_unit)
    cust = getattr(veh, "customer", None)
    if not cust and inc.fleet_contract:
        cust = frappe.db.get_value("Fleet Contract", inc.fleet_contract, "customer")
    if not cust:
        frappe.throw("No Customer is linked to this Vehicle Unit or Fleet Contract to invoice.")

    amount = flt(inc.fine_amount) if inc.record_type == "AARTO Traffic Fine" else flt(inc.insurance_excess_amount or inc.estimated_repair_cost)
    if amount <= 0:
        frappe.throw("Please enter a Fine Amount or Insurance Excess / Repair Amount greater than 0.")

    item_code = "FLEET-FINE-RECHARGE"
    if not frappe.db.exists("Item", item_code):
        ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
        frappe.get_doc({
            "doctype": "Item",
            "item_code": item_code,
            "item_name": "Fleet Traffic Fine / Incident Excess Recharge",
            "item_group": ig,
            "stock_uom": "Nos",
            "is_stock_item": 0,
        }).insert(ignore_permissions=True)

    si = frappe.new_doc("Sales Invoice")
    si.company = inc.company
    si.customer = cust
    si.posting_date = today()
    reg = inc.registration_number or inc.vehicle_unit
    ref_lbl = f"AARTO {inc.aarto_notice_no}" if inc.aarto_notice_no else inc.name
    si.remarks = f"Recharge {inc.record_type} ({ref_lbl}) — Vehicle {reg}"

    si.append("items", {
        "item_code": item_code,
        "item_name": f"{inc.record_type} Recharge — {reg} ({ref_lbl})",
        "description": f"Date: {inc.incident_date} | Location: {inc.location_details or 'N/A'} | {inc.offence_description or ''}",
        "qty": 1,
        "rate": amount,
    })
    si.insert(ignore_permissions=True)

    frappe.db.set_value("Fleet Incident and Fine", inc.name, "recharge_invoice", si.name, update_modified=False)
    frappe.db.commit()
    return si.name

def _pick_col(row_dict, candidates):
    for key in row_dict:
        clean = (key or "").strip().lower().replace("_", " ")
        for cand in candidates:
            if cand in clean:
                return (row_dict[key] or "").strip()
    return ""

@frappe.whitelist()
def import_fleet_fuel_card_csv(csv_content, company=None):
    if not csv_content or not csv_content.strip():
        frappe.throw("CSV content is empty.")

    default_co = company or frappe.db.get_single_value("Global Defaults", "default_company")
    reader = csv.DictReader(io.StringIO(csv_content.strip()))

    imported = 0
    flagged = 0
    skipped = []

    for idx, row in enumerate(reader, start=2):
        reg = _pick_col(row, ["registration", "reg no", "reg", "vehicle"]).upper()
        if not reg:
            continue

        veh_id = frappe.db.get_value("Vehicle Unit", {"registration_number": reg}, "name") or frappe.db.get_value("Vehicle Unit", {"name": reg}, "name")
        if not veh_id:
            skipped.append(f"Row {idx}: Vehicle '{reg}' not found")
            continue

        dt_str = _pick_col(row, ["date", "time", "transaction"]) or str(now_datetime())
        odo = cint(flt(_pick_col(row, ["odometer", "odo", "km", "mileage"]).replace(",", "")))
        litres = flt(_pick_col(row, ["litres", "liter", "qty", "quantity", "volume"]).replace(",", ""))
        total_amt = flt(_pick_col(row, ["amount", "total", "cost", "value"]).replace("R", "").replace(",", ""))
        unit_price = flt(_pick_col(row, ["price", "rate", "ppl"]).replace("R", "").replace(",", ""))
        card_ref = _pick_col(row, ["card", "station", "merchant", "slip", "reference"])

        if not unit_price and litres > 0 and total_amt > 0:
            unit_price = round(total_amt / litres, 2)

        if litres <= 0:
            skipped.append(f"Row {idx}: Zero litres for {reg}")
            continue

        log = frappe.get_doc({
            "doctype": "Fleet Fuel Log",
            "company": default_co,
            "log_type": "Fuel Card / Bowser Refill",
            "log_datetime": dt_str,
            "vehicle_unit": veh_id,
            "odometer_km": odo,
            "litres_filled": litres,
            "price_per_litre": unit_price,
            "station_or_card_ref": card_ref[:140] if card_ref else "CSV Bulk Import",
        })
        log.insert(ignore_permissions=True)
        imported += 1
        if getattr(log, "fraud_flag", "Normal") != "Normal":
            flagged += 1

    frappe.db.commit()
    return {
        "imported": imported,
        "flagged": flagged,
        "skipped_count": len(skipped),
        "skipped_details": skipped[:15],
    }
