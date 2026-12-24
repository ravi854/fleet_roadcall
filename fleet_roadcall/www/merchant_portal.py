import base64
import hashlib
import hmac
import re
import time
import urllib.parse
import frappe
from frappe.utils import flt, today
from fleet_roadcall.www.roadside_sos import _sign_challenge, get_sos_challenge

no_cache = 1

def generate_merchant_token(ticket_name):
    secret = str(frappe.local.conf.get("encryption_key") or "a1its-merchant-secret").encode("utf-8")
    return hmac.new(secret, (ticket_name or "").encode("utf-8"), hashlib.sha256).hexdigest()[:24]

def _verify_merchant_antispam(honeypot, challenge_ans, challenge_ts, challenge_sig, action_prefix, max_per_15m=10, text_blob=""):
    # 1. Honeypot trap
    if (honeypot or "").strip():
        frappe.throw("Automated submission blocked.")

    # 2. Signed math challenge + minimum 3-second dwell timer
    try:
        ts_int = int(challenge_ts or 0)
        ans_int = int(str(challenge_ans or "").strip())
    except Exception:
        frappe.throw("Please answer the Security Check math question before continuing.")

    now_ts = int(time.time())
    if ts_int <= 0 or (now_ts - ts_int) < 3:
        frappe.throw("Submission too fast. Please wait a moment and try again.")
    if (now_ts - ts_int) > 3600:
        frappe.throw("Security check expired. Please refresh the page and try again.")

    expected_sig = _sign_challenge(ts_int, ans_int)
    if not hmac.compare_digest(str(challenge_sig or "").strip(), expected_sig):
        frappe.throw("Incorrect Security Check answer. Please check the math question and try again.")

    # 3. Redis IP rate limiting
    cache = frappe.cache()
    ip = getattr(frappe.local, "request_ip", None) or "unknown-ip"
    ip_key = f"mp_{action_prefix}_ip:{ip}"
    ip_cnt = int(cache.get_value(ip_key) or 0)
    if ip_cnt >= max_per_15m:
        frappe.throw("Too many requests from your connection. Please try again shortly.")

    # 4. Link / script injection filter
    if text_blob:
        low = text_blob.lower()
        if any(bad in low for bad in ("http://", "https://", "www.", "<script", "viagra", "crypto", "seo ")):
            frappe.throw("Invalid characters or links detected in submission.")

    cache.set_value(ip_key, ip_cnt + 1, expires_in_sec=900)

@frappe.whitelist()
def get_merchant_portal_url(ticket_name):
    if not ticket_name or not frappe.db.exists("HD Ticket", ticket_name):
        frappe.throw("Ticket not found.")
    tok = generate_merchant_token(ticket_name)
    base = frappe.utils.get_url().rstrip("/")
    return base + "/merchant-portal?ticket=" + urllib.parse.quote(ticket_name) + "&token=" + tok

@frappe.whitelist(allow_guest=True)
def lookup_merchant_ticket_link(ticket_ref, vehicle_reg="", honeypot="", challenge_ans="", challenge_ts="", challenge_sig=""):
    t_name = (ticket_ref or "").strip()
    v_reg = (vehicle_reg or "").strip().upper()
    if not t_name:
        frappe.throw("Please enter the Roadside Ticket Reference.")
    if not v_reg or len(v_reg) < 4:
        frappe.throw("Please enter the Vehicle Registration Number to verify your job.")

    _verify_merchant_antispam(honeypot, challenge_ans, challenge_ts, challenge_sig, action_prefix="lookup", max_per_15m=12, text_blob=f"{t_name} {v_reg}")

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        if not frappe.db.exists("HD Ticket", t_name):
            if t_name.isdigit() and frappe.db.exists("HD Ticket", t_name.zfill(4)):
                t_name = t_name.zfill(4)
            else:
                frappe.throw("Roadside Ticket reference and Vehicle Registration did not match any open job.")

        tk = frappe.get_doc("HD Ticket", t_name)
        tk_reg = ((getattr(tk, "vehicle_unit", None) or getattr(tk, "unlisted_reg_no", None) or "")).strip().upper()
        if not tk_reg or (v_reg not in tk_reg and tk_reg not in v_reg):
            frappe.throw("Roadside Ticket reference and Vehicle Registration did not match any open job.")

        tok = generate_merchant_token(t_name)
        return {"url": f"/merchant-portal?ticket={urllib.parse.quote(t_name)}&token={tok}"}
    finally:
        frappe.set_user(orig_user)

def get_context(context):
    context.no_cache = 1
    t_name = (frappe.form_dict.get("ticket") or "").strip()
    token = (frappe.form_dict.get("token") or "").strip()
    context.valid = False
    context.show_lookup = False
    context.error_msg = ""

    ch = get_sos_challenge()
    context.challenge_question = ch["question"]
    context.challenge_ts = ch["ts"]
    context.challenge_sig = ch["sig"]

    if not t_name and not token:
        context.show_lookup = True
        return

    if not t_name or not frappe.db.exists("HD Ticket", t_name):
        context.show_lookup = True
        context.error_msg = "Roadside Ticket reference was not found. Enter a valid Ticket Reference & Vehicle Reg below."
        return
    if not hmac.compare_digest(token, generate_merchant_token(t_name)):
        context.show_lookup = True
        context.error_msg = "Security token expired or invalid. Verify your Ticket Reference & Vehicle Reg below."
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
def submit_merchant_quote_and_photos(
    ticket_name,
    token,
    merchant_name,
    vmrs_code="",
    repair_desc="",
    labour_hours=0,
    labour_rate=650,
    parts_amount=0,
    vendor_invoice_no="",
    photo_base64="",
    photo_filename="worn_part.jpg",
    honeypot="",
    challenge_ans="",
    challenge_ts="",
    challenge_sig="",
):
    if not ticket_name or not frappe.db.exists("HD Ticket", ticket_name):
        frappe.throw("Ticket not found.")
    if not hmac.compare_digest((token or "").strip(), generate_merchant_token(ticket_name)):
        frappe.throw("Invalid security token.")
    if not (merchant_name or "").strip():
        frappe.throw("Please enter your Workshop / Merchant Name.")

    _verify_merchant_antispam(
        honeypot,
        challenge_ans,
        challenge_ts,
        challenge_sig,
        action_prefix="submit",
        max_per_15m=5,
        text_blob=f"{merchant_name} {repair_desc} {vendor_invoice_no}",
    )

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        tk = frappe.get_doc("HD Ticket", ticket_name)

        file_url = ""
        if photo_base64 and ";base64," in photo_base64:
            header, b64_data = photo_base64.split(";base64,", 1)
            if not header.lower().startswith("data:image/"):
                frappe.throw("Only valid image files are allowed for worn-part photos.")
            raw_bytes = base64.b64decode(b64_data)
            if len(raw_bytes) > 6 * 1024 * 1024:
                frappe.throw("Uploaded photo exceeds 6 MB maximum size.")
            safe_fname = re.sub(r"[^A-Za-z0-9._-]", "_", photo_filename or "worn_part.jpg")[:60]
            fdoc = frappe.get_doc({
                "doctype": "File",
                "file_name": f"{ticket_name}_{safe_fname}",
                "attached_to_doctype": "HD Ticket",
                "attached_to_name": ticket_name,
                "content": raw_bytes,
                "is_private": 0,
            })
            fdoc.save(ignore_permissions=True)
            file_url = fdoc.file_url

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
