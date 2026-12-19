frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.is_new()) return;

        frm.add_custom_button(__("Dispatch In-House (Job Card)"), () => {
            frappe.call({
                method: "fleet_roadcall.dispatch.dispatch_in_house_job_card",
                args: { ticket_name: frm.doc.name },
                freeze: true,
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({ message: __("Created Workshop Job Card {0}", [r.message]), indicator: "green" });
                        frappe.set_route("Form", "Workshop Job Card", r.message);
                    }
                }
            });
        }, __("Roadside Dispatch"));

        frm.add_custom_button(__("Dispatch 3rd-Party Provider (PO + WhatsApp)"), () => {
            frappe.call({
                method: "fleet_roadcall.dispatch.dispatch_third_party_provider",
                args: { ticket_name: frm.doc.name },
                freeze: true,
                callback(r) {
                    const res = r.message || {};
                    if (res.po_name) {
                        frappe.show_alert({ message: __("Created Callout PO {0}", [res.po_name]), indicator: "green" });
                        frm.reload_doc();
                    }
                    if (res.wa_url) {
                        window.open(res.wa_url, "_blank");
                    }
                }
            });
        }, __("Roadside Dispatch"));
    }
});

frappe.ui.form.on("Fleet Route", {
    refresh(frm) {
        if (!frm.is_new()) {
            frm.add_custom_button(__("Optimize Stop Sequence (TSP)"), () => {
                frappe.call({
                    method: "fleet_roadcall.trip_tracking.optimize_fleet_route",
                    args: { route_name: frm.doc.name },
                    freeze: true,
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({
                                message: __("Route Optimized: {0} km (~{1} mins)", [r.message.optimized_distance_km, r.message.estimated_duration_mins]),
                                indicator: "green"
                            });
                            frm.reload_doc();
                        }
                    }
                });
            });
        }
    }
});

frappe.ui.form.on("Fleet Trip", {
    refresh(frm) {
        if (!frm.is_new()) {
            frm.add_custom_button(__("Group Same-Direction Convoys"), () => {
                frappe.call({
                    method: "fleet_roadcall.trip_tracking.group_same_direction_convoys",
                    args: { trip_date: frm.doc.trip_date },
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({
                                message: __("Grouped {0} trips into {1} same-direction convoy(s)", [r.message.grouped_trips, r.message.convoys_created]),
                                indicator: "blue"
                            });
                            frm.reload_doc();
                        }
                    }
                });
            }, __("Fleet Control"));

            frm.add_custom_button(__("Send Test GPS Ping"), () => {
                frappe.prompt(
                    [
                        { label: __("Latitude"), fieldname: "lat", fieldtype: "Float", default: frm.doc.current_lat || -26.135500, reqd: 1 },
                        { label: __("Longitude"), fieldname: "lng", fieldtype: "Float", default: frm.doc.current_lng || 27.848200, reqd: 1 },
                        { label: __("Speed (km/h)"), fieldname: "spd", fieldtype: "Float", default: 72 }
                    ],
                    (vals) => {
                        frappe.call({
                            method: "fleet_roadcall.trip_tracking.ingest_gps_ping",
                            args: { trip_name: frm.doc.name, latitude: vals.lat, longitude: vals.lng, speed_kmh: vals.spd },
                            callback(r) {
                                const d = r.message || {};
                                frappe.show_alert({
                                    message: __("Status: {0} | Offset: {1}m (Max: {2}m)", [d.trip_status, d.offset_m, d.tolerance_m]),
                                    indicator: d.trip_status === "En Route" ? "green" : "red"
                                });
                                frm.reload_doc();
                            }
                        });
                    },
                    __("Ingest Live GPS Coordinate"),
                    __("Send Ping")
                );
            }, __("Fleet Control"));

            if (frm.doc.current_lat && frm.doc.current_lng) {
                frm.add_custom_button(__("Open Live Pin on Google Maps"), () => {
                    window.open(`https://google.com{frm.doc.current_lat},${frm.doc.current_lng}`, "_blank");
                }, __("Fleet Control"));
            }
        }
    }
});

