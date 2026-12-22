import frappe
from frappe.utils import add_days, cint, flt, getdate, today

def _get_spend_rules():
    auto_limit = 3500.0
    mgr_limit = 15000.0
    lookback_days = 90
    tol_pct = 15.0
    if frappe.db.exists("DocType", "Workshop Settings"):
        s_auto = frappe.db.get_single_value("Workshop Settings", "auto_approve_spend_limit")
        s_mgr = frappe.db.get_single_value("Workshop Settings", "manager_escalation_limit")
        s_days = frappe.db.get_single_value("Workshop Settings", "repeat_part_lookback_days")
        s_tol = frappe.db.get_single_value("Workshop Settings", "vmrs_variance_tolerance_pct")
        if s_auto is not None and flt(s_auto) > 0:
            auto_limit = flt(s_auto)
        if s_mgr is not None and flt(s_mgr) > 0:
            mgr_limit = flt(s_mgr)
        if s_days is not None and cint(s_days) > 0:
            lookback_days = cint(s_days)
        if s_tol is not None and flt(s_tol) >= 0:
            tol_pct = flt(s_tol)
    return auto_limit, mgr_limit, lookback_days, tol_pct

def evaluate_document_spend_and_vetting(doc, method=None):
    """Evaluates Quotation or Workshop Job Card for OEM warranty, configurable repeat-part window, VMRS benchmarks & spend routing."""
    auto_limit, mgr_limit, lookback_days, tol_pct = _get_spend_rules()
    alerts = []

    veh_name = getattr(doc, "custom_vehicle", None) or getattr(doc, "vehicle_unit", None)
    veh = frappe.get_doc("Vehicle Unit", veh_name) if (veh_name and frappe.db.exists("Vehicle Unit", veh_name)) else None

    # 1. OEM Warranty & Active Recall Check
    if veh:
        w_exp = getattr(veh, "oem_warranty_expiry", None)
        w_km = flt(getattr(veh, "oem_warranty_km", 0))
        cur_odo = flt(getattr(veh, "current_odometer", 0))
        in_date_warr = bool(w_exp and getdate(w_exp) >= getdate(today()))
        in_km_warr = bool(w_km > 0 and cur_odo <= w_km)
        if in_date_warr or in_km_warr:
            alerts.append(f"OEM WARRANTY ACTIVE (Expiry: {w_exp or 'N/A'}, Limit: {w_km:,.0f} km, Odo: {cur_odo:,.0f} km) — verify OEM claim before paid approval.")
        recall = (getattr(veh, "active_recall_notice", None) or "").strip()
        if recall:
            alerts.append(f"ACTIVE OEM RECALL: {recall}")

    # Collect line items across Quotation (doc.items) or Workshop Job Card (doc.parts + doc.labour_logs)
    item_rows = list(getattr(doc, "items", None) or []) + list(getattr(doc, "parts", None) or [])
    cutoff_date = add_days(today(), -lookback_days)

    for row in item_rows:
        icode = getattr(row, "item_code", None)
        if not icode:
            continue

        # 2. Configurable N-Day Repeat-Part Replacement Check on Same Vehicle
        if veh_name and not icode.startswith("ROADSIDE-"):
            prior_jc = frappe.db.sql("""
                SELECT p.parent, DATE(jc.creation) AS job_date
                FROM `tabJob Card Part` p
                INNER JOIN `tabWorkshop Job Card` jc ON jc.name = p.parent
                WHERE jc.vehicle_unit = %s
                  AND p.item_code = %s
                  AND jc.name != %s
                  AND jc.docstatus < 2
                  AND DATE(jc.creation) >= %s
                ORDER BY jc.creation DESC
                LIMIT 1
            """, (veh_name, icode, doc.name or "", cutoff_date), as_dict=True)

            if prior_jc:
                alerts.append(
                    f"REPEAT PART ({lookback_days}-Day Rule): {icode} was already fitted on {veh_name} in {prior_jc[0].parent} on {prior_jc[0].job_date}."
                )

        # 3. VMRS Benchmark Rate / Hours Check
        vmrs_code = frappe.db.get_value("Item", icode, "vmrs_repair_code") if frappe.db.exists("Item", icode) else None
        if vmrs_code and frappe.db.exists("VMRS Repair Code", vmrs_code):
            vmrs = frappe.get_doc("VMRS Repair Code", vmrs_code)
            max_rate = flt(vmrs.benchmark_max_part_rate)
            allowed_rate = max_rate * (1.0 + (tol_pct / 100.0))
            if max_rate > 0 and flt(row.rate) > allowed_rate:
                alerts.append(
                    f"VMRS OVERCHARGE ({vmrs.vmrs_code}): {icode} quoted @ R {flt(row.rate):,.2f} vs benchmark R {max_rate:,.2f} (+{tol_pct:.0f}% tol)."
                )

    # Calculate net spend amount
    net_spend = flt(getattr(doc, "net_total", 0))
    if net_spend <= 0:
        parts_tot = sum(flt(p.amount) for p in (getattr(doc, "parts", None) or []))
        lab_tot = sum(flt(l.amount) for l in (getattr(doc, "labour_logs", None) or []))
        net_spend = parts_tot + lab_tot

    if net_spend >= mgr_limit or alerts:
        routing = "Requires Manager Approval"
    elif net_spend <= auto_limit:
        routing = "Auto-Approved (Within Threshold)"
    else:
        routing = "Requires Manager Approval"

    if hasattr(doc, "spend_approval_routing") and getattr(doc, "spend_approval_routing", None) != "Manager Approved":
        doc.spend_approval_routing = routing
    if hasattr(doc, "vetting_flags_summary"):
        if alerts:
            doc.vetting_flags_summary = "\n".join(alerts)
        elif net_spend > auto_limit:
            doc.vetting_flags_summary = f"Net spend R {net_spend:,.2f} exceeds auto-approve limit of R {auto_limit:,.0f} (Excl. VAT)."
        else:
            doc.vetting_flags_summary = f"Clean — Within R {auto_limit:,.0f} auto-limit & {lookback_days}-day part history."

