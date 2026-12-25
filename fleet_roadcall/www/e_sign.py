import urllib.parse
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


def _get_doc_evidence_photos(doc):
    photos = []
    before_photos = []
    after_photos = []
    notes = ""
    before_notes = ""
    after_notes = ""
    dt = getattr(doc, "doctype", "")

    def _collect_before(insp_doc):
        b_list = []
        b_note = getattr(insp_doc, "pre_existing_damage_notes", None) or ""
        for lbl, fn in [
            ("AI Marked Damage #1", "ai_annotated_photo_1"),
            ("AI Marked Damage #2", "ai_annotated_photo_2"),
            ("Before: Front / Bumper", "before_photo_front"),
            ("Before: Rear / Tailgate", "before_photo_rear"),
            ("Before: Left Side", "before_photo_left"),
            ("Before: Right Side", "before_photo_right"),
            ("Pre-Existing Issue #1", "before_photo_damage_1"),
            ("Pre-Existing Issue #2", "before_photo_damage_2"),
        ]:
            u = getattr(insp_doc, fn, None)
            if u:
                b_list.append({"label": lbl, "url": u})
        return b_list, b_note

    if dt == "Inspection_M":
        photos, notes = _collect_before(doc)
    elif dt == "Inspection_Out":
        after_notes = getattr(doc, "outgoing_qc_photo_notes", None) or ""
        for lbl, fn in [
            ("After: Completed Repair #1", "after_photo_1"),
            ("After: Replaced Parts #2", "after_photo_2"),
            ("After: Exterior Release #3", "after_photo_3"),
            ("After: Odometer Out #4", "after_photo_4"),
        ]:
            u = getattr(doc, fn, None)
            if u:
                after_photos.append({"label": lbl, "url": u})

        # Find linked Incoming Inspection (Inspection_M) via any field value or registration_number
        inc_name = None
        for f in doc.meta.fields:
            val = getattr(doc, f.fieldname, None)
            if isinstance(val, str) and val.strip() and frappe.db.exists("Inspection_M", val.strip()):
                inc_name = val.strip()
                break
        if not inc_name and getattr(doc, "registration_number", None):
            inc_name = frappe.db.get_value("Inspection_M", {"registration_number": doc.registration_number, "docstatus": ["<", 2]}, "name", order_by="modified desc")
        if inc_name and frappe.db.exists("Inspection_M", inc_name):
            inc_doc = frappe.get_doc("Inspection_M", inc_name)
            before_photos, before_notes = _collect_before(inc_doc)

    return {
        "photos": photos,
        "notes": notes,
        "before_photos": before_photos,
        "before_notes": before_notes,
        "after_photos": after_photos,
        "after_notes": after_notes,
    }


import random, time as _time
from fleet_roadcall.www.roadside_sos import _sign_challenge, get_sos_challenge

@frappe.whitelist(allow_guest=True)
def lookup_esign_document(doctype_label, doc_ref, honeypot="", challenge_ans="", challenge_ts="", challenge_sig=""):
    if (honeypot or "").strip():
        frappe.throw("Automated submission blocked.")
    try:
        ts_int = int(challenge_ts or 0)
        ans_int = int(str(challenge_ans or "").strip())
    except Exception:
        frappe.throw("Please answer the Security Check math question.")
    now_ts = int(_time.time())
    if ts_int <= 0 or (now_ts - ts_int) < 3 or (now_ts - ts_int) > 3600:
        frappe.throw("Security check expired or too fast. Please try again.")
    if not hmac.compare_digest(str(challenge_sig or "").strip(), _sign_challenge(ts_int, ans_int)):
        frappe.throw("Incorrect Security Check answer.")

    dt_map = {
        "Vehicle Check-In (Inspection_M)": "Inspection_M",
        "Outgoing QC (Inspection_Out)": "Inspection_Out",
        "Workshop Job Card": "Workshop Job Card",
        "Vehicle Deal Jacket": "Vehicle Deal Jacket",
        "Fleet Contract": "Fleet Contract",
    }
    dt = dt_map.get((doctype_label or "").strip(), (doctype_label or "").strip())
    dn = (doc_ref or "").strip()
    if not dt or not dn:
        frappe.throw("Please select the Document Type and enter the Document Reference.")

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        if not frappe.db.exists("DocType", dt) or not frappe.db.exists(dt, dn):
            frappe.throw("Document reference was not found. Please verify the number on your slip.")
        tok = generate_esign_token(dt, dn)
        return {"url": f"/e-sign?dt={urllib.parse.quote(dt)}&dn={urllib.parse.quote(dn)}&token={tok}"}
    finally:
        frappe.set_user(orig_user)

def get_context(context):
    context.no_cache = 1
    dt = (frappe.form_dict.get("dt") or "").strip()
    dn = (frappe.form_dict.get("dn") or "").strip()
    token = (frappe.form_dict.get("token") or "").strip()

    context.valid = False
    context.show_lookup = False
    _ch = get_sos_challenge()
    context.challenge_question = _ch['question']
    context.challenge_ts = _ch['ts']
    context.challenge_sig = _ch['sig']
    context.error_msg = ""

    if not dt and not dn and not token:
        context.show_lookup = True
        return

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
        _ev = _get_doc_evidence_photos(doc)
        context.evidence_photos = _ev['photos']
        context.evidence_notes = _ev['notes']
        context.before_photos = _ev['before_photos']
        context.before_notes = _ev['before_notes']
        context.after_photos = _ev['after_photos']
        context.after_notes = _ev['after_notes']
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
