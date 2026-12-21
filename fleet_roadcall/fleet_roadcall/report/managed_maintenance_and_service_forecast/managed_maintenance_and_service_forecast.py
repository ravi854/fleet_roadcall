import frappe

def execute(filters=None):
    columns = [
        {"label": "Vehicle Unit", "fieldname": "name", "fieldtype": "Link", "options": "Vehicle Unit", "width": 135},
        {"label": "Registration", "fieldname": "registration_number", "fieldtype": "Data", "width": 120},
        {"label": "Make & Model", "fieldname": "make_model", "fieldtype": "Data", "width": 165},
        {"label": "Customer / Fleet", "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 165},
        {"label": "Contract", "fieldname": "fleet_contract", "fieldtype": "Link", "options": "Fleet Contract", "width": 140},
        {"label": "Current Odo (km)", "fieldname": "current_odometer", "fieldtype": "Float", "width": 125},
        {"label": "Next Due (km)", "fieldname": "next_service_due_km", "fieldtype": "Float", "width": 120},
        {"label": "KM Remaining", "fieldname": "km_to_next_service", "fieldtype": "Float", "width": 115},
        {"label": "Next Due Date", "fieldname": "next_service_due_date", "fieldtype": "Date", "width": 115},
        {"label": "Status", "fieldname": "service_due_status", "fieldtype": "Data", "width": 110},
    ]

    rows = frappe.db.sql("""
        SELECT
            name,
            registration_number,
            TRIM(CONCAT_WS(' ', make, model)) AS make_model,
            customer,
            fleet_contract,
            COALESCE(current_odometer, 0) AS current_odometer,
            COALESCE(next_service_due_km, 0) AS next_service_due_km,
            COALESCE(km_to_next_service, 0) AS km_to_next_service,
            next_service_due_date,
            COALESCE(service_due_status, 'OK') AS service_due_status
        FROM `tabVehicle Unit`
        ORDER BY FIELD(COALESCE(service_due_status, 'OK'), 'OVERDUE', 'Due Soon', 'OK'), COALESCE(km_to_next_service, 999999) ASC
    """, as_dict=True)

    return columns, rows
