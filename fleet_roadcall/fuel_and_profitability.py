import requests
import frappe
from frappe.utils import cint, flt

def _send_fuel_alert(doc, veh_reg, status_label, reasons):
    msg = (
        f"*FUEL SECURITY / LOW LEVEL ALERT*\n"
        f"Log: *{doc.name}* | Vehicle: *{veh_reg}*\n"
        f"Status: *{status_label}*\n"
        f"Odometer: *{cint(doc.odometer_km):,} km*\n"
        f"Details: {'; '.join(reasons)}"
    )

    for usr in frappe.db.sql_list("SELECT DISTINCT parent FROM `tabHas Role` WHERE role IN ('System Manager', 'Support Team') AND parenttype = 'User'"):
        if frappe.db.get_value("User", usr, "enabled"):
            try:
                frappe.get_doc({
                    "doctype": "Notification Log",
                    "subject": f"{status_label}: {veh_reg} ({doc.name})",
                    "for_user": usr,
                    "type": "Alert",
                    "document_type": "Fleet Fuel Log",
                    "document_name": doc.name,
                    "email_content": msg.replace("\n", "<br>")
                }).insert(ignore_permissions=True)
            except Exception:
                pass

    if frappe.db.exists("DocType", "Workshop Settings"):
        ws = frappe.get_single("Workshop Settings")
        raw_emails = (getattr(ws, "digest_recipient_emails", None) or "").strip()
        emails = [e.strip() for e in raw_emails.replace("\n", ",").split(",") if "@" in e]
        if emails:
            try:
                frappe.sendmail(recipients=emails, subject=f"{status_label}: {veh_reg}", message=f"<p>{msg.replace(chr(10), '<br>')}</p>", now=True)
            except Exception:
                pass

        webhook = (getattr(ws, "digest_whatsapp_webhook_url", None) or "").strip()
        raw_phones = (getattr(ws, "digest_whatsapp_numbers", None) or "").strip()
        if webhook and raw_phones:
            for ph in ["".join(ch for ch in p if ch.isdigit()) for p in raw_phones.replace("\n", ",").split(",")]:
                if ph:
                    try:
                        requests.post(webhook, json={"phone": ph, "message": msg}, timeout=6)
                    except Exception:
                        pass

def validate_fleet_fuel_log(doc, method=None):
    """Calculates fuel cost, L/100km consumption, and detects siphoning theft, overfills, or low fuel levels."""
    doc.total_fuel_cost = round(flt(doc.litres_filled) * flt(doc.price_per_litre), 2)

    veh = frappe.get_doc("Vehicle Unit", doc.vehicle_unit)
    tank_cap = flt(getattr(veh, "fuel_tank_capacity_l", 80) or 80)
    expected_l100 = flt(getattr(veh, "expected_l_per_100km", 12.5) or 12.5)
    veh_reg = getattr(veh, "registration_number", None) or veh.name

    prev = frappe.db.sql("""
        SELECT name, odometer_km, sensor_fuel_after_l
        FROM `tabFleet Fuel Log`
        WHERE vehicle_unit = %s AND name != %s
        ORDER BY log_datetime DESC, creation DESC
        LIMIT 1
    """, (doc.vehicle_unit, doc.name or ""), as_dict=True)

    km_diff = 0
    prev_sensor = 0.0
    if prev:
        if cint(doc.odometer_km) > cint(prev[0].odometer_km):
            km_diff = cint(doc.odometer_km) - cint(prev[0].odometer_km)
        prev_sensor = flt(prev[0].sensor_fuel_after_l)

    doc.km_since_last_fill = km_diff

    if km_diff > 0 and flt(doc.litres_filled) > 0:
        doc.actual_l_per_100km = round((flt(doc.litres_filled) / km_diff) * 100.0, 2)
    else:
        doc.actual_l_per_100km = 0.0

    fraud_reasons = []
    low_fuel = False
    after_l = flt(getattr(doc, "sensor_fuel_after_l", 0))

    if flt(doc.litres_filled) > (tank_cap * 1.03):
        fraud_reasons.append(f"Overfill Fraud: {flt(doc.litres_filled):.1f}L filled exceeds {tank_cap:.0f}L tank capacity")

    if prev_sensor > 0 and after_l > 0:
        expected_burn = (km_diff / 100.0) * expected_l100
        expected_level = prev_sensor + flt(doc.litres_filled) - expected_burn
        unexplained_drop = expected_level - after_l
        if unexplained_drop >= 12.0:
            fraud_reasons.append(f"Siphoning / Theft Alert: {unexplained_drop:.1f}L unexplained fuel drop (Before: {prev_sensor:.1f}L, After: {after_l:.1f}L)")

    if flt(doc.actual_l_per_100km) > (expected_l100 * 1.25):
        fraud_reasons.append(f"High Consumption Spike: {doc.actual_l_per_100km} L/100km vs {expected_l100} L/100km baseline")

    if after_l > 0 and after_l < (tank_cap * 0.15):
        low_fuel = True
        fraud_reasons.append(f"Low Fuel Reserve: {after_l:.1f}L remaining (<15% of {tank_cap:.0f}L tank)")

    prev_flag = getattr(doc, "fraud_flag", "Normal")
    if any("Fraud" in r or "Theft" in r or "Spike" in r for r in fraud_reasons):
        new_flag = "Suspected Fraud / Theft"
    elif low_fuel:
        new_flag = "Low Fuel Reserve"
    else:
        new_flag = "Normal"

    doc.fraud_flag = new_flag
    doc.fraud_notes = "\n".join(fraud_reasons)

    updates = {}
    if after_l > 0:
        updates["current_fuel_level_l"] = after_l
    if cint(doc.odometer_km) > cint(getattr(veh, "current_odometer", 0)):
        updates["current_odometer"] = cint(doc.odometer_km)
    if updates:
        frappe.db.set_value("Vehicle Unit", veh.name, updates, update_modified=False)

    if new_flag != "Normal" and prev_flag != new_flag:
        _send_fuel_alert(doc, veh_reg, new_flag, fraud_reasons)

def after_fuel_log_save(doc, method=None):
    if getattr(doc, "trip", None) and frappe.db.exists("Fleet Trip", doc.trip):
        trip = frappe.get_doc("Fleet Trip", doc.trip)
        trip.save(ignore_permissions=True)

def calculate_trip_profitability(doc, method=None):
    fuel_sum = 0.0
    if doc.name and not doc.is_new():
        fuel_sum = flt(frappe.db.sql("SELECT COALESCE(SUM(total_fuel_cost), 0) FROM `tabFleet Fuel Log` WHERE trip = %s", (doc.name,))[0][0])

    exp_sum = round(sum(flt(e.amount_incl_vat) for e in getattr(doc, "trip_expenses", []) or []), 2)
    doc.fuel_cost_total = round(fuel_sum, 2)
    doc.expenses_cost_total = exp_sum
    doc.total_trip_cost = round(doc.fuel_cost_total + doc.expenses_cost_total, 2)

    km = cint(doc.actual_km_driven) or cint(round(flt(doc.optimized_distance_km)))
    doc.cost_per_km = round(doc.total_trip_cost / km, 2) if km > 0 else 0.0

    rev = flt(doc.trip_revenue)
    doc.net_trip_profit = round(rev - doc.total_trip_cost, 2)
    doc.trip_margin_pct = round((doc.net_trip_profit / rev) * 100.0, 1) if rev > 0 else 0.0
