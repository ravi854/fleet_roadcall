app_name = "fleet_roadcall"
app_title = "Fleet Roadcall"
app_publisher = "A1ITS"
app_description = "Fleet Management, Managed Maintenance, Spend-Control & 24/7 Roadcall Dispatch for ERPNext v16"
app_email = "info@a1its.net"
app_license = "mit"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "fleet_roadcall",
# 		"logo": "/assets/fleet_roadcall/logo.png",
# 		"title": "Fleet Roadcall",
# 		"route": "/fleet_roadcall",
# 		"has_permission": "fleet_roadcall.api.permission.has_app_permission",
# 	}
# ]

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `fleet_roadcall/dock/fleet_roadcall/fleet_roadcall.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/fleet_roadcall/css/fleet_roadcall.css"
# app_include_js = ["/assets/fleet_roadcall/js/universal_esign.js", "/assets/fleet_roadcall/js/hd_ticket_roadcall.js", "/assets/fleet_roadcall/js/hd_ticket_desk_vehicle.js"]
web_include_js = ["/assets/fleet_roadcall/js/helpdesk_portal_autofill.js"]

fixtures = [
    {"dt": "Custom Field", "filters": [["dt", "in", ["HD Ticket", "Vehicle Unit", "Employee"]]]},
    {"dt": "Workspace", "filters": [["module", "=", "Fleet Roadcall"]]},
    {"dt": "Number Card", "filters": [["document_type", "in", ["Fleet Trip", "Fleet Contract", "Fleet Fuel Log"]]]},
]

scheduler_events = {
    "cron": {
        "*/5 * * * *": [
            "fleet_roadcall.trip_tracking.check_route_deviation_escalations"
        ]
    },
    "daily_long": [
        "fleet_roadcall.billing_and_compliance.check_natis_cof_prdp_expiries"
    ]
}

doc_events = {
    "Vehicle Unit": {
        "validate": "fleet_roadcall.managed_maintenance.recalculate_vehicle_service_schedule"
    },
    "Workshop Job Card": {
        "validate": "fleet_roadcall.spend_vetting.evaluate_document_spend_and_vetting",
        "before_submit": "fleet_roadcall.spend_vetting.enforce_manager_approval_before_submit",
        "on_submit": "fleet_roadcall.managed_maintenance.reset_service_interval_on_job_card_submit"
    },
    "Workshop Settings": {
        "on_update": "fleet_roadcall.dispatch.recalculate_open_tickets_on_depot_change"
    },
    "Quotation": {
        "validate": "fleet_roadcall.spend_vetting.evaluate_document_spend_and_vetting",
        "before_submit": "fleet_roadcall.spend_vetting.enforce_manager_approval_before_submit",
        "on_update": "fleet_roadcall.dispatch.sync_quotation_approval_to_ticket",
        "on_update_after_submit": "fleet_roadcall.dispatch.sync_quotation_approval_to_ticket"
    },
    "Customer": {
        "after_insert": "fleet_roadcall.customer_sync.sync_erp_customer_to_hd",
        "on_update": "fleet_roadcall.customer_sync.sync_erp_customer_to_hd"
    },
    "HD Customer": {
        "after_insert": "fleet_roadcall.customer_sync.sync_hd_customer_to_erp",
        "on_update": "fleet_roadcall.customer_sync.sync_hd_customer_to_erp"
    },
    "HD Ticket": {
        "before_insert": "fleet_roadcall.dispatch.prevent_duplicate_open_vehicle_ticket",
        "validate": "fleet_roadcall.dispatch.populate_ticket_caller_from_vehicle",
        "after_insert": "fleet_roadcall.dispatch.auto_link_or_register_ticket_vehicle"
    },
    "Fleet Fuel Log": {
        "validate": "fleet_roadcall.fuel_and_profitability.validate_fleet_fuel_log",
        "on_update": "fleet_roadcall.fuel_and_profitability.after_fuel_log_save"
    },
    "Fleet Trip": {
        "validate": "fleet_roadcall.fuel_and_profitability.calculate_trip_profitability"
    }
}

standard_queries = {
    "Vehicle Unit": "fleet_roadcall.dispatch.vehicle_unit_link_query"
}

doctype_js = {
    "HD Ticket": "public/js/hd_ticket_roadcall.js",
    "Quotation": "public/js/universal_esign.js",
    "Workshop Job Card": "public/js/universal_esign.js",
    "Vehicle Unit": "public/js/universal_esign.js",
}

add_to_apps_screen = [
    {
        "name": "fleet_roadcall",
        "logo": "/files/fleet_roadcall_icon.png",
        "title": "Fleet & Roadcall",
        "route": "/desk/roadcall-command",
        "has_permission": "fleet_roadcall.dispatch.has_app_permission",
    }
]

website_route_rules = [
    {"from_route": "/merchant-portal", "to_route": "merchant_portal"},
    {"from_route": "/e-sign", "to_route": "e_sign"},
    {"from_route": "/roadside-sos", "to_route": "roadside_sos"},
]

scheduler_events = {"daily": ["fleet_roadcall.managed_maintenance.send_daily_managed_maintenance_alerts"]}


jinja = {
    "methods": [
        "fleet_roadcall.cab_card.get_cab_card_qr_svg",
    ]
}
