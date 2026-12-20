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
            "customer": (cust_id if frappe.db.exists("HD Customer", cust_id) else None),
            "contract_type": "Ad-Hoc / Spot Rate",
        }).insert(ignore_permissions=True)
        veh_id = veh.name

    # 3. Link back onto HD Ticket if provided
    if ticket_name and frappe.db.exists("HD Ticket", ticket_name):
        frappe.db.set_value("HD Ticket", ticket_name, {
            "customer": (cust_id if frappe.db.exists("HD Customer", cust_id) else None),
            "vehicle_unit": veh_id,
            "caller_name": caller_name,
            "caller_mobile": caller_mobile,
            "unlisted_reg_no": reg_no,
            "unlisted_make_model": make_model,
            "contract_type": "Ad-Hoc / Spot Rate",
        }, update_modified=False)

    frappe.db.commit()
    return {"customer": (cust_id if frappe.db.exists("HD Customer", cust_id) else None), "vehicle_unit": veh_id}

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


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def vehicle_unit_link_query(doctype, txt, searchfield, start, page_len, filters):
    """Returns Vehicle Unit matches with Registration No, VIN, Driver Name & Make/Model for Desk & Helpdesk dropdowns."""
    like_txt = f"%{txt}%"
    return frappe.db.sql("""
        SELECT
            v.name,
            CONCAT_WS(' | ',
                NULLIF(v.registration_number, ''),
                IF(COALESCE(v.vin_number, '') != '', CONCAT('VIN: ', v.vin_number), NULL),
                IF(COALESCE(v.external_driver_name, e.employee_name, '') != '', CONCAT('Driver: ', COALESCE(NULLIF(v.external_driver_name, ''), e.employee_name)), NULL),
                NULLIF(TRIM(CONCAT_WS(' ', v.make, v.model)), '')
            ) AS description
        FROM `tabVehicle Unit` v
        LEFT JOIN `tabEmployee` e ON v.assigned_driver = e.name
        WHERE COALESCE(v.ownership_type, '') != 'Sold'
          AND (
              v.name LIKE %(txt)s
              OR v.registration_number LIKE %(txt)s
              OR v.vin_number LIKE %(txt)s
              OR v.external_driver_name LIKE %(txt)s
              OR e.employee_name LIKE %(txt)s
              OR TRIM(CONCAT_WS(' ', TRIM(v.make), TRIM(v.model))) LIKE %(txt)s
          )
        ORDER BY v.registration_number ASC
        LIMIT %(start)s, %(page_len)s
    """, {"txt": like_txt, "start": start, "page_len": page_len})

