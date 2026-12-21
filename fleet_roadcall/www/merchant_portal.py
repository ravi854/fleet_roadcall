import hashlib
import hmac
import urllib.parse
import frappe
from frappe.utils import flt, today

no_cache = 1

def generate_merchant_token(ticket_name):
    secret = str(frappe.local.conf.get("encryption_key") or "a1its-merchant-secret").encode("utf-8")
    return hmac.new(secret, (ticket_name or "").encode("utf-8"), hashlib.sha256).hexdigest()[:24]

@frappe.whitelist()
def get_merchant_portal_url(ticket_name):
    if not ticket_name or not frappe.db.exists("HD Ticket", ticket_name):
        frappe.throw("Ticket not found.")
    tok = generate_merchant_token(ticket_name)
    base = frappe.utils.get_url().rstrip("/")
    return base + "/merchant-portal?ticket=" + urllib.parse.quote(ticket_name) + "&token=" + tok

def get_context(context):
    context.no_cache = 1
    t_name = (frappe.form_dict.get("ticket") or "").strip()
    token = (frappe.form_dict.get("token") or "").strip()
    context.valid = False
    context.error_msg = ""

    if not t_name or not frappe.db.exists("HD Ticket", t_name):
        context.error_msg = "Invalid or missing Roadside Ticket reference."
        return
    if not hmac.compare_digest(token, generate_merchant_token(t_name)):
        context.error_msg = "Invalid Merchant Portal security token."
        return

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        tk = frappe.get_doc("HD Ticket", t_name)
        vmrs_list = frappe.get_all(
            "VMRS Repair Code",
            fields=["vmrs_code", "description", "benchmark_labour_hours", "benchmark_max_part_rate"],
            order_by="vmrs_code asc",
        )
        context.valid = True
        context.ticket = tk
        context.token = token
        context.vmrs_list = vmrs_list
    finally:
        frappe.set_user(orig_user)

@frappe.whitelist(allow_guest=True)
def submit_merchant_quote_and_photos(ticket_name, token, merchant_name, vmrs_code="", repair_desc="", labour_hours=0, labour_rate=650, parts_amount=0, vendor_invoice_no="", photo_base64="", photo_filename="worn_part.jpg"):
    if not ticket_name or not frappe.db.exists("HD Ticket", ticket_name):
        frappe.throw("Ticket not found.")
    if not hmac.compare_digest((token or "").strip(), generate_merchant_token(ticket_name)):
        frappe.throw("Invalid security token.")
    if not (merchant_name or "").strip():
        frappe.throw("Please enter your Workshop / Merchant Name.")

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        tk = frappe.get_doc("HD Ticket", ticket_name)

        # Save uploaded worn-part photo if provided
        file_url = ""
        if photo_base64 and ";base64," in photo_base64:
            import base64
            b64_data = photo_base64.split(";base64,", 1)[1]
            raw_bytes = base64.b64decode(b64_data)
            fdoc = frappe.get_doc({
                "doctype": "File",
                "file_name": f"{ticket_name}_{photo_filename}",
                "attached_to_doctype": "HD Ticket",
                "attached_to_name": ticket_name,
                "content": raw_bytes,
                "is_private": 0,
            })
            fdoc.save(ignore_permissions=True)
            file_url = fdoc.file_url

        # Create vetted Quotation from Merchant submission
        veh_name = getattr(tk, "vehicle_unit", None)
        cust = frappe.db.get_value("Vehicle Unit", veh_name, "customer") if veh_name else None
        if not cust:
            cust = frappe.db.get_value("Customer", {}, "name")

        ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
        for code, iname in [("MERCHANT-LABOUR", "External Workshop Labour"), ("MERCHANT-PARTS", "External Workshop Parts")]:
            if not frappe.db.exists("Item", code):
                frappe.get_doc({"doctype": "Item", "item_code": code, "item_name": iname, "item_group": ig, "stock_uom": "Nos", "is_stock_item": 0}).insert(ignore_permissions=True)

        default_co = frappe.db.get_single_value("Global Defaults", "default_company")
        qtn = frappe.new_doc("Quotation")
        if default_co:
            qtn.company = default_co
        qtn.quotation_to = "Customer"
        qtn.party_name = cust
        qtn.transaction_date = today()
        if veh_name and frappe.db.has_column("Quotation", "custom_vehicle"):
            qtn.custom_vehicle = veh_name

        if flt(labour_hours) > 0:
            qtn.append("items", {
                "item_code": "MERCHANT-LABOUR",
                "item_name": f"Merchant Labour ({vmrs_code or 'General'}) — {merchant_name}",
                "description": f"Ticket: {ticket_name} | {repair_desc}",
                "qty": flt(labour_hours),
                "rate": flt(labour_rate) or 650.0,
            })
        if flt(parts_amount) > 0:
            qtn.append("items", {
                "item_code": "MERCHANT-PARTS",
                "item_name": f"Merchant Parts ({vmrs_code or 'General'}) — {merchant_name}",
                "description": f"Ticket: {ticket_name} | {repair_desc}",
                "qty": 1,
                "rate": flt(parts_amount),
            })

        if not qtn.items:
            frappe.throw("Please enter Labour Hours or Parts Amount.")

        default_tax = frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1, "company": qtn.company}, "name") or frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1}, "name")
        if default_tax:
            qtn.taxes_and_charges = default_tax
            qtn.set_taxes()

        qtn.insert(ignore_permissions=True)

        frappe.db.set_value("HD Ticket", ticket_name, {
            "roadside_quotation": qtn.name,
            "quote_approval_status": "Pending Customer Approval",
        }, update_modified=True)

        note_parts = [
            f"<b>Merchant Digital Quote Submitted:</b> <b>{qtn.name}</b> by <b>{frappe.utils.escape_html(merchant_name)}</b>",
            f"Total: <b>R {flt(qtn.grand_total):,.2f} Incl. VAT</b> | Vetting: <b>{getattr(qtn, 'spend_approval_routing', 'Checked')}</b>",
        ]
        if getattr(qtn, "vetting_flags_summary", None):
            note_parts.append(f"Alerts: {frappe.utils.escape_html(qtn.vetting_flags_summary)}")
        if vendor_invoice_no:
            note_parts.append(f"Merchant Invoice Ref: <b>{frappe.utils.escape_html(vendor_invoice_no)}</b>")
        if file_url:
            note_parts.append(f"Worn Part Photo: <a href='{file_url}' target='_blank'>View Uploaded Photo</a>")

        tk.add_comment("Comment", text="<br>".join(note_parts))
        frappe.db.commit()
        return {"quotation": qtn.name, "grand_total": flt(qtn.grand_total), "routing": getattr(qtn, "spend_approval_routing", "")}
    finally:
        frappe.set_user(orig_user)
