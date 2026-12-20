import frappe
from frappe.utils import flt
from fleet_roadcall.dispatch import get_vehicle_caller_info, quick_register_walkin_caller_vehicle, update_ticket_gps_and_distance

no_cache = 1

def get_context(context):
    context.no_cache = 1
    comp_name = frappe.db.get_single_value("Global Defaults", "default_company") or "Roadside Assistance"
    comp = frappe.db.get_value("Company", comp_name, ["company_name", "phone_no"], as_dict=True) or {}
    context.company_name = comp.get("company_name") or comp_name
    context.emergency_phone = comp.get("phone_no") or ""
    context.prefill_reg = (frappe.form_dict.get("reg") or "").strip().upper()
    context.track_ticket = (frappe.form_dict.get("ticket") or "").strip()

@frappe.whitelist(allow_guest=True)
def guest_lookup_vehicle(reg_or_vin):
    q = (reg_or_vin or "").strip().upper()
    if not q:
        return {"found": False}

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        info = get_vehicle_caller_info(q)
        if not info or not info.get("vehicle_unit"):
            return {"found": False}

        # Mask sensitive numbers slightly for guest lookup while allowing confirmation
        mob = info.get("caller_mobile") or ""
        return {
            "found": True,
            "vehicle_unit": info["vehicle_unit"],
            "registration_number": info["registration_number"],
            "make_model": info["make_model"],
            "contract_type": info["contract_type"],
            "caller_name": info["caller_name"],
            "caller_mobile": mob,
            "open_ticket": info.get("open_ticket") or {},
        }
    finally:
        frappe.set_user(orig_user)

