import importlib
import urllib.parse
import frappe
from frappe.utils import cint, flt, today

@frappe.whitelist()
def dispatch_in_house_job_card(ticket_name):
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if getattr(ticket, "roadside_quotation", None) and frappe.db.exists("Quotation", ticket.roadside_quotation):
        q_docstatus = frappe.db.get_value("Quotation", ticket.roadside_quotation, "docstatus")
        if q_docstatus < 2:
            if not cint(force_new):
                return _build_quote_whatsapp_payload(ticket, ticket.roadside_quotation)
            old_q = frappe.get_doc("Quotation", ticket.roadside_quotation)
            if old_q.docstatus == 1:
                try:
                    frappe.flags.in_patch = True
                    old_q.flags.ignore_permissions = True
                    old_q.flags.ignore_validate = True
                    old_q.cancel()
                except Exception:
                    frappe.db.set_value("Quotation", old_q.name, {"docstatus": 2, "status": "Cancelled"}, update_modified=True)
                finally:
                    frappe.flags.in_patch = False
            elif old_q.docstatus == 0:
                frappe.delete_doc("Quotation", old_q.name, ignore_permissions=True)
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
    wa_url = f"https://wa.me" + "/" + str(digits) + "?text={urllib.parse.quote(wa_msg)}" if digits else ""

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

