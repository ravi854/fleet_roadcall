import frappe
from frappe.utils import add_months, cint, date_diff, flt, getdate, today

def recalculate_vehicle_service_schedule(doc, method=None):
    """Auto-calculates Next Service Due KM, Due Date, KM Remaining & Status on Vehicle Unit save."""
    interval_km = cint(getattr(doc, "service_interval_km", 0)) or 15000
    interval_mo = cint(getattr(doc, "service_interval_months", 0)) or 12
    cur_odo = flt(getattr(doc, "current_odometer", 0))
    last_odo = flt(getattr(doc, "last_service_odometer", 0))
    last_dt = getattr(doc, "last_service_date", None)

    next_km = round(last_odo + interval_km, 1)
    km_rem = round(next_km - cur_odo, 1)
    next_dt = add_months(getdate(last_dt), interval_mo) if last_dt else None

    days_rem = date_diff(next_dt, getdate(today())) if next_dt else 999

    if km_rem <= 0 or days_rem < 0:
        status = "OVERDUE"
    elif km_rem <= 1000 or days_rem <= 30:
        status = "Due Soon"
    else:
        status = "OK"

    doc.next_service_due_km = next_km
    doc.km_to_next_service = km_rem
    doc.next_service_due_date = next_dt
    doc.service_due_status = status

def reset_service_interval_on_job_card_submit(doc, method=None):
    """Resets Last Service Odometer & Date when a Scheduled Maintenance Workshop Job Card is completed/submitted."""
    veh_name = getattr(doc, "vehicle_unit", None)
    if not veh_name or not frappe.db.exists("Vehicle Unit", veh_name):
        return

    is_sched = cint(getattr(doc, "is_scheduled_service", 0)) or "[MANAGED MAINTENANCE]" in (getattr(doc, "customer_complaint", None) or "")
    if not is_sched:
        release_odo = flt(getattr(doc, "odometer_out", 0)) or flt(getattr(doc, "odometer_in", 0))
        if release_odo > flt(frappe.db.get_value("Vehicle Unit", veh_name, "current_odometer")):
            veh = frappe.get_doc("Vehicle Unit", veh_name)
            veh.current_odometer = release_odo
            recalculate_vehicle_service_schedule(veh)
            veh.save(ignore_permissions=True)
        return

    veh = frappe.get_doc("Vehicle Unit", veh_name)
    release_odo = flt(getattr(doc, "odometer_out", 0)) or flt(getattr(doc, "odometer_in", 0)) or flt(getattr(veh, "current_odometer", 0))
    if release_odo > flt(getattr(veh, "current_odometer", 0)):
        veh.current_odometer = release_odo

    veh.last_service_odometer = release_odo
    veh.last_service_date = today()
    recalculate_vehicle_service_schedule(veh)
    veh.save(ignore_permissions=True)

@frappe.whitelist()
def schedule_preventive_service_job_card(vehicle_unit, service_scope="Scheduled Preventive Maintenance Service"):
    """Creates a pre-booked Workshop Job Card for a vehicle due for Managed Maintenance."""
    veh = frappe.get_doc("Vehicle Unit", vehicle_unit)
    existing_open = frappe.db.get_value(
        "Workshop Job Card",
        {"vehicle_unit": veh.name, "docstatus": 0, "status": ["not in", ["Closed", "Completed", "Cancelled"]]},
        "name",
    )
    if existing_open:
        return {"job_card": existing_open, "existing": True}

    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    contract_type = ""
    cust = getattr(veh, "customer", None)
    if getattr(veh, "fleet_contract", None) and frappe.db.exists("Fleet Contract", veh.fleet_contract):
        fc = frappe.db.get_value("Fleet Contract", veh.fleet_contract, ["contract_type", "customer"], as_dict=True) or {}
        contract_type = fc.get("contract_type") or ""
        if not cust:
            cust = fc.get("customer")

    job_type = "Dealership Vehicle Recon" if "FML" in contract_type else "Customer Service / Repair"
    reg_no = getattr(veh, "registration_number", None) or veh.name

    jc = frappe.get_doc({
        "doctype": "Workshop Job Card",
        "company": default_co,
        "vehicle_unit": veh.name,
        "customer": cust,
        "job_type": job_type,
        "odometer_in": flt(getattr(veh, "current_odometer", 0)),
        "customer_complaint": f"[MANAGED MAINTENANCE] {service_scope} — {reg_no} (Due @ {flt(getattr(veh, 'next_service_due_km', 0)):,.0f} km)",
        "is_scheduled_service": 1,
        "status": "Check-In",
    })
    jc.insert(ignore_permissions=True)
    frappe.db.commit()
    return {"job_card": jc.name, "existing": False}

def send_daily_managed_maintenance_alerts():
    """Daily scheduler alert for vehicles Due Soon or OVERDUE for Managed Maintenance."""
    for v_name in frappe.get_all("Vehicle Unit", pluck="name"):
        v = frappe.get_doc("Vehicle Unit", v_name)
        old_st = getattr(v, "service_due_status", "OK")
        recalculate_vehicle_service_schedule(v)
        if v.service_due_status != old_st or v.km_to_next_service != frappe.db.get_value("Vehicle Unit", v_name, "km_to_next_service"):
            frappe.db.set_value("Vehicle Unit", v_name, {
                "next_service_due_km": v.next_service_due_km,
                "km_to_next_service": v.km_to_next_service,
                "next_service_due_date": v.next_service_due_date,
                "service_due_status": v.service_due_status,
            }, update_modified=False)

    due_vehicles = frappe.get_all(
        "Vehicle Unit",
        filters={"service_due_status": ["in", ["Due Soon", "OVERDUE"]]},
        fields=["name", "registration_number", "make", "model", "current_odometer", "next_service_due_km", "km_to_next_service", "next_service_due_date", "service_due_status"],
    )
    if not due_vehicles:
        return

    lines = [
        f"<li><b>{v.registration_number}</b> ({v.make or ''} {v.model or ''}) — <b>{v.service_due_status}</b> | Odo: {flt(v.current_odometer):,.0f} km | Due: {flt(v.next_service_due_km):,.0f} km ({flt(v.km_to_next_service):,.0f} km rem)</li>"
        for v in due_vehicles
    ]
    html = f"<b>Managed Maintenance Service Alert ({len(due_vehicles)} Vehicles):</b><ul>{''.join(lines)}</ul>"

    for usr in frappe.db.sql_list("SELECT DISTINCT parent FROM `tabHas Role` WHERE role IN ('System Manager', 'Workshop Manager', 'Support Team') AND parenttype = 'User'"):
        if frappe.db.get_value("User", usr, "enabled"):
            try:
                frappe.get_doc({
                    "doctype": "Notification Log",
                    "subject": f"Managed Maintenance Alert: {len(due_vehicles)} Vehicle(s) Due / Overdue",
                    "for_user": usr,
                    "type": "Alert",
                    "email_content": html,
                }).insert(ignore_permissions=True)
            except Exception:
                pass
    frappe.db.commit()