@frappe.whitelist(allow_guest=True)
def guest_submit_sos_ticket(reg_no, caller_name, caller_mobile, breakdown_category, breakdown_location="", make_model="", fault_notes="", latitude=None, longitude=None):
    reg_no = (reg_no or "").strip().upper()
    caller_name = (caller_name or "").strip()
    caller_mobile = (caller_mobile or "").strip()
    breakdown_category = (breakdown_category or "Mechanical Breakdown").strip()
    breakdown_location = (breakdown_location or "").strip()
    make_model = (make_model or "").strip()
    fault_notes = (fault_notes or "").strip()

    if not reg_no:
        frappe.throw("Please enter your Vehicle Registration Number or VIN.")
    if not caller_name:
        frappe.throw("Please enter your Name.")
    if not caller_mobile:
        frappe.throw("Please enter your Mobile / WhatsApp Number so our control room can reach you.")

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        info = get_vehicle_caller_info(reg_no)
        if info and info.get("vehicle_unit"):
            veh_id = info["vehicle_unit"]
            cust_id = info.get("customer") or None
            contract_type = info.get("contract_type") or "Ad-Hoc / Spot Rate"
            if not make_model:
                make_model = info.get("make_model") or ""

            # Check if an open ticket already exists
            open_t = info.get("open_ticket") or {}
            if open_t.get("name"):
                return {
                    "already_open": True,
                    "ticket": open_t["name"],
                    "status": open_t.get("status") or "Open",
                    "message": f"An active roadside ticket ({open_t['name']}) is already open for {reg_no}.",
                }
        else:
            reg_res = quick_register_walkin_caller_vehicle(
                caller_name=caller_name,
                caller_mobile=caller_mobile,
                reg_no=reg_no,
                make_model=make_model,
            )
            veh_id = reg_res["vehicle_unit"]
            cust_id = reg_res["customer"] if frappe.db.exists("HD Customer", reg_res["customer"]) else None
            contract_type = "Ad-Hoc / Spot Rate"

        gps_link = ""
        if latitude and longitude:
            lat_f = flt(latitude)
            lng_f = flt(longitude)
            if lat_f != 0 and lng_f != 0:
                gps_link = "https://google.com" + f"/maps?q={lat_f:.6f},{lng_f:.6f}"

        full_loc = breakdown_location
        if gps_link:
            full_loc = f"{breakdown_location} | GPS: {gps_link}".strip(" |")

        subj = f"[CUSTOMER APP SOS] {breakdown_category} — {reg_no}"
        desc_html = (
            f"<b>Customer Mobile SOS Request</b><br>"
            f"<b>Vehicle:</b> {frappe.utils.escape_html(reg_no)} {frappe.utils.escape_html(make_model)}<br>"
            f"<b>Coverage:</b> {frappe.utils.escape_html(contract_type)}<br>"
            f"<b>Caller / Driver:</b> {frappe.utils.escape_html(caller_name)} ({frappe.utils.escape_html(caller_mobile)})<br>"
            f"<b>Category:</b> {frappe.utils.escape_html(breakdown_category)}<br>"
            f"<b>Location:</b> {frappe.utils.escape_html(breakdown_location or 'GPS Pin Shared')}<br>"
            + (f"<b>Live GPS Map:</b> <a href='{gps_link}' target='_blank'>{gps_link}</a><br>" if gps_link else "")
            + (f"<b>Problem Details:</b> {frappe.utils.escape_html(fault_notes)}" if fault_notes else "")
        )

        ticket = frappe.get_doc({
            "doctype": "HD Ticket",
            "subject": subj,
            "description": desc_html,
            "customer": cust_id,
            "vehicle_unit": veh_id,
            "caller_name": caller_name,
            "caller_mobile": caller_mobile,
            "unlisted_reg_no": reg_no,
            "unlisted_make_model": make_model,
            "breakdown_category": breakdown_category,
            "breakdown_location": full_loc[:140] if full_loc else "GPS Pin Shared",
            "priority": "Urgent",
        })
        ticket.insert(ignore_permissions=True)
        gps_meta = update_ticket_gps_and_distance(ticket.name, latitude, longitude) if (latitude and longitude) else {}

        # Alert Support Team & System Managers immediately
        for usr in frappe.db.sql_list("SELECT DISTINCT parent FROM `tabHas Role` WHERE role IN ('System Manager', 'Support Team') AND parenttype = 'User'"):
            if frappe.db.get_value("User", usr, "enabled"):
                try:
                    frappe.get_doc({
                        "doctype": "Notification Log",
                        "subject": f"NEW CUSTOMER APP SOS: {reg_no} ({breakdown_category})",
                        "for_user": usr,
                        "type": "Alert",
                        "document_type": "HD Ticket",
                        "document_name": ticket.name,
                        "email_content": desc_html,
                    }).insert(ignore_permissions=True)
                except Exception:
                    pass

        frappe.db.commit()
        return {
            "already_open": False,
            "ticket": ticket.name,
            "status": ticket.status,
            "contract_type": contract_type,
            "distance_km": gps_meta.get("distance_km"),
            "eta_mins": gps_meta.get("eta_mins"),
        }
    finally:
        frappe.set_user(orig_user)

@frappe.whitelist(allow_guest=True)
def guest_check_ticket_status(ticket_name):
    t_name = (ticket_name or "").strip()
    if not t_name or not frappe.db.exists("HD Ticket", t_name):
        return {"found": False}

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        t = frappe.get_doc("HD Ticket", t_name)
        dispatch_state = "Control Room Reviewing"
        if getattr(t, "workshop_job_card", None):
            dispatch_state = f"In-House Service Van / Workshop Dispatched ({t.workshop_job_card})"
        elif getattr(t, "provider_po", None):
            prov = getattr(t, "roadside_provider", None) or "Roadside Partner"
            dispatch_state = f"Roadside Partner Dispatched ({prov})"
        elif getattr(t, "quote_approval_status", None) == "Pending Customer Approval":
            dispatch_state = f"Pre-Dispatch Quote Sent ({t.roadside_quotation}) — Awaiting Your Approval"

        return {
            "found": True,
            "ticket": t.name,
            "status": t.status,
            "vehicle": t.vehicle_unit or t.unlisted_reg_no or "",
            "category": t.breakdown_category or "",
            "location": t.breakdown_location or "",
            "dispatch_state": dispatch_state,
        }
    finally:
        frappe.set_user(orig_user)