@frappe.whitelist()
def _build_quote_whatsapp_payload(ticket, qtn_name):
    qtn = frappe.get_doc("Quotation", qtn_name)
    reg_no = ticket.vehicle_unit
    if ticket.vehicle_unit and frappe.db.exists("Vehicle Unit", ticket.vehicle_unit):
        reg_no = frappe.db.get_value("Vehicle Unit", ticket.vehicle_unit, "registration_number") or ticket.vehicle_unit

    _qa_mod = importlib.import_module("workshop_dealership.www.quote_approval")
    token = _qa_mod.generate_quote_token(qtn.name)
    base = frappe.utils.get_url().rstrip("/")
    approval_link = base + "/quote" + "-approval?qtn=" + urllib.parse.quote(str(qtn.name)) + "&token=" + str(token)

    mobile = (getattr(ticket, "caller_mobile", None) or "").strip()
    digits = "".join(ch for ch in mobile if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "27" + digits[1:]

    wa_msg = (
        "*24/7 ROADSIDE ASSISTANCE ESTIMATE*\n"
        + "Ref: *" + str(ticket.name) + "* | Quote: *" + str(qtn.name) + "*\n"
        + "Vehicle: *" + str(reg_no) + "*\n"
        + "Total Estimate: *R " + f"{flt(qtn.grand_total):,.2f}" + " (Incl. VAT)*\n"
        + "Please review & approve online before we dispatch:\n"
        + approval_link
    )
    wa_url = ("https://wa.me" + "/" + digits + "?text=" + urllib.parse.quote(wa_msg)) if digits else ""
    return {"quotation": qtn.name, "grand_total": flt(qtn.grand_total), "approval_link": approval_link, "wa_url": wa_url}

@frappe.whitelist()
def resend_roadside_predispatch_quote(ticket_name):
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if not getattr(ticket, "roadside_quotation", None) or not frappe.db.exists("Quotation", ticket.roadside_quotation):
        frappe.throw("No existing Pre-Dispatch Quotation found on this ticket.")
    payload = _build_quote_whatsapp_payload(ticket, ticket.roadside_quotation)
    ticket.add_comment("Comment", text=f"<b>Pre-Dispatch Quote Resent via WhatsApp:</b> <b>{ticket.roadside_quotation}</b>.")
    frappe.db.commit()
    return payload

@frappe.whitelist()
def create_roadside_predispatch_quote(ticket_name, callout_fee=0, est_tow_km=0, per_km_rate=0, parts_or_extra=0, extra_desc="", force_new=0):
    """Creates & submits a SARS 15% VAT Quotation for Ad-Hoc/excluded roadcalls and cancels any prior quote on revision."""
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    if not getattr(ticket, "vehicle_unit", None):
        frappe.throw("Please select a Vehicle Unit on this ticket first.")

    # Find all active (Draft or Submitted) Quotations linked to this ticket
    active_qtns = set()
    if getattr(ticket, "roadside_quotation", None) and frappe.db.exists("Quotation", ticket.roadside_quotation):
        if cint(frappe.db.get_value("Quotation", ticket.roadside_quotation, "docstatus")) < 2:
            active_qtns.add(ticket.roadside_quotation)

    for q_row in frappe.db.sql(
        "SELECT DISTINCT parent FROM `tabQuotation Item` WHERE description LIKE %s AND docstatus < 2",
        (f"%Ticket: {ticket.name}%",),
        as_dict=True,
    ):
        active_qtns.add(q_row.parent)

    if active_qtns and not cint(force_new):
        latest_q = sorted(active_qtns)[-1]
        return _build_quote_whatsapp_payload(ticket, latest_q)

    # Cancel or delete all prior active Quotations for this ticket before creating the revised quote
    for q_name in sorted(active_qtns):
        old_q = frappe.get_doc("Quotation", q_name)
        if old_q.docstatus == 1:
            frappe.flags.in_patch = True
            try:
                old_q.flags.ignore_permissions = True
                old_q.flags.ignore_validate = True
                old_q.cancel()
            finally:
                frappe.flags.in_patch = False
            frappe.db.set_value("Quotation", q_name, "status", "Cancelled", update_modified=False)
        elif old_q.docstatus == 0:
            frappe.delete_doc("Quotation", q_name, ignore_permissions=True)

    veh = frappe.get_doc("Vehicle Unit", ticket.vehicle_unit)
    cust = getattr(veh, "customer", None)
    if not cust and getattr(veh, "fleet_contract", None):
        cust = frappe.db.get_value("Fleet Contract", veh.fleet_contract, "customer")
    if not cust:
        frappe.throw("No Customer is linked to this Vehicle Unit. Please register the caller/customer first.")

    ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
    for code, iname in [
        ("ROADSIDE-CALLOUT-EST", "24/7 Roadside Assistance Callout"),
        ("ROADSIDE-TOW-KM", "Rollback / Towing Distance (per km)"),
        ("ROADSIDE-PARTS-EST", "Roadside Parts / Battery / Tyre Estimate"),
    ]:
        if not frappe.db.exists("Item", code):
            frappe.get_doc({
                "doctype": "Item",
                "item_code": code,
                "item_name": iname,
                "item_group": ig,
                "stock_uom": "Nos",
                "is_stock_item": 0,
            }).insert(ignore_permissions=True)

    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    reg_no = getattr(veh, "registration_number", None) or veh.name

    qtn = frappe.new_doc("Quotation")
    if default_co:
        qtn.company = default_co
    qtn.quotation_to = "Customer"
    qtn.party_name = cust
    qtn.transaction_date = today()
    if frappe.db.has_column("Quotation", "custom_vehicle"):
        qtn.custom_vehicle = veh.name

    if flt(callout_fee) > 0:
        qtn.append("items", {
            "item_code": "ROADSIDE-CALLOUT-EST",
            "item_name": f"Roadside Callout ({ticket.breakdown_category or 'Assistance'}) — {reg_no}",
            "description": f"Ticket: {ticket.name} | Location: {ticket.breakdown_location or 'N/A'}",
            "qty": 1,
            "rate": flt(callout_fee),
        })

    if flt(est_tow_km) > 0 and flt(per_km_rate) > 0:
        qtn.append("items", {
            "item_code": "ROADSIDE-TOW-KM",
            "item_name": f"Estimated Towing ({flt(est_tow_km):.0f} km @ R {flt(per_km_rate):,.2f}/km)",
            "description": f"Ticket: {ticket.name}",
            "qty": flt(est_tow_km),
            "rate": flt(per_km_rate),
        })

    if flt(parts_or_extra) > 0:
        qtn.append("items", {
            "item_code": "ROADSIDE-PARTS-EST",
            "item_name": extra_desc.strip() or "Estimated Roadside Parts / Consumables",
            "description": f"Ticket: {ticket.name}",
            "qty": 1,
            "rate": flt(parts_or_extra),
        })

    if not qtn.items:
        frappe.throw("Please enter at least one estimate amount (Callout Fee, Tow KM, or Parts).")

    default_tax = (
        frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1, "company": qtn.company}, "name")
        or frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1}, "name")
    )
    if default_tax:
        qtn.taxes_and_charges = default_tax
        qtn.set_taxes()

    qtn.insert(ignore_permissions=True)
    qtn.submit()

    frappe.db.set_value("HD Ticket", ticket.name, {
        "roadside_quotation": qtn.name,
        "quote_approval_status": "Pending Customer Approval",
    }, update_modified=False)

    cancelled_note = f" (Cancelled prior quote: {', '.join(sorted(active_qtns))})" if active_qtns else ""
    ticket.add_comment("Comment", text=f"<b>Pre-Dispatch Quote Sent:</b> <b>{qtn.name}</b> (R {flt(qtn.grand_total):,.2f} Incl. VAT){cancelled_note}.")
    frappe.db.commit()
    return _build_quote_whatsapp_payload(ticket, qtn.name)

