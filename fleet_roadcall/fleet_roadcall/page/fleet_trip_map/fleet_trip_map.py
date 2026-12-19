import frappe
from frappe.utils import cint, flt, nowdate

@frappe.whitelist()
def get_live_fleet_map_data(trip_date=None, status_filter="Active"):
    """Returns active Fleet Trips, live GPS positions, Convoy groups, and Route waypoint polylines."""
    conditions = ["t.trip_status != 'Cancelled'"]
    params = {}

    if status_filter == "Alerts Only":
        conditions.append("t.trip_status IN ('Deviated', 'Escalated')")
    elif status_filter == "Active":
        conditions.append("t.trip_status IN ('Planned', 'En Route', 'Deviated', 'Escalated')")
    elif trip_date:
        conditions.append("t.trip_date = %(trip_date)s")
        params["trip_date"] = trip_date

    where_sql = " AND ".join(conditions)

    trips = frappe.db.sql(f"""
        SELECT
            t.name,
            t.trip_date,
            t.trip_status,
            t.vehicle_unit,
            v.registration_number,
            v.make,
            v.model,
            t.driver,
            e.employee_name AS driver_name,
            t.driver_mobile,
            t.route,
            r.corridor_direction,
            t.convoy_group_id,
            t.current_lat,
            t.current_lng,
            t.current_speed_kmh,
            t.last_ping_time,
            t.distance_from_route_m,
            t.deviation_count,
            t.escalated_to_mgmt
        FROM `tabFleet Trip` t
        LEFT JOIN `tabVehicle Unit` v ON t.vehicle_unit = v.name
        LEFT JOIN `tabEmployee` e ON t.driver = e.name
        LEFT JOIN `tabFleet Route` r ON t.route = r.name
        WHERE {where_sql}
        ORDER BY FIELD(t.trip_status, 'Escalated', 'Deviated', 'En Route', 'Planned', 'Completed'), t.modified DESC
    """, params, as_dict=True)

    route_names = list({t.route for t in trips if t.route})
    routes_map = {}
    if route_names:
        wps = frappe.get_all(
            "Fleet Route Waypoint",
            filters={"parent": ["in", route_names]},
            fields=["parent", "idx", "stop_name", "latitude", "longitude", "corridor_tolerance_m"],
            order_by="parent asc, idx asc"
        )
        for w in wps:
            routes_map.setdefault(w.parent, []).append({
                "idx": w.idx,
                "stop_name": w.stop_name,
                "lat": flt(w.latitude),
                "lng": flt(w.longitude),
                "tolerance_m": cint(w.corridor_tolerance_m or 500),
            })

    convoys = sorted({t.convoy_group_id for t in trips if t.convoy_group_id})

    return {
        "trips": trips,
        "routes": routes_map,
        "convoys": convoys,
        "today": nowdate(),
    }
