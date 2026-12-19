import frappe

def sync_erp_customer_to_hd(doc, method=None):
    """Keeps Helpdesk HD Customer in sync whenever an ERPNext Customer is created or updated."""
    if getattr(frappe.flags, "syncing_customer_bridge", False):
        return
    if not frappe.db.exists("DocType", "HD Customer"):
        return

    cust_name = (doc.customer_name or doc.name or "").strip()
    if not cust_name:
        return

    domain = ""
    email = (getattr(doc, "email_id", None) or "").strip()
    if "@" in email:
        domain = email.split("@", 1)[1].lower()

    frappe.flags.syncing_customer_bridge = True
    try:
        hd_name = frappe.db.exists("HD Customer", doc.name) or frappe.db.get_value("HD Customer", {"customer_name": cust_name}, "name")
        if hd_name:
            hd = frappe.get_doc("HD Customer", hd_name)
            changed = False
            if hd.customer_name != cust_name:
                hd.customer_name = cust_name
                changed = True
            if domain and frappe.db.has_column("HD Customer", "domain") and getattr(hd, "domain", None) != domain:
                hd.domain = domain
                changed = True
            if changed:
                hd.save(ignore_permissions=True)
        else:
            payload = {"doctype": "HD Customer", "customer_name": cust_name}
            if domain and frappe.db.has_column("HD Customer", "domain"):
                payload["domain"] = domain
            frappe.get_doc(payload).insert(ignore_permissions=True)
    finally:
        frappe.flags.syncing_customer_bridge = False

def sync_hd_customer_to_erp(doc, method=None):
    """Keeps ERPNext Customer in sync whenever a Helpdesk HD Customer is created or updated."""
    if getattr(frappe.flags, "syncing_customer_bridge", False):
        return

    cust_name = (doc.customer_name or doc.name or "").strip()
    if not cust_name:
        return

    frappe.flags.syncing_customer_bridge = True
    try:
        erp_name = frappe.db.exists("Customer", cust_name) or frappe.db.get_value("Customer", {"customer_name": cust_name}, "name")
        if not erp_name:
            cg = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
            terr = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
            frappe.get_doc({
                "doctype": "Customer",
                "customer_name": cust_name,
                "customer_type": "Company",
                "customer_group": cg,
                "territory": terr,
            }).insert(ignore_permissions=True)
    finally:
        frappe.flags.syncing_customer_bridge = False

@frappe.whitelist()
def backfill_all_customers():
    """One-time sync of all existing ERPNext Customers and Helpdesk HD Customers."""
    count = 0
    for c_name in frappe.get_all("Customer", pluck="name"):
        sync_erp_customer_to_hd(frappe.get_doc("Customer", c_name))
        count += 1
    if frappe.db.exists("DocType", "HD Customer"):
        for h_name in frappe.get_all("HD Customer", pluck="name"):
            sync_hd_customer_to_erp(frappe.get_doc("HD Customer", h_name))
    frappe.db.commit()
    return count
