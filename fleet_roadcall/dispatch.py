import urllib.parse
import frappe
from frappe.utils import flt, today

@frappe.whitelist()
def dispatch_in_house_job_card(ticket_name):
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if getattr(ticket, "workshop_job_card", None) and frappe.db.exists("Workshop Job Card", ticket.workshop_job_card):
        return ticket.workshop_job_card

    if not getattr(ticket, "vehicle_unit", None):
        frappe.throw("Please select a Vehicle Unit on this ticket before dispatching.")

    veh = frappe.get_doc("Vehicle Unit", ticket.vehicle_unit)
    contract_type = getattr(ticket, "contract_type", None) or getattr(veh, "contract_type", None) or "Ad-Hoc / Spot Rate"
    is_fml = contract_type == "Full Maintenance Lease (FML)"

    jc = frappe.new_doc("Workshop Job Card")
    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    if frappe.db.has_column("Workshop Job Card", "company") and default_co:
        jc.company = default_co

    jc.job_type = "Internal / FML Fleet" if is_fml else "Customer Repair"
    jc.vehicle = veh.name
    jc.customer = getattr(veh, "customer", None) or getattr(ticket, "customer", None)
    jc.odometer_in = getattr(veh, "current_odometer", 0) or 0
    if getattr(ticket, "assigned_mechanic", None):
        jc.assigned_technician = ticket.assigned_mechanic

    jc.customer_complaint = (
        f"[24/7 ROADCALL {ticket.name}] ({contract_type})\n"
        f"Category: {ticket.breakdown_category or 'Breakdown'}\n"
        f"Location: {ticket.breakdown_location or 'N/A'}\n"
        f"Issue: {ticket.subject}"
    )
    jc.insert(ignore_permissions=True)

    frappe.db.set_value("HD Ticket", ticket.name, {
        "dispatch_mode": "In-House Service Van / Workshop",
        "workshop_job_card": jc.name
    }, update_modified=False)

    ticket.add_comment("Comment", text=f"<b>Dispatched In-House:</b> Created Workshop Job Card <b>{jc.name}</b> ({contract_type}).")
    return jc.name

