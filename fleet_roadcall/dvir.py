import hmac
import re
import time
import frappe
from frappe.utils import flt, today
from fleet_roadcall.www.roadside_sos import _sign_challenge

def _enforce_dvir_antispam(honeypot, challenge_ans, challenge_ts, challenge_sig, reg_no, driver_name, driver_mobile, defect_notes):
    # 1. Honeypot trap
    if (honeypot or "").strip():
        frappe.throw("Automated submission blocked.")

    # 2. Signed math challenge + minimum 3-second dwell timer
    try:
        ts_int = int(challenge_ts or 0)
        ans_int = int(str(challenge_ans or "").strip())
    except Exception:
        frappe.throw("Please answer the Security Check math question before submitting your pre-trip inspection.")

    now_ts = int(time.time())
    if ts_int <= 0 or (now_ts - ts_int) < 3:
        frappe.throw("Submission too fast. Please wait a moment and try again.")
    if (now_ts - ts_int) > 3600:
        frappe.throw("Security check expired. Please refresh the page and try again.")

    expected_sig = _sign_challenge(ts_int, ans_int)
    if not hmac.compare_digest(str(challenge_sig or "").strip(), expected_sig):
        frappe.throw("Incorrect Security Check answer. Please check the math question and try again.")

    # 3. Redis IP & Vehicle rate limiting (max 6 DVIRs / 15 min per IP; max 3 DVIRs / 30 min per vehicle)
    cache = frappe.cache()
    ip = getattr(frappe.local, "request_ip", None) or "unknown-ip"
    ip_key = f"dvir_rate_ip:{ip}"
    ip_cnt = int(cache.get_value(ip_key) or 0)
    if ip_cnt >= 6:
        frappe.throw("Too many pre-trip submissions from your connection. Please try again shortly.")

    veh_key = f"dvir_rate_veh:{reg_no}"
    veh_cnt = int(cache.get_value(veh_key) or 0)
    if veh_cnt >= 3:
        frappe.throw(f"Multiple pre-trip inspections were already logged recently for {reg_no}.")

    # 4. Input & link injection validation
    if not re.match(r"^[A-Z0-9\- ]{4,17}$", reg_no):
        frappe.throw("Please enter a valid Vehicle Registration Number or 17-character VIN.")

    if driver_mobile:
        digits = re.sub(r"\D", "", driver_mobile)
        if len(digits) < 9 or len(digits) > 13:
            frappe.throw("Please enter a valid South African mobile number (e.g. 0821234567).")

    combined = f"{driver_name} {reg_no} {defect_notes}".lower()
    if any(bad in combined for bad in ("http://", "https://", "www.", "<script", "viagra", "crypto", "seo ")):
        frappe.throw("Invalid characters or links detected in submission.")

    cache.set_value(ip_key, ip_cnt + 1, expires_in_sec=900)
    cache.set_value(veh_key, veh_cnt + 1, expires_in_sec=1800)

@frappe.whitelist(allow_guest=True)
def submit_driver_dvir(
    reg_no,
    odometer_km,
    driver_name,
    driver_mobile="",
    overall_status="Safe to Operate",
    tyres_and_wheels="Pass",
    brakes_and_air="Pass",
    lights_and_signals="Pass",
    fluids_and_leaks="Pass",
    windscreen_and_wipers="Pass",
    licence_disc_and_cof="Pass",
    defect_notes="",
    latitude=None,
    longitude=None,
    honeypot="",
    challenge_ans="",
    challenge_ts="",
    challenge_sig="",
):
    reg_no = (reg_no or "").strip().upper()
    driver_name = (driver_name or "").strip()
    driver_mobile = (driver_mobile or "").strip()
    defect_notes = (defect_notes or "").strip()

    if not reg_no:
        frappe.throw("Please enter Vehicle Registration Number.")
    if not driver_name:
        frappe.throw("Please enter Driver Full Name.")

    _enforce_dvir_antispam(honeypot, challenge_ans, challenge_ts, challenge_sig, reg_no, driver_name, driver_mobile, defect_notes)

    orig_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        from fleet_roadcall.dispatch import get_vehicle_caller_info, quick_register_walkin_caller_vehicle
        info = get_vehicle_caller_info(reg_no)
        if info and info.get("vehicle_unit"):
            veh_id = info["vehicle_unit"]
        else:
            reg_res = quick_register_walkin_caller_vehicle(
                caller_name=driver_name or "Fleet Driver",
                caller_mobile=driver_mobile or "",
                reg_no=reg_no,
            )
            veh_id = reg_res["vehicle_unit"]

        gps_note = f" | GPS: ({flt(latitude):.5f}, {flt(longitude):.5f})" if (latitude and longitude) else ""
        full_notes = f"{defect_notes}{gps_note}".strip(" |")

        has_fail = any(x == "Fail" for x in (tyres_and_wheels, brakes_and_air, lights_and_signals, fluids_and_leaks, windscreen_and_wipers, licence_disc_and_cof))
        if has_fail:
            overall_status = "UNSAFE — Do Not Dispatch"

        dvir = frappe.get_doc({
            "doctype": "Fleet DVIR",
            "vehicle_unit": veh_id,
            "inspection_date": today(),
            "odometer_km": flt(odometer_km),
            "driver_name": driver_name,
            "driver_mobile": driver_mobile,
            "overall_status": overall_status,
            "tyres_and_wheels": tyres_and_wheels,
            "brakes_and_air": brakes_and_air,
            "lights_and_signals": lights_and_signals,
            "fluids_and_leaks": fluids_and_leaks,
            "windscreen_and_wipers": windscreen_and_wipers,
            "licence_disc_and_cof": licence_disc_and_cof,
            "defect_notes": full_notes,
        })
        dvir.insert(ignore_permissions=True)

        cur_odo = flt(frappe.db.get_value("Vehicle Unit", veh_id, "current_odometer"))
        if flt(odometer_km) > cur_odo:
            v_doc = frappe.get_doc("Vehicle Unit", veh_id)
            v_doc.current_odometer = flt(odometer_km)
            v_doc.save(ignore_permissions=True)

        auto_ticket = None
        if overall_status == "UNSAFE — Do Not Dispatch":
            tk = frappe.get_doc({
                "doctype": "HD Ticket",
                "subject": f"[DVIR UNSAFE DEFECT] {reg_no} — Pre-Trip Walkaround Failure",
                "description": f"<b>Pre-Trip DVIR {dvir.name} flagged UNSAFE:</b><br>Driver: {frappe.utils.escape_html(driver_name)} ({frappe.utils.escape_html(driver_mobile)})<br>Notes: {frappe.utils.escape_html(full_notes)}",
                "vehicle_unit": veh_id,
                "caller_name": driver_name,
                "caller_mobile": driver_mobile,
                "breakdown_category": "Mechanical Breakdown",
                "breakdown_location": full_notes[:140] or "Depot Pre-Trip Inspection",
                "priority": "Urgent",
            })
            tk.insert(ignore_permissions=True)
            frappe.db.set_value("Fleet DVIR", dvir.name, "linked_roadcall_ticket", tk.name, update_modified=False)
            auto_ticket = tk.name

        frappe.db.commit()
        return {"dvir": dvir.name, "overall_status": overall_status, "auto_ticket": auto_ticket}
    finally:
        frappe.set_user(orig_user)