@frappe.whitelist()
def get_vehicle_caller_info(vehicle_unit):
    """Resolves full Vehicle, VIN, Make/Model, External/Internal Driver, and Fleet Contract summary."""
    q = (vehicle_unit or "").split("|")[0].strip()
    if not q:
        return {}

    veh_name = q if frappe.db.exists("Vehicle Unit", q) else (
        frappe.db.get_value("Vehicle Unit", {"registration_number": q}, "name")
        or frappe.db.get_value("Vehicle Unit", {"vin_number": q}, "name")
    )
    if not veh_name:
        return {}

    veh = frappe.get_doc("Vehicle Unit", veh_name)
    caller_name = ""
    caller_mobile = ""

    ext_name = (getattr(veh, "external_driver_name", None) or "").strip()
    ext_mob = (getattr(veh, "external_driver_mobile", None) or "").strip()
    if ext_name:
        caller_name = ext_name
    if ext_mob:
        caller_mobile = ext_mob

    driver_id = getattr(veh, "assigned_driver", None)
    if driver_id and frappe.db.exists("Employee", driver_id):
        emp = frappe.db.get_value("Employee", driver_id, ["employee_name", "cell_number"], as_dict=True) or {}
        if not caller_name:
            caller_name = (emp.get("employee_name") or "").strip()
        if not caller_mobile:
            caller_mobile = (emp.get("cell_number") or "").strip()

    cust_id = getattr(veh, "customer", None)
    cust_name = ""
    if cust_id and frappe.db.exists("Customer", cust_id):
        cust = frappe.db.get_value("Customer", cust_id, ["customer_name", "mobile_no"], as_dict=True) or {}
        cust_name = (cust.get("customer_name") or "").strip()
        if not caller_name:
            caller_name = cust_name
        if not caller_mobile:
            caller_mobile = (cust.get("mobile_no") or "").strip()
        if not caller_mobile:
            contact_name = frappe.db.get_value("Dynamic Link", {"link_doctype": "Customer", "link_name": cust_id, "parenttype": "Contact"}, "parent")
            if contact_name:
                caller_mobile = (frappe.db.get_value("Contact", contact_name, "mobile_no") or frappe.db.get_value("Contact", contact_name, "phone") or "").strip()

    reg_no = (getattr(veh, "registration_number", None) or veh_name).strip()
    vin_no = (getattr(veh, "vin_number", None) or veh_name).strip()
    make_model = f"{getattr(veh, 'make', '') or ''} {getattr(veh, 'model', '') or ''}".strip()
    contract_id = getattr(veh, "fleet_contract", None) or ""
    contract_type = getattr(veh, "contract_type", None) or "Ad-Hoc / Spot Rate"
    odometer = getattr(veh, "current_odometer", 0) or 0

    hd_cust = ""
    if cust_id and frappe.db.exists("DocType", "HD Customer"):
        if frappe.db.exists("HD Customer", cust_id):
            hd_cust = cust_id
        elif cust_name and frappe.db.exists("HD Customer", cust_name):
            hd_cust = cust_name
        else:
            try:
                hc = frappe.get_doc({"doctype": "HD Customer", "customer_name": cust_name or cust_id}).insert(ignore_permissions=True)
                hd_cust = hc.name
            except Exception:
                hd_cust = ""

    return {
        "vehicle_unit": veh_name,
        "registration_number": reg_no,
        "vin_number": vin_no,
        "make_model": make_model,
        "odometer": odometer,
        "customer": hd_cust,
        "erp_customer": cust_id or "",
        "customer_name": cust_name,
        "fleet_contract": contract_id,
        "contract_type": contract_type,
        "caller_name": caller_name,
        "caller_mobile": caller_mobile,
        "open_ticket": frappe.db.get_value(
            "HD Ticket",
            {"vehicle_unit": veh_name, "status": ["not in", ["Closed", "Resolved"]]},
            ["name", "status", "subject"],
            as_dict=True
        ) or {},
    }

def populate_ticket_caller_from_vehicle(doc, method=None):
    """Auto-fills Customer, VIN, Make/Model, Caller / Driver Name & Mobile on HD Ticket save when Vehicle Unit is selected."""
    if not getattr(doc, "vehicle_unit", None):
        return
    info = get_vehicle_caller_info(doc.vehicle_unit)
    if not getattr(doc, "customer", None) and info.get("customer"):
        doc.customer = info["customer"]
    if info.get("vin_number"):
        doc.pinned_vin_number = info["vin_number"]
    if info.get("make_model"):
        doc.pinned_make_model = info["make_model"]
    if not (getattr(doc, "caller_name", None) or "").strip() and info.get("caller_name"):
        doc.caller_name = info["caller_name"]
    if not (getattr(doc, "caller_mobile", None) or "").strip() and info.get("caller_mobile"):
        doc.caller_mobile = info["caller_mobile"]

def prevent_duplicate_open_vehicle_ticket(doc, method=None):
    """Blocks creating a second HD Ticket when an open ticket already exists for the same Vehicle Unit."""
    veh = (getattr(doc, "vehicle_unit", None) or "").strip()
    if not veh:
        reg = (getattr(doc, "unlisted_reg_no", None) or "").strip().upper()
        if reg:
            veh = frappe.db.get_value("Vehicle Unit", {"registration_number": reg}, "name") or ""
    if not veh:
        return

    filters = {"vehicle_unit": veh, "status": ["not in", ["Closed", "Resolved"]]}
    if not doc.is_new() and doc.name:
        filters["name"] = ["!=", doc.name]

    existing = frappe.db.get_value("HD Ticket", filters, ["name", "status", "subject"], as_dict=True)
    if existing:
        reg_lbl = frappe.db.get_value("Vehicle Unit", veh, "registration_number") or veh
        frappe.throw(
            f"An open Roadside Ticket (<b><a href=\"/desk/hd-ticket/{existing.name}\">{existing.name}</a></b> — Status: <b>{existing.status}</b>) "
            f"already exists for vehicle <b>{reg_lbl}</b>.<br>Please update or resolve <b>{existing.name}</b> before creating another ticket.",
            title="Duplicate Open Ticket Blocked"
        )

