import math
import urllib.parse
import requests
import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime, nowdate

EARTH_RADIUS_M = 6371000.0

def _haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(flt(lat1)), math.radians(flt(lat2))
    dp = math.radians(flt(lat2) - flt(lat1))
    dl = math.radians(flt(lon2) - flt(lon1))
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))

def _point_to_segment_distance_m(plat, plon, alat, alon, blat, blon):
    """Computes minimum perpendicular distance in meters from point P to route segment A->B."""
    if alat == blat and alon == blon:
        return _haversine_m(plat, plon, alat, alon)

    # Local equirectangular projection around segment midpoint
    ref_lat = math.radians((alat + blat) / 2.0)
    kx = math.cos(ref_lat) * 111320.0
    ky = 110540.0

    ax, ay = alon * kx, alat * ky
    bx, by = blon * kx, blat * ky
    px, py = plon * kx, plat * ky

    dx, dy = bx - ax, by - ay
    seg_len_sq = dx * dx + dy * dy
    if seg_len_sq == 0:
        return math.hypot(px - ax, py - ay)

    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg_len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)

def _min_distance_to_route_m(lat, lng, waypoints):
    if not waypoints:
        return 0.0, 500
    if len(waypoints) == 1:
        wp = waypoints[0]
        return _haversine_m(lat, lng, wp.latitude, wp.longitude), cint(wp.corridor_tolerance_m or 500)

    best_dist = float("inf")
    best_tol = 500
    for i in range(len(waypoints) - 1):
        a, b = waypoints[i], waypoints[i + 1]
        d = _point_to_segment_distance_m(lat, lng, a.latitude, a.longitude, b.latitude, b.longitude)
        if d < best_dist:
            best_dist = d
            best_tol = cint(a.corridor_tolerance_m or b.corridor_tolerance_m or 500)
    return best_dist, best_tol

@frappe.whitelist()
def optimize_fleet_route(route_name):
    """Reorders intermediate stops using Nearest-Neighbor + 2-Opt TSP while keeping Origin (first) & Destination (last) fixed."""
    route = frappe.get_doc("Fleet Route", route_name)
    wps = list(route.waypoints or [])
    if len(wps) < 2:
        frappe.throw("Add at least 2 waypoints (Origin and Destination) before optimizing.")

    if len(wps) > 3:
        origin = wps[0]
        dest = wps[-1]
        middle = wps[1:-1]

        # Nearest-neighbor pass from origin
        ordered_mid = []
        cur = origin
        remaining = list(middle)
        while remaining:
            nxt = min(remaining, key=lambda w: _haversine_m(cur.latitude, cur.longitude, w.latitude, w.longitude))
            ordered_mid.append(nxt)
            remaining.remove(nxt)
            cur = nxt

        full_seq = [origin] + ordered_mid + [dest]

        # 2-Opt refinement on interior stops
        improved = True
        while improved:
            improved = False
            for i in range(1, len(full_seq) - 2):
                for j in range(i + 1, len(full_seq) - 1):
                    d_old = (
                        _haversine_m(full_seq[i - 1].latitude, full_seq[i - 1].longitude, full_seq[i].latitude, full_seq[i].longitude)
                        + _haversine_m(full_seq[j].latitude, full_seq[j].longitude, full_seq[j + 1].latitude, full_seq[j + 1].longitude)
                    )
                    d_new = (
                        _haversine_m(full_seq[i - 1].latitude, full_seq[i - 1].longitude, full_seq[j].latitude, full_seq[j].longitude)
                        + _haversine_m(full_seq[i].latitude, full_seq[i].longitude, full_seq[j + 1].latitude, full_seq[j + 1].longitude)
                    )
                    if d_new + 1.0 < d_old:
                        full_seq[i : j + 1] = reversed(full_seq[i : j + 1])
                        improved = True

        route.waypoints = []
        for idx, w in enumerate(full_seq, start=1):
            route.append("waypoints", {
                "idx": idx,
                "stop_name": w.stop_name,
                "latitude": w.latitude,
                "longitude": w.longitude,
                "corridor_tolerance_m": w.corridor_tolerance_m or route.default_tolerance_m or 500,
                "is_mandatory_stop": w.is_mandatory_stop,
            })

    total_m = sum(
        _haversine_m(route.waypoints[i].latitude, route.waypoints[i].longitude, route.waypoints[i + 1].latitude, route.waypoints[i + 1].longitude)
        for i in range(len(route.waypoints) - 1)
    )
    # Apply 1.22x road-winding factor over straight-line Haversine distance
    road_km = round((total_m / 1000.0) * 1.22, 2)
    est_mins = max(5, round((road_km / 65.0) * 60))

    route.optimized_distance_km = road_km
    route.estimated_duration_mins = est_mins
    route.save(ignore_permissions=True)
    frappe.db.commit()
    return {"optimized_distance_km": road_km, "estimated_duration_mins": est_mins}

