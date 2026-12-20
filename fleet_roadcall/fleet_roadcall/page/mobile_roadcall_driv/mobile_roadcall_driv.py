import frappe
from frappe.utils import cint, flt, now_datetime
from fleet_roadcall.trip_tracking import ingest_gps_ping
from fleet_roadcall.dispatch import update_ticket_gps_and_distance

@frappe.whitelist()
def get_mobile_driver_context():
    trips = frappe.db.sql("""
        SELECT t.name, t.trip_status, t.vehicle_unit, v.registration_number, t.route, t.convoy_group_id, t.distance_from_route_m
        FROM `tabFleet Trip` t
        LEFT JOIN `tabVehicle Unit` v ON t.vehicle_unit = v.name
        WHERE t.trip_status IN ('Planned', 'En Route', 'Deviated', 'Escalated')
        ORDER BY t.modified DESC
        LIMIT 30
    """, as_dict=True)

    tickets = frappe.db.sql("""
        SELECT name, subject, status, vehicle_unit, breakdown_category, breakdown_location, workshop_job_card
        FROM `tabHD Ticket`
        WHERE status NOT IN ('Closed', 'Resolved') AND vehicle_unit IS NOT NULL
        ORDER BY modified DESC
        LIMIT 25
    """, as_dict=True)

    vehicles = frappe.get_all(
        "Vehicle Unit",
        filters={"ownership_type": ["!=", "Sold"]},
        fields=["name", "registration_number", "vin_number", "make", "model", "current_odometer"],
        order_by="registration_number asc",
        limit=200
    )

    return {"trips": trips, "tickets": tickets, "vehicles": vehicles}

@frappe.whitelist()
def mobile_send_gps_update(trip_name, latitude, longitude, speed_kmh=0):
    return ingest_gps_ping(trip_name, latitude, longitude, speed_kmh)

@frappe.whitelist()
def mobile_trigger_sos(vehicle_unit, breakdown_category, latitude=None, longitude=None, notes=""):
    veh = frappe.get_doc("Vehicle Unit", vehicle_unit)
    reg = getattr(veh, "registration_number", None) or veh.name
    gps_str = ""
    if latitude and longitude:
        gps_str = f"GPS Pin: https://google.com{flt(latitude):.6f},{flt(longitude):.6f} ({flt(latitude):.6f}, {flt(longitude):.6f})"

    loc_text = f"{notes} | {gps_str}".strip(" |") if (notes or gps_str) else "Mobile SOS Triggered"
    user_full = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user

    ticket = frappe.get_doc({
        "doctype": "HD Ticket",
        "subject": f"[MOBILE SOS] {breakdown_category} — {reg}",
        "description": f"<b>Mobile Driver SOS</b><br>Vehicle: {reg}<br>Driver/User: {user_full}<br>Category: {breakdown_category}<br>{loc_text}",
        "customer": getattr(veh, "customer", None),
        "vehicle_unit": veh.name,
        "caller_name": user_full,
        "breakdown_category": breakdown_category,
        "breakdown_location": loc_text,
        "priority": "Urgent",
    })
    ticket.insert(ignore_permissions=True)
    if latitude and longitude:
        update_ticket_gps_and_distance(ticket.name, latitude, longitude)
    frappe.db.commit()
    return ticket.name

@frappe.whitelist()
def mobile_log_fuel(vehicle_unit, odometer_km, litres_filled, price_per_litre, sensor_after_l=0, trip_name=None):
    default_co = frappe.db.get_single_value("Global Defaults", "default_company")
    log = frappe.get_doc({
        "doctype": "Fleet Fuel Log",
        "company": default_co,
        "log_type": "Fuel Card / Bowser Refill",
        "log_datetime": now_datetime(),
        "vehicle_unit": vehicle_unit,
        "trip": trip_name or None,
        "odometer_km": cint(odometer_km),
        "litres_filled": flt(litres_filled),
        "price_per_litre": flt(price_per_litre),
        "sensor_fuel_after_l": flt(sensor_after_l),
        "station_or_card_ref": "Mobile Driver App",
    })
    log.insert(ignore_permissions=True)
    frappe.db.commit()
    return {"name": log.name, "fraud_flag": log.fraud_flag, "l100": log.actual_l_per_100km, "total_cost": log.total_fuel_cost}