def has_app_permission():
    return True

@frappe.whitelist()
def create_roadcall_customer_invoice(ticket_name, markup_percent=15):
    """Creates a SARS 15% VAT Sales Invoice to bill a 3rd-party or callout fee to the Customer."""
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if not getattr(ticket, "vehicle_unit", None):
        frappe.throw("Please link a Vehicle Unit to this ticket first.")

    veh = frappe.get_doc("Vehicle Unit", ticket.vehicle_unit)
    cust = getattr(veh, "customer", None)
    if not cust and getattr(veh, "fleet_contract", None):
        cust = frappe.db.get_value("Fleet Contract", veh.fleet_contract, "customer")
    if not cust:
        frappe.throw("No ERPNext Customer is linked to this Vehicle Unit or Fleet Contract.")

    contract_type = getattr(ticket, "contract_type", None) or getattr(veh, "contract_type", None) or "Ad-Hoc / Spot Rate"
    if contract_type == "Full Maintenance Lease (FML)":
        frappe.throw("This vehicle is under Full Maintenance Lease (FML) — routine roadside callouts are covered by the FML pool.")

    base_cost = 0.0
    if getattr(ticket, "provider_po", None) and frappe.db.exists("Purchase Order", ticket.provider_po):
        base_cost = flt(frappe.db.get_value("Purchase Order", ticket.provider_po, "net_total"))

    if base_cost <= 0 and getattr(ticket, "roadside_provider", None):
        base_cost = flt(frappe.db.get_value("Roadside Provider", ticket.roadside_provider, "callout_base_rate"))

    if base_cost <= 0:
        frappe.throw("No callout cost found on Provider PO or Roadside Provider rate card.")

    sell_rate = round(base_cost * (1.0 + (flt(markup_percent) / 100.0)), 2)

    item_code = "ROADSIDE-CLIENT-REBILL"
    if not frappe.db.exists("Item", item_code):
        ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
        frappe.get_doc({
            "doctype": "Item",
            "item_code": item_code,
            "item_name": "24/7 Roadside Assistance Callout Fee",
            "item_group": ig,
            "stock_uom": "Nos",
            "is_stock_item": 0,
        }).insert(ignore_permissions=True)

    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    reg_no = getattr(veh, "registration_number", None) or veh.name

    si = frappe.new_doc("Sales Invoice")
    if default_co:
        si.company = default_co
    si.customer = cust
    si.posting_date = today()
    if frappe.db.has_column("Sales Invoice", "custom_vehicle"):
        si.custom_vehicle = veh.name
    si.remarks = f"Roadside Assistance Callout ({ticket.name}) — Vehicle {reg_no}"

    si.append("items", {
        "item_code": item_code,
        "item_name": f"Roadside Callout ({ticket.breakdown_category or 'Assistance'}) — {reg_no}",
        "description": f"Ticket: {ticket.name} | Provider: {ticket.roadside_provider or 'Roadside'} | Location: {ticket.breakdown_location or 'N/A'}",
        "qty": 1,
        "rate": sell_rate,
    })

    default_tax = (
        frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1, "company": si.company}, "name")
        or frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1}, "name")
    )
    if default_tax:
        si.taxes_and_charges = default_tax
        si.set_taxes()

    si.insert(ignore_permissions=True)
    ticket.add_comment("Comment", text=f"<b>Customer Callout Invoice Created:</b> <b>{si.name}</b> (R {flt(si.grand_total):,.2f} Incl. VAT).")
    frappe.db.commit()
    return si.name