frappe.ui.form.on("Fleet Contract", {
    refresh(frm) {
        if (frm.doc.docstatus === 1 && frm.doc.status === "Active") {
            frm.add_custom_button(__("Generate Monthly Contract Invoice"), () => {
                frappe.confirm(
                    __("Generate monthly contract & excess KM invoice for {0} and roll closing odometers forward?", [frm.doc.customer_name]),
                    () => {
                        frappe.call({
                            method: "fleet_roadcall.billing_and_compliance.generate_contract_monthly_invoice",
                            args: { contract_name: frm.doc.name },
                            freeze: true,
                            callback(r) {
                                if (r.message) {
                                    frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                                    frappe.set_route("Form", "Sales Invoice", r.message);
                                }
                            }
                        });
                    }
                );
            });
        }
    }
});

frappe.ui.form.on("Fleet Contract", {
    refresh(frm) {
        if (frm.doc.docstatus === 1 && frm.doc.status === "Active") {
            frm.add_custom_button(__("Generate Monthly Contract Invoice"), () => {
                frappe.confirm(
                    __("Generate monthly contract & excess KM invoice for {0} and roll closing odometers forward?", [frm.doc.customer_name]),
                    () => {
                        frappe.call({
                            method: "fleet_roadcall.billing_and_compliance.generate_contract_monthly_invoice",
                            args: { contract_name: frm.doc.name },
                            freeze: true,
                            callback(r) {
                                if (r.message) {
                                    frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                                    frappe.set_route("Form", "Sales Invoice", r.message);
                                }
                            }
                        });
                    }
                );
            });
        }
    }
});

function recalc_trip_fin_js(frm) {
    let exp = 0;
    (frm.doc.trip_expenses || []).forEach((r) => { exp += flt(r.amount_incl_vat); });
    frm.set_value("expenses_cost_total", flt(exp, 2));
    let tot_cost = flt(frm.doc.fuel_cost_total) + flt(exp, 2);
    frm.set_value("total_trip_cost", flt(tot_cost, 2));
    let km = cint(frm.doc.actual_km_driven) || Math.round(flt(frm.doc.optimized_distance_km));
    frm.set_value("cost_per_km", km > 0 ? flt(tot_cost / km, 2) : 0);
    let rev = flt(frm.doc.trip_revenue);
    frm.set_value("net_trip_profit", flt(rev - tot_cost, 2));
    frm.set_value("trip_margin_pct", rev > 0 ? flt(((rev - tot_cost) / rev) * 100.0, 1) : 0);
}

frappe.ui.form.on("Fleet Trip", {
    trip_revenue: recalc_trip_fin_js,
    actual_km_driven: recalc_trip_fin_js
});

frappe.ui.form.on("Fleet Trip Expense", {
    amount_incl_vat: recalc_trip_fin_js,
    trip_expenses_remove: recalc_trip_fin_js
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (!frm.doc.vehicle_unit) {
            frm.add_custom_button(__("Quick Register Caller & Vehicle"), () => {
                let d = new frappe.ui.Dialog({
                    title: __("First-Time / Ad-Hoc Caller & Vehicle Intake"),
                    fields: [
                        { label: __("Caller / Driver Full Name"), fieldname: "caller_name", fieldtype: "Data", default: frm.doc.caller_name || frm.doc.raised_by || "", reqd: 1 },
                        { label: __("Caller / Driver Mobile (e.g. 0821234567)"), fieldname: "caller_mobile", fieldtype: "Data", default: frm.doc.caller_mobile || "", reqd: 1 },
                        { label: __("Vehicle Registration No."), fieldname: "reg_no", fieldtype: "Data", default: frm.doc.unlisted_reg_no || "", reqd: 1 },
                        { label: __("Vehicle Make & Model (e.g. Toyota Hilux)"), fieldname: "make_model", fieldtype: "Data", default: frm.doc.unlisted_make_model || "", reqd: 1 },
                        { label: __("VIN / Chassis No. (Optional)"), fieldname: "vin_number", fieldtype: "Data" }
                    ],
                    primary_action_label: __("Register & Link to Ticket"),
                    primary_action(vals) {
                        frappe.call({
                            method: "fleet_roadcall.dispatch.quick_register_walkin_caller_vehicle",
                            args: {
                                caller_name: vals.caller_name,
                                caller_mobile: vals.caller_mobile,
                                reg_no: vals.reg_no,
                                make_model: vals.make_model,
                                vin_number: vals.vin_number,
                                ticket_name: frm.is_new() ? null : frm.doc.name
                            },
                            freeze: true,
                            callback(r) {
                                const res = r.message || {};
                                if (res.vehicle_unit) {
                                    d.hide();
                                    frappe.show_alert({ message: __("Registered Vehicle {0} & Customer {1}", [res.vehicle_unit, res.customer]), indicator: "green" });
                                    if (frm.is_new()) {
                                        frm.set_value("customer", res.customer);
                                        frm.set_value("vehicle_unit", res.vehicle_unit);
                                        frm.set_value("caller_name", vals.caller_name);
                                        frm.set_value("caller_mobile", vals.caller_mobile);
                                    } else {
                                        frm.reload_doc();
                                    }
                                }
                            }
                        });
                    }
                });
                d.show();
            }, __("Roadside Dispatch"));
        }
    }
});

