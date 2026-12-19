import requests
import frappe
from frappe.utils import add_days, cint, flt, formatdate, getdate, nowdate

def _ensure_billing_items():
    ig = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "Services"
    for code, name in [
        ("FLEET-MONTHLY-LEASE", "Monthly Fleet / FML Contract Fee"),
        ("FLEET-EXCESS-KM", "Fleet Contract Excess Kilometres Charge"),
    ]:
        if not frappe.db.exists("Item", code):
            frappe.get_doc({
                "doctype": "Item",
                "item_code": code,
                "item_name": name,
                "item_group": ig,
                "stock_uom": "Nos",
                "is_stock_item": 0,
            }).insert(ignore_permissions=True)

@frappe.whitelist()
def generate_contract_monthly_invoice(contract_name, billing_date=None):
    """Generates a Sales Invoice for an active FML / Standard Fleet Contract including Excess KM charges and rolls closing odometers forward."""
    fc = frappe.get_doc("Fleet Contract", contract_name)
    if fc.docstatus != 1 or fc.status != "Active":
        frappe.throw(f"Contract <b>{fc.name}</b> must be Submitted and Active to bill.")

    b_date = getdate(billing_date or nowdate())
    _ensure_billing_items()

    si = frappe.new_doc("Sales Invoice")
    si.company = fc.company
    si.customer = fc.customer
    si.posting_date = b_date
    si.remarks = f"Monthly Fleet Billing: {fc.name} ({fc.contract_type}) | Period ending {formatdate(b_date, 'dd MMM yyyy')}"

    included_km = cint(fc.included_km_per_month)
    excess_rate = flt(fc.excess_km_rate)
    vehicles = list(fc.contract_vehicles or [])

    if vehicles:
        for row in vehicles:
            live_odo = cint(frappe.db.get_value("Vehicle Unit", row.vehicle_unit, "current_odometer") or 0)
            close_km = max(cint(row.closing_odometer), live_odo)
            open_km = cint(row.opening_odometer)
            driven_km = max(0, close_km - open_km)
            reg = row.registration_number or row.vehicle_unit
            veh_fee = flt(row.monthly_rate_excl) or flt(fc.monthly_fee_excl)

            if veh_fee > 0:
                si.append("items", {
                    "item_code": "FLEET-MONTHLY-LEASE",
                    "item_name": f"{fc.contract_type} — {reg}",
                    "description": f"Contract: {fc.name} | Vehicle: {reg} | Period KM: {open_km:,} to {close_km:,} ({driven_km:,} km)",
                    "qty": 1,
                    "rate": veh_fee,
                })

            if included_km > 0 and excess_rate > 0 and driven_km > included_km:
                over_km = driven_km - included_km
                si.append("items", {
                    "item_code": "FLEET-EXCESS-KM",
                    "item_name": f"Excess KM ({over_km:,} km) — {reg}",
                    "description": f"Driven {driven_km:,} km vs {included_km:,} km included ({over_km:,} excess km @ R {excess_rate:,.2f}/km)",
                    "qty": over_km,
                    "rate": excess_rate,
                })

            # Roll closing odometer forward as next month's opening odometer
            frappe.db.set_value("Fleet Contract Vehicle", row.name, {
                "opening_odometer": close_km,
                "closing_odometer": close_km,
            }, update_modified=False)
    else:
        if flt(fc.monthly_fee_excl) <= 0:
            frappe.throw("Please enter a Monthly Contract Fee or add vehicles to Contracted Vehicles first.")
        si.append("items", {
            "item_code": "FLEET-MONTHLY-LEASE",
            "item_name": f"{fc.contract_type} — {fc.name}",
            "description": f"Monthly Contract Fee for {fc.name} ({fc.customer_name})",
            "qty": 1,
            "rate": flt(fc.monthly_fee_excl),
        })

    if not si.items:
        frappe.throw("No billable monthly fee or excess km lines found on this contract.")

    default_tax = (
        frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1, "company": fc.company}, "name")
        or frappe.db.get_value("Sales Taxes and Charges Template", {"is_default": 1}, "name")
    )
    if default_tax:
        si.taxes_and_charges = default_tax
        si.set_taxes()

    si.insert(ignore_permissions=True)
    frappe.db.set_value("Fleet Contract", fc.name, {
        "last_billed_date": b_date,
        "last_invoice_ref": si.name,
    }, update_modified=False)
    fc.add_comment("Comment", text=f"<b>Monthly Contract Invoice Created:</b> <b>{si.name}</b> (R {flt(si.grand_total):,.2f} Incl. VAT).")
    frappe.db.commit()
    return si.name

@frappe.whitelist()
def run_bulk_monthly_contract_billing():
    """Generates monthly invoices for all Active submitted contracts not yet billed in the current calendar month."""
    today_dt = getdate(nowdate())
    month_prefix = today_dt.strftime("%Y-%m")
    contracts = frappe.get_all(
        "Fleet Contract",
        filters={"docstatus": 1, "status": "Active"},
        fields=["name", "last_billed_date"]
    )
    created = []
    for c in contracts:
        if c.last_billed_date and str(c.last_billed_date).startswith(month_prefix):
            continue
        try:
            inv = generate_contract_monthly_invoice(c.name, billing_date=today_dt)
            created.append(inv)
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"Bulk Contract Billing Error: {c.name}")
    return {"created_invoices": created, "count": len(created)}