@frappe.whitelist()
def manager_approve_spend(doctype, docname):
    if doctype not in ("Quotation", "Workshop Job Card") or not frappe.db.exists(doctype, docname):
        frappe.throw("Invalid document.")
    frappe.db.set_value(doctype, docname, "spend_approval_routing", "Manager Approved", update_modified=True)
    doc = frappe.get_doc(doctype, docname)
    doc.add_comment("Comment", text=f"<b>Fleet Manager Spend Override Approved</b> by <b>{frappe.session.user}</b>.")
    frappe.db.commit()
    return "Manager Approved"

def enforce_manager_approval_before_submit(doc, method=None):
    """Blocks submission of Quotation or Workshop Job Card when Hard-Block is enabled in Workshop Settings."""
    if getattr(frappe.flags, "in_patch", False):
        return
    hard_block = 1
    if frappe.db.exists("DocType", "Workshop Settings"):
        val = frappe.db.get_single_value("Workshop Settings", "enforce_hard_block_on_spend")
        if val is not None:
            hard_block = cint(val)
    if not hard_block:
        return
    if getattr(doc, "spend_approval_routing", None) == "Requires Manager Approval":
        frappe.throw(
            f"<b>Authorisation Required:</b> {doc.doctype} <b>{doc.name}</b> is flagged as <b>Requires Manager Approval</b>.<br>"
            f"{frappe.utils.escape_html(getattr(doc, 'vetting_flags_summary', '') or '')}<br><br>"
            f"Please have a Manager click <b>Actions &rarr; Manager Approve Spend Override</b> before submitting "
            f"(or disable Hard-Block in Workshop Settings)."
        )
