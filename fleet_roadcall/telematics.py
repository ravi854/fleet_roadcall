import json
import hmac
import frappe
from frappe.utils import flt, now_datetime

def _extract_payload():
    """Normalizes JSON body, Traccar/Teltonika nested objects, or form/query parameters."""
    data = {}
    if frappe.form_dict:
        data.update(dict(frappe.form_dict))

    if frappe.request and frappe.request.data:
        try:
            body = json.loads(frappe.request.data.decode("utf-8"))
            if isinstance(body, dict):
                data.update(body)
        except Exception:
            pass

    if isinstance(data.get("position"), dict):
        pos = data["position"]
        for k in ("latitude", "longitude", "speed", "course", "altitude", "attributes"):
            if k in pos and k not in data:
                data[k] = pos[k]
        if isinstance(pos.get("attributes"), dict):
            data.update(pos["attributes"])

    if isinstance(data.get("device"), dict):
        dev = data["device"]
        data.setdefault("imei", dev.get("uniqueId") or dev.get("imei") or dev.get("id"))
        data.setdefault("registration_number", dev.get("name"))

    return data

def _verify_webhook_token(data):
    expected = ""
    if frappe.db.exists("DocType", "Workshop Settings"):
        expected = (frappe.db.get_single_value("Workshop Settings", "telematics_webhook_token") or "").strip()
    if not expected:
        return True

    provided = (
        data.get("token")
        or (frappe.request.headers.get("X-Telematics-Token") if frappe.request else "")
        or ""
    ).strip()

    if not provided or not hmac.compare_digest(provided, expected):
        frappe.throw("Invalid or missing Telematics Webhook Token.", frappe.PermissionError)

@frappe.whitelist(allow_guest=True)
def ingest_hardware_telematics():
    """
    Universal GPS & CAN-bus Hardware Webhook for Teltonika, Traccar, Webfleet, Mix Telematics & IoT trackers.
    """
    data = _extract_payload()
    _verify_webhook_token(data)

    imei = str(data.get("imei") or data.get("device_id") or data.get("uniqueId") or "").strip()
    reg_or_vin = str(data.get("registration_number") or data.get("reg_no") or data.get("vin_number") or "").strip().upper()

    lat = flt(data.get("lat") if data.get("lat") is not None else data.get("latitude"))
    lng = flt(data.get("lng") if data.get("lng") is not None else (data.get("lon") if data.get("lon") is not None else data.get("longitude")))
    if not lat or not lng:
        frappe.throw("Missing valid GPS latitude/longitude coordinates.")

    speed_kmh = flt(data.get("speed_kmh") if data.get("speed_kmh") is not None else data.get("speed"))
    if str(data.get("speed_unit") or "").lower() == "knots":
        speed_kmh = round(speed_kmh * 1.852, 1)

    raw_ign = data.get("ignition")
    ign_state = "Unknown"
    if raw_ign is not None:
        ign_state = "ON" if str(raw_ign).strip().lower() in ("1", "true", "on", "yes") else "OFF"

    odometer_km = flt(data.get("odometer_km") or data.get("odometer") or data.get("totalDistance"))
    if odometer_km > 10000000:
        odometer_km = round(odometer_km / 1000.0, 1)

    fuel_pct = data.get("fuel_pct") if data.get("fuel_pct") is not None else data.get("fuel_level_pct")
    fuel_pct_val = flt(fuel_pct) if fuel_pct is not None else None

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        veh_name = None
        if imei and frappe.db.has_column("Vehicle Unit", "gps_device_imei"):
            veh_name = frappe.db.get_value("Vehicle Unit", {"gps_device_imei": imei}, "name")
        if not veh_name and reg_or_vin:
            veh_name = (
                frappe.db.get_value("Vehicle Unit", {"registration_number": reg_or_vin}, "name")
                or frappe.db.get_value("Vehicle Unit", {"vin_number": reg_or_vin}, "name")
                or (reg_or_vin if frappe.db.exists("Vehicle Unit", reg_or_vin) else None)
            )

        if not veh_name:
            return {"status": "ignored", "reason": f"No Vehicle Unit matched IMEI={imei} or Reg/VIN={reg_or_vin}"}

        veh = frappe.get_doc("Vehicle Unit", veh_name)
        prev_fuel_pct = flt(getattr(veh, "last_fuel_level_pct", 0))
        tank_cap = flt(getattr(veh, "fuel_tank_capacity_l", 0))

        updates = {
            "last_gps_lat": lat,
            "last_gps_lng": lng,
            "last_ignition_state": ign_state,
            "last_telemetry_ping": now_datetime(),
        }
        if odometer_km > flt(getattr(veh, "current_odometer", 0)):
            updates["current_odometer"] = odometer_km
        if fuel_pct_val is not None:
            updates["last_fuel_level_pct"] = fuel_pct_val

        frappe.db.set_value("Vehicle Unit", veh_name, updates, update_modified=False)

        active_trip = frappe.db.get_value(
            "Fleet Trip",
            {"vehicle_unit": veh_name, "trip_status": ["in", ["Planned", "En Route", "Deviated", "Escalated"]]},
            "name",
        )
        trip_res = {}
        if active_trip:
            try:
                from fleet_roadcall.trip_tracking import ingest_gps_ping
                trip_res = ingest_gps_ping(
                    trip_name=active_trip,
                    latitude=lat,
                    longitude=lng,
                    speed_kmh=speed_kmh,
                    source=f"Hardware GPS ({imei or 'Tracker'})",
                )
            except Exception:
                pass

        fuel_alert = None
        if fuel_pct_val is not None and prev_fuel_pct > 0 and tank_cap > 0:
            drop_pct = prev_fuel_pct - fuel_pct_val
            drop_litres = round((drop_pct / 100.0) * tank_cap, 1)
            if drop_litres >= 12.0 and speed_kmh <= 5.0:
                flog = frappe.get_doc({
                    "doctype": "Fleet Fuel Log",
                    "vehicle_unit": veh_name,
                    "log_datetime": now_datetime(),
                    "entry_source": "Live Fuel Sensor",
                    "odometer_km": updates.get("current_odometer") or getattr(veh, "current_odometer", 0),
                    "tank_level_before_pct": prev_fuel_pct,
                    "tank_level_after_pct": fuel_pct_val,
                    "litres_dispensed": 0,
                    "fraud_flag": "Suspected Siphoning / Fuel Drop",
                    "fraud_notes": f"Hardware fuel sensor reported sudden {drop_litres}L drop ({prev_fuel_pct:.1f}% -> {fuel_pct_val:.1f}%) while stationary at ({lat:.5f}, {lng:.5f}).",
                })
                flog.insert(ignore_permissions=True)
                fuel_alert = flog.name

        frappe.db.commit()
        return {
            "status": "ok",
            "vehicle_unit": veh_name,
            "active_trip": active_trip or None,
            "trip_update": trip_res,
            "fuel_alert": fuel_alert,
        }
    finally:
        frappe.set_user(orig_user)