@frappe.whitelist()
def group_same_direction_convoys(trip_date=None):
    """Groups Planned/En Route trips sharing the same Route or Corridor Heading on the same date into Convoy Groups."""
    trip_date = trip_date or nowdate()
    trips = frappe.db.sql("""
        SELECT t.name, t.route, r.corridor_direction
        FROM `tabFleet Trip` t
        LEFT JOIN `tabFleet Route` r ON t.route = r.name
        WHERE t.trip_date = %s AND t.trip_status IN ('Planned', 'En Route')
        ORDER BY r.corridor_direction ASC, t.planned_departure ASC, t.name ASC
    """, (trip_date,), as_dict=True)

    buckets = {}
    for t in trips:
        key = (t.corridor_direction or "General").upper().replace(" ", "-")
        buckets.setdefault(key, []).append(t.name)

    grouped_count = 0
    for direction_key, trip_names in buckets.items():
        if len(trip_names) >= 2:
            convoy_id = f"CONVOY-{trip_date.replace('-', '')}-{direction_key}"
            for tname in trip_names:
                frappe.db.set_value("Fleet Trip", tname, "convoy_group_id", convoy_id, update_modified=False)
                grouped_count += 1

    frappe.db.commit()
    return {"grouped_trips": grouped_count, "convoys_created": sum(1 for v in buckets.values() if len(v) >= 2)}

def _send_deviation_alert(trip, offset_m, is_escalation=False):
    maps_url = f"https://google.com{trip.current_lat},{trip.current_lng}"
    reg_no = frappe.db.get_value("Vehicle Unit", trip.vehicle_unit, "registration_number") or trip.vehicle_unit
    level = "URGENT MANAGEMENT ESCALATION: UNRECOVERED ROUTE DEVIATION" if is_escalation else "ROUTE DEVIATION ALERT"

    msg_text = (
        f"*{level}*\n"
        f"Trip: *{trip.name}* {f'(Convoy: {trip.convoy_group_id})' if trip.convoy_group_id else ''}\n"
        f"Vehicle: *{reg_no}*\n"
        f"Assigned Route: *{trip.route}*\n"
        f"Off-Route Distance: *{offset_m} meters*\n"
        f"Live GPS Pin: {maps_url}"
    )

    # 1. Desk Notification for Support/Management users
    for usr in frappe.db.sql_list("SELECT DISTINCT parent FROM `tabHas Role` WHERE role IN ('System Manager', 'Support Team') AND parenttype = 'User'"):
        if frappe.db.get_value("User", usr, "enabled"):
            try:
                frappe.get_doc({
                    "doctype": "Notification Log",
                    "subject": f"{level} — {reg_no} ({offset_m}m off route)",
                    "for_user": usr,
                    "type": "Alert",
                    "document_type": "Fleet Trip",
                    "document_name": trip.name,
                    "email_content": msg_text.replace("\n", "<br>")
                }).insert(ignore_permissions=True)
            except Exception:
                pass

    # 2. Email Alerts (Driver/Control Room on deviation, Management on escalation)
    raw_emails = (trip.escalation_emails or "").strip()
    if not raw_emails and frappe.db.exists("DocType", "Workshop Settings"):
        raw_emails = (frappe.db.get_single_value("Workshop Settings", "digest_recipient_emails") or "").strip()
    emails = [e.strip() for e in raw_emails.replace("\n", ",").split(",") if "@" in e]
    if emails:
        try:
            frappe.sendmail(
                recipients=emails,
                subject=f"{level}: {reg_no} ({trip.name})",
                message=f"<p>{msg_text.replace(chr(10), '<br>')}</p>",
                now=True
            )
        except Exception:
            pass

    # 3. WhatsApp Webhook Alert (to Driver on initial deviation; to Management on escalation)
    webhook = ""
    if frappe.db.exists("DocType", "Workshop Settings"):
        webhook = (frappe.db.get_single_value("Workshop Settings", "digest_whatsapp_webhook_url") or "").strip()

    target_phones = []
    if not is_escalation and trip.driver_mobile:
        target_phones.append(trip.driver_mobile)
    if trip.escalation_whatsapp:
        target_phones.append(trip.escalation_whatsapp)

    if webhook:
        for raw_ph in target_phones:
            digits = "".join(ch for ch in raw_ph if ch.isdigit())
            if digits.startswith("0") and len(digits) == 10:
                digits = "27" + digits[1:]
            if digits:
                try:
                    requests.post(webhook, json={"phone": digits, "message": msg_text}, timeout=6)
                except Exception:
                    pass