frappe.ui.form.on("Fleet Incident & Fine", {
    incident_date(frm) {
        if (frm.doc.record_type === "AARTO Traffic Fine" && frm.doc.incident_date && !frm.doc.discount_expiry_date) {
            frm.set_value("discount_expiry_date", frappe.datetime.add_days(frm.doc.incident_date, 32));
        }
    },
    refresh(frm) {
        if (frm.is_new()) return;

        if (frm.doc.record_type !== "AARTO Traffic Fine") {
            frm.add_custom_button(__("Create Accident Repair Job Card"), () => {
                frappe.call({
                    method: "fleet_roadcall.incidents_and_csv.create_accident_job_card",
                    args: { incident_name: frm.doc.name },
                    freeze: true,
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({ message: __("Opened Workshop Job Card {0}", [r.message]), indicator: "green" });
                            frappe.set_route("Form", "Workshop Job Card", r.message);
                        }
                    }
                });
            }, __("Actions"));
        }

        frm.add_custom_button(__("Recharge Fine / Excess (Sales Invoice)"), () => {
            frappe.call({
                method: "fleet_roadcall.incidents_and_csv.recharge_fine_or_excess_invoice",
                args: { incident_name: frm.doc.name },
                freeze: true,
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                        frappe.set_route("Form", "Sales Invoice", r.message);
                    }
                }
            });
        }, __("Actions"));
    }
});

frappe.listview_settings["Fleet Fuel Log"] = {
    onload(listview) {
        listview.page.add_inner_button(__("Import Fleet Fuel Card CSV"), () => {
            let d = new frappe.ui.Dialog({
                title: __("Bulk Import Fleet Fuel Card CSV (Engen / Shell / Sasol / Bank)"),
                fields: [
                    {
                        fieldtype: "HTML",
                        fieldname: "help_html",
                        options: `<p style="font-size:12.5px;color:var(--text-muted);">Upload a CSV file or paste CSV rows containing columns: <b>Registration No, Date, Odometer, Litres, Price/Amount, Station/Card Ref</b>. Every row is automatically scanned for overfills and L/100km fraud spikes.</p>`
                    },
                    {
                        label: __("Upload CSV File"),
                        fieldname: "csv_file",
                        fieldtype: "Attach"
                    },
                    {
                        label: __("Or Paste CSV Content Directly"),
                        fieldname: "csv_text",
                        fieldtype: "Code",
                        options: "CSV"
                    }
                ],
                primary_action_label: __("Import & Run Fraud Audit"),
                primary_action(vals) {
                    const runImport = (csvStr) => {
                        frappe.call({
                            method: "fleet_roadcall.incidents_and_csv.import_fleet_fuel_card_csv",
                            args: { csv_content: csvStr },
                            freeze: true,
                            freeze_message: __("Importing Fuel Transactions & Running Fraud Detection..."),
                            callback(r) {
                                const res = r.message || {};
                                d.hide();
                                listview.refresh();
                                frappe.msgprint({
                                    title: __("Fleet Fuel Card CSV Import Summary"),
                                    message: `
                                        <p><b>Imported Fuel Logs:</b> ${res.imported || 0}</p>
                                        <p style="color:${(res.flagged || 0) > 0 ? '#dc2626' : '#16a34a'};font-weight:700;">
                                            Fraud / Consumption Alerts Flagged: ${res.flagged || 0}
                                        </p>
                                        ${(res.skipped_details && res.skipped_details.length) ? `<hr><b>Skipped Rows:</b><br><small>${res.skipped_details.join("<br>")}</small>` : ""}
                                    `
                                });
                            }
                        });
                    };

                    if (vals.csv_text && vals.csv_text.trim()) {
                        runImport(vals.csv_text);
                    } else if (vals.csv_file) {
                        fetch(vals.csv_file).then((resp) => resp.text()).then((txt) => runImport(txt));
                    } else {
                        frappe.msgprint(__("Please attach a CSV file or paste CSV rows first."));
                    }
                }
            });
            d.show();
        });
    }
};