@frappe.whitelist()
def dispatch_third_party_provider(ticket_name):
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if not getattr(ticket, "roadside_provider", None):
        frappe.throw("Please select a 3rd-Party Roadside Provider first.")

    prov = frappe.get_doc("Roadside Provider", ticket.roadside_provider)
    veh_label = getattr(ticket, "vehicle_unit", None) or "Unknown Vehicle"
    reg_no = frappe.db.get_value("Vehicle Unit", veh_label, "registration_number") or veh_label

    po_name = getattr(ticket, "provider_po", None)
    if not po_name or not frappe.db.exists("Purchase Order", po_name):
        item_code = "ROADSIDE-3RD-PARTY"
        if not frappe.db.exists("Item", item_code):
            ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
            frappe.get_doc({
                "doctype": "Item",
                "item_code": item_code,
                "item_name": "3rd-Party Roadside Assistance Callout",
                "item_group": ig,
                "stock_uom": "Nos",
                "is_stock_item": 0
            }).insert(ignore_permissions=True)

        default_co = frappe.db.get_single_value("Global Defaults", "default_company")
        po = frappe.new_doc("Purchase Order")
        po.supplier = prov.supplier
        if default_co:
            po.company = default_co
        po.transaction_date = today()
        po.schedule_date = today()
        po.append("items", {
            "item_code": item_code,
            "item_name": f"Roadcall {ticket.name} — {ticket.breakdown_category or 'Callout'} ({reg_no})",
            "description": f"Ticket: {ticket.name} | Vehicle: {reg_no} | Location: {ticket.breakdown_location or 'N/A'}",
            "qty": 1,
            "rate": flt(prov.callout_base_rate)
        })
        po.insert(ignore_permissions=True)
        po_name = po.name
        frappe.db.set_value("HD Ticket", ticket.name, {
            "dispatch_mode": "3rd-Party Roadside Provider",
            "provider_po": po_name
        }, update_modified=False)

    wa_msg = (
        f"*24/7 ROADSIDE DISPATCH AUTHORIZATION*\n"
        f"Ref: *{ticket.name}* | Auth PO: *{po_name}*\n"
        f"Provider: *{prov.provider_name}*\n"
        f"Vehicle Reg: *{reg_no}*\n"
        f"Fault: *{ticket.breakdown_category or ticket.subject}*\n"
        f"Location: {ticket.breakdown_location or 'See caller'}\n"
        f"Please confirm ETA and send photos on arrival."
    )
    digits = "".join(ch for ch in (prov.dispatch_whatsapp or "") if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "27" + digits[1:]
    wa_url = f"https://wa.me{digits}?text={urllib.parse.quote(wa_msg)}" if digits else ""

    ticket.add_comment("Comment", text=f"<b>Dispatched 3rd-Party Provider:</b> <b>{prov.provider_name}</b> (PO: <b>{po_name}</b>).")
    return {"po_name": po_name, "wa_url": wa_url, "wa_msg": wa_msg}

@frappe.whitelist()
def quick_register_walkin_caller_vehicle(caller_name, caller_mobile, reg_no, make_model="", vin_number="", ticket_name=None):
    """Creates Customer + Ad-Hoc Vehicle Unit in one step for first-time roadside callers and links them to HD Ticket."""
    caller_name = (caller_name or "").strip()
    caller_mobile = (caller_mobile or "").strip()
    reg_no = (reg_no or "").strip().upper()
    make_model = (make_model or "").strip()
    vin_number = (vin_number or "").strip().upper()

    if not caller_name or not reg_no:
        frappe.throw("Caller Name and Vehicle Registration Number are required.")

    # 1. Find or create Customer
    cust_id = frappe.db.get_value("Customer", {"customer_name": caller_name}, "name")
    if not cust_id and caller_mobile:
        cust_id = frappe.db.get_value("Customer", {"mobile_no": caller_mobile}, "name")
    if not cust_id:
        cg = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
        terr = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
        cust = frappe.get_doc({
            "doctype": "Customer",
            "customer_name": caller_name,
            "customer_type": "Individual",
            "customer_group": cg,
            "territory": terr,
            "mobile_no": caller_mobile,
        }).insert(ignore_permissions=True)
        cust_id = cust.name

    # 2. Find or create Vehicle Unit (Ad-Hoc / Spot Rate)
    veh_id = frappe.db.get_value("Vehicle Unit", {"registration_number": reg_no}, "name")
    if not veh_id:
        parts = make_model.split(" ", 1)
        make = parts[0] if parts else make_model
        model = parts[1] if len(parts) > 1 else ""
        veh = frappe.get_doc({
            "doctype": "Vehicle Unit",
            "registration_number": reg_no,
            "vin_number": vin_number or reg_no,
            "make": make,
            "model": model,
            "ownership_type": "Customer",
            "customer": cust_id,
            "contract_type": "Ad-Hoc / Spot Rate",
        }).insert(ignore_permissions=True)
        veh_id = veh.name

    # 3. Link back onto HD Ticket if provided
    if ticket_name and frappe.db.exists("HD Ticket", ticket_name):
        frappe.db.set_value("HD Ticket", ticket_name, {
            "customer": cust_id,
            "vehicle_unit": veh_id,
            "caller_name": caller_name,
            "caller_mobile": caller_mobile,
            "unlisted_reg_no": reg_no,
            "unlisted_make_model": make_model,
            "contract_type": "Ad-Hoc / Spot Rate",
        }, update_modified=False)

    frappe.db.commit()
    return {"customer": cust_id, "vehicle_unit": veh_id}

def auto_link_or_register_ticket_vehicle(doc, method=None):
    """Automatically creates & links Customer + Vehicle Unit when an unlisted vehicle is entered on HD Ticket."""
    if getattr(doc, "vehicle_unit", None):
        return
    reg_no = (getattr(doc, "unlisted_reg_no", None) or "").strip().upper()
    if not reg_no:
        return

    caller_name = (getattr(doc, "caller_name", None) or getattr(doc, "raised_by", None) or f"Walk-In ({reg_no})").strip()
    caller_mobile = (getattr(doc, "caller_mobile", None) or "").strip()
    make_model = (getattr(doc, "unlisted_make_model", None) or "").strip()

    res = quick_register_walkin_caller_vehicle(
        caller_name=caller_name,
        caller_mobile=caller_mobile,
        reg_no=reg_no,
        make_model=make_model,
        ticket_name=doc.name,
    )
    doc.customer = res["customer"]
    doc.vehicle_unit = res["vehicle_unit"]
    doc.contract_type = "Ad-Hoc / Spot Rate"
