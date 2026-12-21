import frappe
from frappe.utils import flt, today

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
):
    reg_no = (reg_no or "").strip().upper()
    if not reg_no:
        frappe.throw("Please enter Vehicle Registration Number.")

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
        full_notes = f"{(defect_notes or '').strip()}{gps_note}".strip(" |")

        has_fail = any(x == "Fail" for x in (tyres_and_wheels, brakes_and_air, lights_and_signals, fluids_and_leaks, windscreen_and_wipers, licence_disc_and_cof))
        if has_fail:
            overall_status = "UNSAFE — Do Not Dispatch"

        dvir = frappe.get_doc({
            "doctype": "Fleet DVIR",
            "vehicle_unit": veh_id,
            "inspection_date": today(),
            "odometer_km": flt(odometer_km),
            "driver_name": (driver_name or "Driver").strip(),
            "driver_mobile": (driver_mobile or "").strip(),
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

        # Update Vehicle Unit odometer if higher
        cur_odo = flt(frappe.db.get_value("Vehicle Unit", veh_id, "current_odometer"))
        if flt(odometer_km) > cur_odo:
            v_doc = frappe.get_doc("Vehicle Unit", veh_id)
            v_doc.current_odometer = flt(odometer_km)
            v_doc.save(ignore_permissions=True)

        # Auto-raise Urgent HD Ticket if DVIR marks vehicle UNSAFE
        auto_ticket = None
        if overall_status == "UNSAFE — Do Not Dispatch":
            tk = frappe.get_doc({
                "doctype": "HD Ticket",
                "subject": f"[DVIR UNSAFE DEFECT] {reg_no} — Pre-Trip Walkaround Failure",
                "description": f"<b>Pre-Trip DVIR {dvir.name} flagged UNSAFE:</b><br>Driver: {driver_name} ({driver_mobile})<br>Notes: {full_notes}",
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
