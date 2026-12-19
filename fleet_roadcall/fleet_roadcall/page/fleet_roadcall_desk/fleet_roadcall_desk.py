import frappe
from fleet_roadcall.dispatch import (
    dispatch_in_house_job_card,
    dispatch_third_party_provider,
    get_vehicle_caller_info,
    quick_register_walkin_caller_vehicle,
)

@frappe.whitelist()
def get_fleet_vehicles_list():
    vehs = frappe.db.sql("""
        SELECT
            v.name,
            v.registration_number,
            v.vin_number,
            v.make,
            v.model,
            v.customer,
            v.assigned_driver,
            e.employee_name AS driver_name,
            c.customer_name AS owner_name,
            v.contract_type
        FROM `tabVehicle Unit` v
        LEFT JOIN `tabEmployee` e ON v.assigned_driver = e.name
        LEFT JOIN `tabCustomer` c ON v.customer = c.name
        WHERE COALESCE(v.ownership_type, '') != 'Sold'
        ORDER BY v.registration_number ASC
        LIMIT 500
    """, as_dict=True)
    return vehs

@frappe.whitelist()
def lookup_vehicle_by_reg(reg_or_vin):
    q = (reg_or_vin or "").strip()
    if not q:
        return None
    clean_q = q.split("|")[0].strip()
    veh = frappe.db.sql("""
        SELECT name, registration_number, vin_number, make, model, customer, assigned_driver, fleet_contract, contract_type
        FROM `tabVehicle Unit`
        WHERE registration_number = %s OR vin_number = %s OR name = %s
           OR registration_number = %s OR vin_number = %s OR name = %s
        LIMIT 1
    """, (q, q, q, clean_q, clean_q, clean_q), as_dict=True)
    if not veh:
        return None
    row = veh[0]
    info = get_vehicle_caller_info(row.name)
    row["customer_name"] = info.get("caller_name") or ""
    row["mobile_no"] = info.get("caller_mobile") or ""
    return row

@frappe.whitelist()
def create_and_dispatch_roadcall(payload):
    data = frappe.parse_json(payload) if isinstance(payload, str) else payload
    raw_reg = (data.get("reg_no") or "").strip().upper()
    reg_no = raw_reg.split("|")[0].strip()
    caller_name = (data.get("caller_name") or "").strip()
    caller_mobile = (data.get("caller_mobile") or "").strip()
    make_model = (data.get("make_model") or "").strip()
    category = (data.get("breakdown_category") or "Mechanical Breakdown").strip()
    location = (data.get("breakdown_location") or "").strip()
    subject = (data.get("subject") or f"{category} — {reg_no}").strip()
    dispatch_action = (data.get("dispatch_action") or "in_house").strip()
    provider = (data.get("roadside_provider") or "").strip()

    if not reg_no:
        frappe.throw("Please enter or select the Vehicle Registration Number or VIN.")

    existing = lookup_vehicle_by_reg(reg_no)
    if existing:
        veh_id = existing["name"]
        cust_id = existing.get("customer")
        contract_type = existing.get("contract_type") or "Ad-Hoc / Spot Rate"
        if not caller_name:
            caller_name = existing.get("customer_name") or ""
        if not caller_mobile:
            caller_mobile = existing.get("mobile_no") or ""
    else:
        if not caller_name:
            frappe.throw("First-time vehicle: please enter Caller / Driver Name.")
        reg_res = quick_register_walkin_caller_vehicle(
            caller_name=caller_name,
            caller_mobile=caller_mobile,
            reg_no=reg_no,
            make_model=make_model,
        )
        veh_id = reg_res["vehicle_unit"]
        cust_id = reg_res["customer"]
        contract_type = "Ad-Hoc / Spot Rate"

    ticket = frappe.get_doc({
        "doctype": "HD Ticket",
        "subject": subject,
        "description": f"<b>Caller:</b> {caller_name} ({caller_mobile})<br><b>Vehicle:</b> {reg_no} {make_model}<br><b>Coverage:</b> {contract_type}<br><b>Location:</b> {location}",
        "customer": cust_id,
        "vehicle_unit": veh_id,
        "caller_name": caller_name,
        "caller_mobile": caller_mobile,
        "unlisted_reg_no": reg_no,
        "unlisted_make_model": make_model,
        "breakdown_category": category,
        "breakdown_location": location,
        "roadside_provider": provider if dispatch_action == "third_party" else None,
    })
    ticket.insert(ignore_permissions=True)

    if dispatch_action == "third_party":
        disp = dispatch_third_party_provider(ticket.name)
        return {"ticket": ticket.name, "mode": "third_party", "po_name": disp.get("po_name"), "wa_url": disp.get("wa_url")}
    else:
        jc_name = dispatch_in_house_job_card(ticket.name)
        return {"ticket": ticket.name, "mode": "in_house", "job_card": jc_name}
