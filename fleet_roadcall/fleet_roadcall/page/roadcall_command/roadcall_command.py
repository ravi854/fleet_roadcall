import frappe
from frappe.utils import cint, flt

@frappe.whitelist()
def get_command_dashboard_data(status_filter="Open"):
    """Fetches combined Helpdesk Roadcall queue, In-House/3rd-Party dispatches, active Fleet Trips, and Fuel/Incident KPIs."""
    t_cond = "t.status NOT IN ('Closed', 'Resolved')" if status_filter == "Open" else "1=1"

    tickets = frappe.db.sql(f"""
        SELECT
            t.name,
            t.subject,
            t.status,
            t.priority,
            t.creation,
            t.vehicle_unit,
            v.registration_number,
            v.vin_number,
            v.make,
            v.model,
            t.contract_type,
            t.roadside_quotation,
            t.quote_approval_status,
            t.caller_name,
            t.caller_mobile,
            t.breakdown_category,
            t.breakdown_location,
            t.dispatch_mode,
            t.roadside_provider,
            t.workshop_job_card,
            jc.status AS job_card_status,
            t.provider_po
        FROM `tabHD Ticket` t
        LEFT JOIN `tabVehicle Unit` v ON t.vehicle_unit = v.name
        LEFT JOIN `tabWorkshop Job Card` jc ON t.workshop_job_card = jc.name
        WHERE {t_cond}
        ORDER BY FIELD(t.priority, 'Urgent', 'High', 'Medium', 'Low'), t.modified DESC
        LIMIT 50
    """, as_dict=True)

    trips = frappe.db.sql("""
        SELECT
            tr.name,
            tr.trip_status,
            tr.vehicle_unit,
            v.registration_number,
            tr.route,
            tr.convoy_group_id,
            tr.current_speed_kmh,
            tr.distance_from_route_m,
            tr.last_ping_time
        FROM `tabFleet Trip` tr
        LEFT JOIN `tabVehicle Unit` v ON tr.vehicle_unit = v.name
        WHERE tr.trip_status IN ('Planned', 'En Route', 'Deviated', 'Escalated')
        ORDER BY FIELD(tr.trip_status, 'Escalated', 'Deviated', 'En Route', 'Planned'), tr.modified DESC
        LIMIT 25
    """, as_dict=True)

    fuel_alerts = frappe.db.sql("""
        SELECT
            f.name,
            f.log_datetime,
            f.vehicle_unit,
            v.registration_number,
            f.fraud_flag,
            f.actual_l_per_100km,
            f.fraud_notes
        FROM `tabFleet Fuel Log` f
        LEFT JOIN `tabVehicle Unit` v ON f.vehicle_unit = v.name
        WHERE COALESCE(f.fraud_flag, 'Normal') != 'Normal'
        ORDER BY f.log_datetime DESC
        LIMIT 10
    """, as_dict=True)

    open_tickets_count = frappe.db.count("HD Ticket", {"status": ["not in", ["Closed", "Resolved"]]})
    urgent_tickets_count = frappe.db.count("HD Ticket", {"status": ["not in", ["Closed", "Resolved"]], "priority": "Urgent"})
    inhouse_active = frappe.db.count("HD Ticket", {"status": ["not in", ["Closed", "Resolved"]], "workshop_job_card": ["is", "set"]})
    third_party_active = frappe.db.count("HD Ticket", {"status": ["not in", ["Closed", "Resolved"]], "provider_po": ["is", "set"]})
    active_trips = frappe.db.count("Fleet Trip", {"trip_status": ["in", ["Planned", "En Route", "Deviated", "Escalated"]]})
    deviated_trips = frappe.db.count("Fleet Trip", {"trip_status": ["in", ["Deviated", "Escalated"]]})
    open_fines = frappe.db.count("Fleet Incident and Fine", {"status": ["in", ["Open / Unpaid", "Insurance Claim In Progress"]]}) if frappe.db.exists("DocType", "Fleet Incident and Fine") else 0

    return {
        "kpis": {
            "open_tickets": open_tickets_count,
            "urgent_tickets": urgent_tickets_count,
            "inhouse_active": inhouse_active,
            "third_party_active": third_party_active,
            "active_trips": active_trips,
            "deviated_trips": deviated_trips,
            "fuel_alerts": len(fuel_alerts),
            "open_fines": open_fines,
        },
        "tickets": tickets,
        "trips": trips,
        "fuel_alerts": fuel_alerts,
    }