def sync_quotation_approval_to_ticket(doc, method=None):
    """Syncs online /quote-approval status from Quotation back onto linked HD Ticket automatically."""
    tickets = frappe.get_all(
        "HD Ticket",
        filters={"roadside_quotation": doc.name},
        fields=["name", "quote_approval_status"]
    )
    if not tickets:
        return

    raw_status = (
        getattr(doc, "custom_approval_status", None)
        or getattr(doc, "approval_status", None)
        or getattr(doc, "workflow_state", None)
        or getattr(doc, "status", None)
        or ""
    ).strip()

    new_ticket_status = None
    if "Approved" in raw_status or raw_status == "Ordered":
        new_ticket_status = "Approved"
    elif "Rejected" in raw_status or raw_status == "Lost":
        new_ticket_status = "Rejected"

    if not new_ticket_status:
        return

    for t in tickets:
        if t.quote_approval_status != new_ticket_status:
            frappe.db.set_value("HD Ticket", t.name, "quote_approval_status", new_ticket_status, update_modified=True)
            t_doc = frappe.get_doc("HD Ticket", t.name)
            t_doc.add_comment(
                "Comment",
                text=f"<b>Online Quote {new_ticket_status}:</b> Customer {new_ticket_status.lower()} estimate <b>{doc.name}</b> — ready for dispatch."
            )
            for usr in frappe.db.sql_list("SELECT DISTINCT parent FROM `tabHas Role` WHERE role IN ('System Manager', 'Support Team') AND parenttype = 'User'"):
                if frappe.db.get_value("User", usr, "enabled"):
                    try:
                        frappe.get_doc({
                            "doctype": "Notification Log",
                            "subject": f"Quote {new_ticket_status}: {t.name} ({doc.name})",
                            "for_user": usr,
                            "type": "Alert",
                            "document_type": "HD Ticket",
                            "document_name": t.name,
                            "email_content": f"Customer {new_ticket_status.lower()} pre-dispatch estimate <b>{doc.name}</b> for ticket <b>{t.name}</b>."
                        }).insert(ignore_permissions=True)
                    except Exception:
                        pass

def _get_depot_coords():
    lat = -26.152000
    lng = 27.858000
    addr = "Witpoortjie, Roodepoort, South Africa"
    if frappe.db.exists("DocType", "Workshop Settings"):
        d_lat = frappe.db.get_single_value("Workshop Settings", "depot_latitude")
        d_lng = frappe.db.get_single_value("Workshop Settings", "depot_longitude")
        d_addr = frappe.db.get_single_value("Workshop Settings", "depot_address")
        if d_lat and d_lng:
            lat = flt(d_lat)
            lng = flt(d_lng)
        if d_addr:
            addr = d_addr
    return lat, lng, addr

def _calc_road_distance_and_eta(lat1, lng1, lat2, lng2):
    """Calculates road distance (km) & travel time (mins) via OSRM with Haversine road-factor fallback."""
    import math, requests
    try:
        url = "http://project-osrm.org" + f"/route/v1/driving/{lng1},{lat1};{lng2},{lat2}?overview=false"
        resp = requests.get(url, timeout=4)
        if resp.status_code == 200:
            data = resp.json()
            routes = data.get("routes") or []
            if routes:
                dist_km = round(flt(routes[0]["distance"]) / 1000.0, 1)
                dur_mins = max(1, round(flt(routes[0]["duration"]) / 60.0))
                return dist_km, dur_mins
    except Exception:
        pass

    # Fallback: Haversine * 1.28 SA road winding factor at 65 km/h avg speed
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    crow_km = 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    road_km = round(crow_km * 1.28, 1)
    mins = max(5, round((road_km / 65.0) * 60.0))
    return road_km, mins

