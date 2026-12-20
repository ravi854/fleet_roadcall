import hashlib
import hmac
import urllib.parse
import frappe
from frappe.utils import now_datetime

no_cache = 1

ALLOWED_DOCTYPES = {
    "Workshop Job Card": "Workshop Repair Order & Gate Pass",
    "Inspection_M": "16-Point Vehicle Check-In Sheet",
    "Inspection_Out": "Outgoing QC & Vehicle Release Certificate",
    "Vehicle Deal Jacket": "Dealership Offer to Purchase & Delivery Pack",
    "HD Ticket": "24/7 Roadside Dispatch & Breakdown Sheet",
    "Fleet Contract": "Fleet Lease & Maintenance Contract Schedule",
    "Fleet Trip": "Fleet Trip Waybill & Convoy Manifest",
    "Fleet Incident and Fine": "AARTO Traffic Fine & Incident Notice",
}

def generate_esign_token(dt, dn):
    secret = str(frappe.local.conf.get("encryption_key") or "a1its-esign-secret").encode("utf-8")
    msg = f"{dt}::{dn}".encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()[:24]

@frappe.whitelist()
def get_esign_link_and_whatsapp(dt, dn):
    if dt not in ALLOWED_DOCTYPES or not frappe.db.exists(dt, dn):
        frappe.throw("Unsupported or missing document for E-Sign.")

    token = generate_esign_token(dt, dn)
    base = frappe.utils.get_url().rstrip("/")
    sign_url = (
        base
        + "/e-sign?dt="
        + urllib.parse.quote(dt)
        + "&dn="
        + urllib.parse.quote(dn)
        + "&token="
        + token
    )

    doc = frappe.get_doc(dt, dn)
    mobile = (
        getattr(doc, "caller_mobile", None)
        or getattr(doc, "contact_mobile", None)
        or getattr(doc, "mobile_no", None)
        or ""
    ).strip()

    if not mobile and getattr(doc, "vehicle_unit", None) and frappe.db.exists("Vehicle Unit", doc.vehicle_unit):
        from fleet_roadcall.dispatch import get_vehicle_caller_info
        mobile = (get_vehicle_caller_info(doc.vehicle_unit).get("caller_mobile") or "").strip()

    if not mobile and getattr(doc, "customer", None) and frappe.db.exists("Customer", doc.customer):
        mobile = (frappe.db.get_value("Customer", doc.customer, "mobile_no") or "").strip()

    digits = "".join(ch for ch in mobile if ch.isdigit())
    if digits.startswith("0") and len(digits) == 10:
        digits = "27" + digits[1:]

    title = ALLOWED_DOCTYPES[dt]
    wa_msg = (
        f"*DIGITAL DOCUMENT SIGNATURE REQUEST*\n"
        f"Document: *{title} ({dn})*\n"
        f"Please tap the link below to review and sign digitally on your phone:\n{sign_url}"
    )
    wa_url = ("https://wa.me" + "/" + digits + "?text=" + urllib.parse.quote(wa_msg)) if digits else ("https://wa.me" + "/?text=" + urllib.parse.quote(wa_msg))

    return {"sign_url": sign_url, "wa_url": wa_url, "title": title}

def get_context(context):
    context.no_cache = 1
    dt = (frappe.form_dict.get("dt") or "").strip()
    dn = (frappe.form_dict.get("dn") or "").strip()
    token = (frappe.form_dict.get("token") or "").strip()

    context.valid = False
    context.error_msg = ""

    if dt not in ALLOWED_DOCTYPES or not dn or not frappe.db.exists(dt, dn):
        context.error_msg = "Document link is invalid or does not exist."
        return

    if not hmac.compare_digest(token, generate_esign_token(dt, dn)):
        context.error_msg = "Invalid security token. Please open the exact link sent to you."
        return

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        doc = frappe.get_doc(dt, dn)
        comp_name = getattr(doc, "company", None) or frappe.db.get_single_value("Global Defaults", "default_company") or "Workshop & Fleet"
        comp = frappe.db.get_value("Company", comp_name, ["company_name", "tax_id"], as_dict=True) or {}

        rows = []
        for f in frappe.get_meta(dt).fields:
            if f.fieldtype in ("Data", "Link", "Select", "Date", "Datetime", "Currency", "Float", "Int", "Small Text"):
                if f.fieldname in ("naming_series", "amended_from", "signed_by_name", "signed_id_or_licence"):
                    continue
                val = doc.get(f.fieldname)
                if val not in (None, "", 0, 0.0):
                    rows.append({"label": f.label or f.fieldname, "value": str(val)})

        context.valid = True
        context.dt = dt
        context.dn = dn
        context.token = token
        context.doc_title = ALLOWED_DOCTYPES[dt]
        context.company_name = comp.get("company_name") or comp_name
        context.company_vat = comp.get("tax_id") or ""
        context.summary_rows = rows[:18]
        context.already_signed = bool(getattr(doc, "customer_signature", None))
        context.signed_by_name = getattr(doc, "signed_by_name", None) or ""
        context.signed_timestamp = str(getattr(doc, "signed_timestamp", None) or "")
        context.existing_signature = getattr(doc, "customer_signature", None) or ""
    finally:
        frappe.set_user(orig_user)

@frappe.whitelist(allow_guest=True)
def submit_digital_signature(dt, dn, token, signer_name, signer_id_no, signature_data_url):
    dt = (dt or "").strip()
    dn = (dn or "").strip()
    token = (token or "").strip()
    signer_name = (signer_name or "").strip()
    signer_id_no = (signer_id_no or "").strip()
    signature_data_url = (signature_data_url or "").strip()

    if dt not in ALLOWED_DOCTYPES or not dn or not frappe.db.exists(dt, dn):
        frappe.throw("Invalid document.")
    if not hmac.compare_digest(token, generate_esign_token(dt, dn)):
        frappe.throw("Invalid security token.")
    if not signer_name:
        frappe.throw("Please enter your Full Name.")
    if not signer_id_no:
        frappe.throw("Please enter your SA ID, SA Driver Licence, or Passport Number.")
    if not signature_data_url.startswith("data:image/png;base64,"):
        frappe.throw("Please draw your signature in the signature box before submitting.")

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        stamp = now_datetime()
        frappe.db.set_value(dt, dn, {
            "customer_signature": signature_data_url,
            "signed_by_name": signer_name,
            "signed_id_or_licence": signer_id_no,
            "signed_timestamp": stamp,
        }, update_modified=True)

        doc = frappe.get_doc(dt, dn)
        doc.add_comment(
            "Comment",
            text=f"<b>Digitally Signed Online:</b> By <b>{frappe.utils.escape_html(signer_name)}</b> "
                 f"(ID/Licence/Passport: <b>{frappe.utils.escape_html(signer_id_no)}</b>) on {stamp.strftime('%d %b %Y %H:%M')}."
        )
        frappe.db.commit()
        return {"status": "signed", "signed_on": stamp.strftime("%d %b %Y %H:%M")}
    finally:
        frappe.set_user(orig_user)