@frappe.whitelist()
def check_natis_cof_prdp_expiries(force_manual=0):
    """Daily compliance watchdog: alerts management 30 days before NaTIS Licence Disc, COF, Driver Licence, or PrDP expiry."""
    today_dt = getdate(nowdate())
    warn_cutoff = add_days(today_dt, 30)
    alerts = []

    # 1. Check Vehicle NaTIS Licence Disc & COF Expiry
    vehicles = frappe.get_all(
        "Vehicle Unit",
        filters={"ownership_type": ["!=", "Sold"]},
        fields=["name", "registration_number", "make", "model", "natis_disc_expiry", "cof_expiry_date", "external_driver_name", "external_driver_licence_expiry", "external_driver_prdp_expiry", "last_compliance_alert_on"]
    )
    for v in vehicles:
        if not cint(force_manual) and v.last_compliance_alert_on and (today_dt - getdate(v.last_compliance_alert_on)).days < 7:
            continue
        reg = v.registration_number or v.name
        vehicle_issues = []
        if v.natis_disc_expiry and getdate(v.natis_disc_expiry) <= warn_cutoff:
            days = (getdate(v.natis_disc_expiry) - today_dt).days
            vehicle_issues.append(f"NaTIS Licence Disc {'EXPIRED' if days < 0 else f'expires in {days}d'} ({formatdate(v.natis_disc_expiry, 'dd MMM yyyy')})")
        if v.cof_expiry_date and getdate(v.cof_expiry_date) <= warn_cutoff:
            days = (getdate(v.cof_expiry_date) - today_dt).days
            vehicle_issues.append(f"COF {'EXPIRED' if days < 0 else f'expires in {days}d'} ({formatdate(v.cof_expiry_date, 'dd MMM yyyy')})")
        if getattr(v, "external_driver_licence_expiry", None) and getdate(v.external_driver_licence_expiry) <= warn_cutoff:
            days = (getdate(v.external_driver_licence_expiry) - today_dt).days
            vehicle_issues.append(f"Driver ({v.external_driver_name or 'External'}) Licence {'EXPIRED' if days < 0 else f'expires in {days}d'}")
        if getattr(v, "external_driver_prdp_expiry", None) and getdate(v.external_driver_prdp_expiry) <= warn_cutoff:
            days = (getdate(v.external_driver_prdp_expiry) - today_dt).days
            vehicle_issues.append(f"Driver ({v.external_driver_name or 'External'}) PrDP {'EXPIRED' if days < 0 else f'expires in {days}d'}")

        if vehicle_issues:
            alerts.append(f"Vehicle *{reg}*: " + " & ".join(vehicle_issues))
            frappe.db.set_value("Vehicle Unit", v.name, "last_compliance_alert_on", today_dt, update_modified=False)

    # 2. Check Employee Driver Licence & PrDP Expiry
    drivers = frappe.get_all(
        "Employee",
        filters={"status": "Active"},
        fields=["name", "employee_name", "drivers_licence_expiry", "prdp_expiry_date", "prdp_category"]
    )
    for d in drivers:
        d_issues = []
        if d.drivers_licence_expiry and getdate(d.drivers_licence_expiry) <= warn_cutoff:
            days = (getdate(d.drivers_licence_expiry) - today_dt).days
            d_issues.append(f"Driver Licence {'EXPIRED' if days < 0 else f'expires in {days}d'} ({formatdate(d.drivers_licence_expiry, 'dd MMM yyyy')})")
        if d.prdp_expiry_date and getdate(d.prdp_expiry_date) <= warn_cutoff:
            days = (getdate(d.prdp_expiry_date) - today_dt).days
            d_issues.append(f"PrDP ({d.prdp_category or 'Permit'}) {'EXPIRED' if days < 0 else f'expires in {days}d'} ({formatdate(d.prdp_expiry_date, 'dd MMM yyyy')})")
        if d_issues:
            alerts.append(f"Driver *{d.employee_name}*: " + " & ".join(d_issues))

    if not alerts:
        return {"status": "ok", "alerts_count": 0}

    summary_text = "*FLEET COMPLIANCE EXPIRY ALERT (NaTIS / COF / PrDP)*\n\n" + "\n".join(f"• {a}" for a in alerts)

    # Dispatch to Management Emails & WhatsApp Webhook from Workshop Settings
    raw_emails = ""
    webhook = ""
    raw_phones = ""
    if frappe.db.exists("DocType", "Workshop Settings"):
        ws = frappe.get_single("Workshop Settings")
        raw_emails = (getattr(ws, "digest_recipient_emails", None) or "").strip()
        webhook = (getattr(ws, "digest_whatsapp_webhook_url", None) or "").strip()
        raw_phones = (getattr(ws, "digest_whatsapp_numbers", None) or "").strip()

    emails = [e.strip() for e in raw_emails.replace("\n", ",").split(",") if "@" in e]
    if emails:
        try:
            frappe.sendmail(
                recipients=emails,
                subject=f"Fleet Compliance Alert: {len(alerts)} Vehicle/Driver Expiry Warning(s)",
                message=f"<p>{summary_text.replace(chr(10), '<br>')}</p>",
                now=True
            )
        except Exception:
            pass

    if webhook and raw_phones:
        for ph in ["".join(ch for ch in p if ch.isdigit()) for p in raw_phones.replace("\n", ",").split(",")]:
            if ph:
                try:
                    requests.post(webhook, json={"phone": ph, "message": summary_text}, timeout=8)
                except Exception:
                    pass

    frappe.db.commit()
    return {"status": "sent", "alerts_count": len(alerts), "summary": summary_text}