@frappe.whitelist()
def ingest_gps_ping(trip_name, latitude, longitude, speed_kmh=0):
    """Receives live GPS coordinates, checks route corridor deviation, triggers alerts & escalates unrecovered deviations."""
    trip = frappe.get_doc("Fleet Trip", trip_name)
    route = frappe.get_doc("Fleet Route", trip.route)

    lat = flt(latitude)
    lng = flt(longitude)
    spd = flt(speed_kmh)
    now_dt = now_datetime()

    dist_m, tol_m = _min_distance_to_route_m(lat, lng, route.waypoints)
    offset_m = int(round(dist_m))
    is_dev = 1 if offset_m > tol_m else 0

    frappe.get_doc({
        "doctype": "Fleet GPS Log",
        "trip": trip.name,
        "vehicle_unit": trip.vehicle_unit,
        "ping_time": now_dt,
        "latitude": lat,
        "longitude": lng,
        "speed_kmh": spd,
        "corridor_offset_m": offset_m,
        "is_deviated": is_dev,
    }).insert(ignore_permissions=True)

    trip.current_lat = lat
    trip.current_lng = lng
    trip.current_speed_kmh = spd
    trip.last_ping_time = now_dt
    trip.distance_from_route_m = offset_m

    if is_dev:
        if trip.trip_status not in ("Deviated", "Escalated"):
            trip.trip_status = "Deviated"
            trip.deviated_since = now_dt
            trip.deviation_count = cint(trip.deviation_count) + 1
            _send_deviation_alert(trip, offset_m, is_escalation=False)
            trip.add_comment("Comment", text=f"<b>Route Deviation Detected:</b> {offset_m}m off route (Max allowed: {tol_m}m).")
        else:
            # Check if driver failed to return within grace minutes -> Escalate to Management
            grace_mins = cint(route.escalation_grace_mins or 10)
            mins_off = (now_dt - get_datetime(trip.deviated_since or now_dt)).total_seconds() / 60.0
            if mins_off >= grace_mins and not cint(trip.escalated_to_mgmt):
                trip.trip_status = "Escalated"
                trip.escalated_to_mgmt = 1
                _send_deviation_alert(trip, offset_m, is_escalation=True)
                trip.add_comment("Comment", text=f"<b>ESCALATED TO MANAGEMENT:</b> Vehicle remained off-route for {int(mins_off)} mins ({offset_m}m offset).")
    else:
        # Driver returned back onto assigned route
        if trip.trip_status in ("Planned", "Deviated", "Escalated"):
            if trip.trip_status in ("Deviated", "Escalated"):
                trip.add_comment("Comment", text=f"<b>Route Recovered:</b> Vehicle returned within route corridor ({offset_m}m offset).")
            trip.trip_status = "En Route"
            trip.deviated_since = None
            trip.escalated_to_mgmt = 0

    trip.save(ignore_permissions=True)
    frappe.db.commit()
    return {
        "trip": trip.name,
        "trip_status": trip.trip_status,
        "offset_m": offset_m,
        "tolerance_m": tol_m,
        "escalated": cint(trip.escalated_to_mgmt),
    }

def check_route_deviation_escalations():
    """Scheduled background watchdog: escalates any Deviated trip that has not returned within grace minutes even if GPS pings pause."""
    now_dt = now_datetime()
    deviated_trips = frappe.get_all(
        "Fleet Trip",
        filters={"trip_status": "Deviated", "escalated_to_mgmt": 0},
        fields=["name", "route", "deviated_since", "distance_from_route_m"]
    )
    for row in deviated_trips:
        grace_mins = cint(frappe.db.get_value("Fleet Route", row.route, "escalation_grace_mins") or 10)
        mins_off = (now_dt - get_datetime(row.deviated_since or now_dt)).total_seconds() / 60.0
        if mins_off >= grace_mins:
            trip = frappe.get_doc("Fleet Trip", row.name)
            trip.trip_status = "Escalated"
            trip.escalated_to_mgmt = 1
            trip.save(ignore_permissions=True)
            _send_deviation_alert(trip, cint(trip.distance_from_route_m), is_escalation=True)
            trip.add_comment("Comment", text=f"<b>ESCALATED TO MANAGEMENT (Watchdog):</b> Driver failed to return to route after {int(mins_off)} mins.")
    frappe.db.commit()