@frappe.whitelist()
def update_ticket_gps_and_distance(ticket_name, latitude, longitude):
    lat = flt(latitude)
    lng = flt(longitude)
    if not lat or not lng:
        return {}
    d_lat, d_lng, _ = _get_depot_coords()
    dist_km, eta_mins = _calc_road_distance_and_eta(d_lat, d_lng, lat, lng)
    frappe.db.set_value("HD Ticket", ticket_name, {
        "breakdown_latitude": lat,
        "breakdown_longitude": lng,
        "distance_from_depot_km": dist_km,
        "estimated_travel_mins": eta_mins,
    }, update_modified=False)
    return {"latitude": lat, "longitude": lng, "distance_km": dist_km, "eta_mins": eta_mins}

@frappe.whitelist()
def plan_rescue_trip_from_ticket(ticket_name, rescue_vehicle_unit=None, driver_employee=None):
    """Creates an En Route Fleet Trip from Control Room / Depot to the breakdown GPS pin."""
    ticket = frappe.get_doc("HD Ticket", ticket_name)
    lat = flt(getattr(ticket, "breakdown_latitude", 0))
    lng = flt(getattr(ticket, "breakdown_longitude", 0))
    if not lat or not lng:
        frappe.throw("No GPS coordinates are saved on this ticket yet.")

    veh_unit = (rescue_vehicle_unit or getattr(ticket, "vehicle_unit", None) or "").strip()
    if not veh_unit or not frappe.db.exists("Vehicle Unit", veh_unit):
        frappe.throw("Please select a Service Van / Rescue Vehicle Unit.")

    d_lat, d_lng, d_addr = _get_depot_coords()
    dist_km, eta_mins = _calc_road_distance_and_eta(d_lat, d_lng, lat, lng)
    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    stranded_reg = ticket.vehicle_unit or ticket.unlisted_reg_no or ticket.name

    trip = frappe.get_doc({
        "doctype": "Fleet Trip",
        "company": default_co,
        "vehicle_unit": veh_unit,
        "driver": driver_employee or None,
        "trip_date": today(),
        "trip_status": "En Route",
        "route": f"Rescue Dispatch: {d_addr} -> {stranded_reg} ({ticket.breakdown_location or f'{lat:.5f},{lng:.5f}'})"[:140],
        "origin_lat": d_lat,
        "origin_lng": d_lng,
        "dest_lat": lat,
        "dest_lng": lng,
        "current_lat": d_lat,
        "current_lng": d_lng,
        "optimized_distance_km": dist_km,
        "notes": f"Linked to Roadcall Ticket {ticket.name} | Est. Travel: {eta_mins} mins",
    })
    trip.insert(ignore_permissions=True)

    frappe.db.set_value("HD Ticket", ticket.name, "rescue_fleet_trip", trip.name, update_modified=True)
    nav_url = "https://google.com" + f"/maps/dir/?api=1&origin={d_lat},{d_lng}&destination={lat},{lng}&travelmode=driving"
    ticket.add_comment(
        "Comment",
        text=f"<b>Rescue Fleet Trip Planned:</b> <b><a href='/desk/fleet-trip/{trip.name}'>{trip.name}</a></b> ({dist_km} km, ~{eta_mins} mins) — <a href='{nav_url}' target='_blank'>Open Google Maps Route</a>."
    )
    frappe.db.commit()
    return {"trip": trip.name, "distance_km": dist_km, "eta_mins": eta_mins, "nav_url": nav_url}

def recalculate_open_tickets_on_depot_change(doc, method=None):
    """Recalculates distance_from_depot_km & estimated_travel_mins on all open GPS tickets when Depot GPS changes."""
    d_lat = flt(getattr(doc, "depot_latitude", 0))
    d_lng = flt(getattr(doc, "depot_longitude", 0))
    if not d_lat or not d_lng:
        return

    open_gps_tickets = frappe.db.sql("""
        SELECT name, breakdown_latitude, breakdown_longitude
        FROM `tabHD Ticket`
        WHERE status NOT IN ('Closed', 'Resolved')
          AND COALESCE(breakdown_latitude, 0) != 0
          AND COALESCE(breakdown_longitude, 0) != 0
    """, as_dict=True)

    for tk in open_gps_tickets:
        dist_km, eta_mins = _calc_road_distance_and_eta(d_lat, d_lng, flt(tk.breakdown_latitude), flt(tk.breakdown_longitude))
        frappe.db.set_value("HD Ticket", tk.name, {
            "distance_from_depot_km": dist_km,
            "estimated_travel_mins": eta_mins,
        }, update_modified=False)
