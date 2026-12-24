
Fleet, Managed Maintenance & 24/7 Roadcall (fleet_roadcall)

Enterprise Fleet Management, Preventive Maintenance, VMRS Spend-Control & 24/7 Breakdown Dispatch for ERPNext v16.
Built by A1ITS, fleet_roadcall unifies 24/7 roadside assistance, live GPS telematics, automated service intervals, and repair spend governance inside ERPNext v16.

Key Features

• 24/7 Roadcall Command Center (/desk/roadcall-command): Real-time breakdown dispatch, FML vs. Standard vs. Ad-Hoc contract verification, depot distance/ETA calculation, and 1-click In-House Job Card or 3rd-Party Tow PO creation.
• Zero-Login Driver SOS & Offline Pre-Trip DVIR App (/roadside-sos): Mobile-first SOS breakdown reporting with live phone GPS pins, 5-layer anti-spam security, and an offline-capable Daily Pre-Trip Walkaround (Fleet DVIR) that auto-raises defect tickets on safety failures.
• Managed Maintenance & Automated Service Triggers: Tracks km and month intervals on Vehicle Unit, recalculating automatically from live GPS pings, fuel logs, and scheduled maintenance job cards, with a Managed Maintenance and Service Forecast report.
• Configurable Spend-Control, VMRS & Warranty Vetting: Enforces configurable Rand auto-approve caps, VMRS labour/part rate benchmarks, OEM warranty/recall checks, repeat-part lookback alerts, and optional hard-block submission locks.
• Approved Merchant Portal (/merchant-portal) & Digital E-Sign (/e-sign): Lets outside workshops submit VMRS quotes and upload worn-part photos online, and captures touch/mouse digital signatures across all fleet and workshop documents.
• Universal GPS Hardware Webhook & Cost-Per-KM P&L: Ingests live coordinates, ignition, odometer, and fuel-drop alerts from Teltonika, Traccar, Webfleet, Cartrack, or MiX trackers, paired with AARTO fine tracking and Total Fleet Cost-Per-KM and Vehicle PnL reporting.

Installation (Frappe / ERPNext v16)

bash
bench get-app https://github.com --branch version-16
bench --site your-site.local install-app fleet_roadcall
bench --site your-site.local migrate
Use code with caution.

License

MIT License — Copyright (c) 2026 A1ITS (Pty) Ltd