frappe.ui.form.on("Fleet Incident & Fine", {
    incident_date(frm) {
        if (frm.doc.record_type === "AARTO Traffic Fine" && frm.doc.incident_date && !frm.doc.discount_expiry_date) {
            frm.set_value("discount_expiry_date", frappe.datetime.add_days(frm.doc.incident_date, 32));
        }
    },
    refresh(frm) {
        if (frm.is_new()) return;

        if (frm.doc.record_type !== "AARTO Traffic Fine") {
            frm.add_custom_button(__("Create Accident Repair Job Card"), () => {
                frappe.call({
                    method: "fleet_roadcall.incidents_and_csv.create_accident_job_card",
                    args: { incident_name: frm.doc.name },
                    freeze: true,
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({ message: __("Opened Workshop Job Card {0}", [r.message]), indicator: "green" });
                            frappe.set_route("Form", "Workshop Job Card", r.message);
                        }
                    }
                });
            }, __("Actions"));
        }

        frm.add_custom_button(__("Recharge Fine / Excess (Sales Invoice)"), () => {
            frappe.call({
                method: "fleet_roadcall.incidents_and_csv.recharge_fine_or_excess_invoice",
                args: { incident_name: frm.doc.name },
                freeze: true,
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                        frappe.set_route("Form", "Sales Invoice", r.message);
                    }
                }
            });
        }, __("Actions"));
    }
});

frappe.listview_settings["Fleet Fuel Log"] = {
    onload(listview) {
        listview.page.add_inner_button(__("Import Fleet Fuel Card CSV"), () => {
            let d = new frappe.ui.Dialog({
                title: __("Bulk Import Fleet Fuel Card CSV (Engen / Shell / Sasol / Bank)"),
                fields: [
                    {
                        fieldtype: "HTML",
                        fieldname: "help_html",
                        options: `<p style="font-size:12.5px;color:var(--text-muted);">Upload a CSV file or paste CSV rows containing columns: <b>Registration No, Date, Odometer, Litres, Price/Amount, Station/Card Ref</b>. Every row is automatically scanned for overfills and L/100km fraud spikes.</p>`
                    },
                    {
                        label: __("Upload CSV File"),
                        fieldname: "csv_file",
                        fieldtype: "Attach"
                    },
                    {
                        label: __("Or Paste CSV Content Directly"),
                        fieldname: "csv_text",
                        fieldtype: "Code",
                        options: "CSV"
                    }
                ],
                primary_action_label: __("Import & Run Fraud Audit"),
                primary_action(vals) {
                    const runImport = (csvStr) => {
                        frappe.call({
                            method: "fleet_roadcall.incidents_and_csv.import_fleet_fuel_card_csv",
                            args: { csv_content: csvStr },
                            freeze: true,
                            freeze_message: __("Importing Fuel Transactions & Running Fraud Detection..."),
                            callback(r) {
                                const res = r.message || {};
                                d.hide();
                                listview.refresh();
                                frappe.msgprint({
                                    title: __("Fleet Fuel Card CSV Import Summary"),
                                    message: `
                                        <p><b>Imported Fuel Logs:</b> ${res.imported || 0}</p>
                                        <p style="color:${(res.flagged || 0) > 0 ? '#dc2626' : '#16a34a'};font-weight:700;">
                                            Fraud / Consumption Alerts Flagged: ${res.flagged || 0}
                                        </p>
                                        ${(res.skipped_details && res.skipped_details.length) ? `<hr><b>Skipped Rows:</b><br><small>${res.skipped_details.join("<br>")}</small>` : ""}
                                    `
                                });
                            }
                        });
                    };

                    if (vals.csv_text && vals.csv_text.trim()) {
                        runImport(vals.csv_text);
                    } else if (vals.csv_file) {
                        fetch(vals.csv_file).then((resp) => resp.text()).then((txt) => runImport(txt));
                    } else {
                        frappe.msgprint(__("Please attach a CSV file or paste CSV rows first."));
                    }
                }
            });
            d.show();
        });
    }
};

frappe.ui.form.on("Fleet Incident and Fine", {
    incident_date(frm) {
        if (frm.doc.record_type === "AARTO Traffic Fine" && frm.doc.incident_date && !frm.doc.discount_expiry_date) {
            frm.set_value("discount_expiry_date", frappe.datetime.add_days(frm.doc.incident_date, 32));
        }
    },
    refresh(frm) {
        if (frm.is_new()) return;

        if (frm.doc.record_type !== "AARTO Traffic Fine") {
            frm.add_custom_button(__("Create Accident Repair Job Card"), () => {
                frappe.call({
                    method: "fleet_roadcall.incidents_and_csv.create_accident_job_card",
                    args: { incident_name: frm.doc.name },
                    freeze: true,
                    callback(r) {
                        if (r.message) {
                            frappe.show_alert({ message: __("Opened Workshop Job Card {0}", [r.message]), indicator: "green" });
                            frappe.set_route("Form", "Workshop Job Card", r.message);
                        }
                    }
                });
            }, __("Actions"));
        }

        frm.add_custom_button(__("Recharge Fine / Excess (Sales Invoice)"), () => {
            frappe.call({
                method: "fleet_roadcall.incidents_and_csv.recharge_fine_or_excess_invoice",
                args: { incident_name: frm.doc.name },
                freeze: true,
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                        frappe.set_route("Form", "Sales Invoice", r.message);
                    }
                }
            });
        }, __("Actions"));
    }
});

frappe.listview_settings["Fleet Fuel Log"] = {
    onload(listview) {
        listview.page.add_inner_button(__("Import Fleet Fuel Card CSV"), () => {
            let d = new frappe.ui.Dialog({
                title: __("Bulk Import Fleet Fuel Card CSV (Engen / Shell / Sasol / Bank)"),
                fields: [
                    {
                        fieldtype: "HTML",
                        fieldname: "help_html",
                        options: `<p style="font-size:12.5px;color:var(--text-muted);">Upload a CSV file or paste CSV rows containing columns: <b>Registration No, Date, Odometer, Litres, Price/Amount, Station/Card Ref</b>. Every row is automatically scanned for overfills and L/100km fraud spikes.</p>`
                    },
                    { label: __("Upload CSV File"), fieldname: "csv_file", fieldtype: "Attach" },
                    { label: __("Or Paste CSV Content Directly"), fieldname: "csv_text", fieldtype: "Code", options: "CSV" }
                ],
                primary_action_label: __("Import & Run Fraud Audit"),
                primary_action(vals) {
                    const runImport = (csvStr) => {
                        frappe.call({
                            method: "fleet_roadcall.incidents_and_csv.import_fleet_fuel_card_csv",
                            args: { csv_content: csvStr },
                            freeze: true,
                            freeze_message: __("Importing Fuel Transactions & Running Fraud Detection..."),
                            callback(r) {
                                const res = r.message || {};
                                d.hide();
                                listview.refresh();
                                frappe.msgprint({
                                    title: __("Fleet Fuel Card CSV Import Summary"),
                                    message: `
                                        <p><b>Imported Fuel Logs:</b> ${res.imported || 0}</p>
                                        <p style="color:${(res.flagged || 0) > 0 ? '#dc2626' : '#16a34a'};font-weight:700;">
                                            Fraud / Consumption Alerts Flagged: ${res.flagged || 0}
                                        </p>
                                        ${(res.skipped_details && res.skipped_details.length) ? `<hr><b>Skipped Rows:</b><br><small>${res.skipped_details.join("<br>")}</small>` : ""}
                                    `
                                });
                            }
                        });
                    };

                    if (vals.csv_text && vals.csv_text.trim()) {
                        runImport(vals.csv_text);
                    } else if (vals.csv_file) {
                        fetch(vals.csv_file).then((resp) => resp.text()).then((txt) => runImport(txt));
                    } else {
                        frappe.msgprint(__("Please attach a CSV file or paste CSV rows first."));
                    }
                }
            });
            d.show();
        });
    }
};
