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

            frm.add_custom_button(__("Dispatch 3rd-Party Provider"), () => {
                frappe.prompt(
                    [
                        {
                            label: __("Select 3rd-Party Roadside Provider"),
                            fieldname: "provider",
                            fieldtype: "Link",
                            options: "Roadside Provider",
                            default: frm.doc.roadside_provider || "",
                            reqd: 1
                        },
                        {
                            label: __("Authorized Callout / Tow Rate (Excl. VAT — leave 0 for Provider Default)"),
                            fieldname: "custom_rate",
                            fieldtype: "Currency",
                            default: 0
                        }
                    ],
                    (vals) => {
                        frappe.call({
                            method: "fleet_roadcall.dispatch.dispatch_third_party_provider",
                            args: {
                                ticket_name: frm.doc.name,
                                provider_name: vals.provider,
                                custom_rate: vals.custom_rate || 0
                            },
                            freeze: true,
                            callback(r) {
                                if (r.message) {
                                    frappe.show_alert({ message: __("3rd-Party PO {0} created!", [r.message.po]), indicator: "green" });
                                    frm.reload_doc();
                                    if (r.message.wa_url) window.open(r.message.wa_url, "_blank");
                                }
                            }
                        });
                    },
                    __("Dispatch 3rd-Party Roadside Provider"),
                    __("Create PO & Open WhatsApp")
                );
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

frappe.ui.form.on("HD Ticket", {
    vehicle_unit(frm) {
        if (!frm.doc.vehicle_unit) return;
        frappe.call({
            method: "fleet_roadcall.dispatch.get_vehicle_caller_info",
            args: { vehicle_unit: frm.doc.vehicle_unit },
            callback(r) {
                const info = r.message || {};
                if (info.customer && !frm.doc.customer) frm.set_value("customer", info.customer);
                if (info.caller_name) frm.set_value("caller_name", info.caller_name);
                if (info.caller_mobile) frm.set_value("caller_mobile", info.caller_mobile);
            }
        });
    }
});

function rc_render_top_vehicle_banner(frm, info) {
    const $wrap = $(frm.wrapper);
    $wrap.find(".rc-desk-pinned-vehicle").remove();
    if (!info || !info.vehicle_unit) return;

    const cov = info.contract_type || "Ad-Hoc / Spot Rate";
    const isFml = cov.includes("FML");
    const badgeBg = isFml ? "#dcfce7" : "#e0f2fe";
    const badgeFg = isFml ? "#166534" : "#075985";
    const digits = (info.caller_mobile || "").replace(/\D/g, "");
    const waDigits = digits.startsWith("0") && digits.length === 10 ? "27" + digits.slice(1) : digits;
    const qtnName = frm.doc.roadside_quotation || "";
    const qtnStatus = frm.doc.quote_approval_status || "";
    const qtnBg = qtnStatus === "Approved" ? "#16a34a" : (qtnStatus === "Rejected" ? "#dc2626" : "#f59e0b");
    const qtnFg = qtnStatus === "Approved" || qtnStatus === "Rejected" ? "#fff" : "#0f172a";
    const qtnBadgeHtml = qtnName
        ? `<a href="/desk/quotation/${encodeURIComponent(qtnName)}" style="font-size:12px;background:${qtnBg};color:${qtnFg};padding:2px 10px;border-radius:999px;font-weight:800;text-decoration:none;">Quote ${frappe.utils.escape_html(qtnName)}: ${frappe.utils.escape_html(qtnStatus || "Pending")}</a>`
        : "";
    const gpsBadgeHtml = (frm.doc.breakdown_latitude && frm.doc.breakdown_longitude)
        ? `<a href="https://google.com{frm.doc.breakdown_latitude},${frm.doc.breakdown_longitude}" target="_blank" style="font-size:12px;background:#0284c7;color:#fff;padding:2px 10px;border-radius:999px;font-weight:800;text-decoration:none;">GPS: ${frm.doc.distance_from_depot_km || 0} km (~${frm.doc.estimated_travel_mins || 0}m)</a>`
        : "";

    const $banner = $(`
        <div class="rc-desk-pinned-vehicle" style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);color:#f8fafc;border-radius:10px;padding:12px 16px;margin:10px 15px 10px 15px;display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between;box-shadow:0 4px 12px rgba(15,23,42,0.16);z-index:5;position:relative;">
            <div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span style="font-size:16px;font-weight:900;letter-spacing:0.4px;color:#38bdf8;">${frappe.utils.escape_html(info.registration_number)}</span>
                    <span style="font-size:12px;background:#334155;color:#e2e8f0;padding:2px 8px;border-radius:6px;font-weight:700;">VIN: ${frappe.utils.escape_html(info.vin_number)}</span>
                    <span style="font-size:12px;background:${badgeBg};color:${badgeFg};padding:2px 9px;border-radius:999px;font-weight:800;">${frappe.utils.escape_html(cov)}</span> ${qtnBadgeHtml} ${gpsBadgeHtml}${(info.open_ticket && info.open_ticket.name && frm.is_new()) ? `<a href="/desk/hd-ticket/${encodeURIComponent(info.open_ticket.name)}" style="font-size:12px;background:#dc2626;color:#fff;padding:2px 9px;border-radius:999px;font-weight:800;text-decoration:none;">OPEN TICKET EXISTS: ${frappe.utils.escape_html(info.open_ticket.name)} &rarr;</a>` : ""}
                </div>
                <div style="font-size:12.5px;color:#cbd5e1;margin-top:4px;">
                    <b>${frappe.utils.escape_html(info.make_model || "Vehicle")}</b>
                    ${info.odometer ? ` &bull; Odometer: <b>${Number(info.odometer).toLocaleString()} km</b>` : ""}
                    ${info.customer_name ? ` &bull; Client: <b>${frappe.utils.escape_html(info.customer_name)}</b>` : ""}
                    ${info.fleet_contract ? ` (${frappe.utils.escape_html(info.fleet_contract)})` : ""}
                </div>
            </div>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                <div style="text-align:right;">
                    <div style="font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:700;">Primary Driver / Contact</div>
                    <div style="font-size:13.5px;font-weight:800;color:#fff;">${frappe.utils.escape_html(info.caller_name || "Unassigned")}</div>
                    <div style="font-size:12px;color:#38bdf8;">${frappe.utils.escape_html(info.caller_mobile || "No Mobile")}</div>
                </div>
                ${digits ? `<a href="tel:${digits}" class="btn btn-xs btn-default" style="font-weight:700;">Call</a>` : ""}
                ${waDigits ? `<a href="https://wa.me/${waDigits}" target="_blank" class="btn btn-xs btn-success" style="font-weight:700;">WhatsApp</a>` : ""}
            </div>
        </div>
    `);

    const $target = $wrap.find(".form-page").first();
    if ($target.length) {
        $target.prepend($banner);
    } else {
        $wrap.prepend($banner);
    }
}

frappe.ui.form.on("HD Ticket", {
    onload_post_render(frm) {
        if (frm.doc.vehicle_unit) frm.trigger("vehicle_unit");
    },
    refresh(frm) {
        if (frm.doc.vehicle_unit) {
            frappe.call({
                method: "fleet_roadcall.dispatch.get_vehicle_caller_info",
                args: { vehicle_unit: frm.doc.vehicle_unit },
                callback(r) {
                    rc_render_top_vehicle_banner(frm, r.message || {});
                }
            });
        } else {
            rc_render_top_vehicle_banner(frm, null);
        }
    },
    vehicle_unit(frm) {
        if (!frm.doc.vehicle_unit) {
            rc_render_top_vehicle_banner(frm, null);
            return;
        }
        frappe.call({
            method: "fleet_roadcall.dispatch.get_vehicle_caller_info",
            args: { vehicle_unit: frm.doc.vehicle_unit },
            callback(r) {
                const info = r.message || {};
                const syncFieldIfEmpty = (fn, val) => {
                    if (val && frm.fields_dict[fn] && !frm.doc[fn]) {
                        frm.doc[fn] = val;
                        frm.refresh_field(fn);
                    }
                };
                if (frm.is_new()) {
                    if (info.customer && !frm.doc.customer) frm.set_value("customer", info.customer);
                    if (info.vin_number && frm.fields_dict.pinned_vin_number) frm.set_value("pinned_vin_number", info.vin_number);
                    if (info.make_model && frm.fields_dict.pinned_make_model) frm.set_value("pinned_make_model", info.make_model);
                    if (info.caller_name && frm.fields_dict.caller_name) frm.set_value("caller_name", info.caller_name);
                    if (info.caller_mobile && frm.fields_dict.caller_mobile) frm.set_value("caller_mobile", info.caller_mobile);
                } else {
                    syncFieldIfEmpty("pinned_vin_number", info.vin_number);
                    syncFieldIfEmpty("pinned_make_model", info.make_model);
                    syncFieldIfEmpty("caller_name", info.caller_name);
                    syncFieldIfEmpty("caller_mobile", info.caller_mobile);
                }
                rc_render_top_vehicle_banner(frm, info);
            }
        });
    }
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (!frm.is_new() && frm.doc.provider_po) {
            frm.add_custom_button(__("Bill Callout to Customer (Sales Invoice)"), () => {
                frappe.prompt(
                    [{ label: __("Handling Markup %"), fieldname: "markup", fieldtype: "Float", default: 15, reqd: 1 }],
                    (vals) => {
                        frappe.call({
                            method: "fleet_roadcall.dispatch.create_roadcall_customer_invoice",
                            args: { ticket_name: frm.doc.name, markup_percent: vals.markup },
                            freeze: true,
                            callback(r) {
                                if (r.message) {
                                    frappe.show_alert({ message: __("Created Sales Invoice {0}", [r.message]), indicator: "green" });
                                    frappe.set_route("Form", "Sales Invoice", r.message);
                                }
                            }
                        });
                    },
                    __("Re-Bill 3rd-Party Callout to Client"),
                    __("Create Sales Invoice")
                );
            }, __("Roadside Dispatch"));
        }
    }
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.is_new()) return;

        const openNewQuotePrompt = (forceNew = 0) => {
            frappe.prompt(
                [
                    { label: __("Callout Base Fee (Excl. VAT)"), fieldname: "callout_fee", fieldtype: "Currency", default: 850, reqd: 1 },
                    { label: __("Estimated Tow Distance (km)"), fieldname: "est_tow_km", fieldtype: "Float", default: 0 },
                    { label: __("Per KM Tow Rate (Excl. VAT)"), fieldname: "per_km_rate", fieldtype: "Currency", default: 28 },
                    { label: __("Parts / Battery / Tyre Estimate (Excl. VAT)"), fieldname: "parts_or_extra", fieldtype: "Currency", default: 0 },
                    { label: __("Parts / Extra Description"), fieldname: "extra_desc", fieldtype: "Data" }
                ],
                (vals) => {
                    frappe.call({
                        method: "fleet_roadcall.dispatch.create_roadside_predispatch_quote",
                        args: {
                            ticket_name: frm.doc.name,
                            callout_fee: vals.callout_fee,
                            est_tow_km: vals.est_tow_km,
                            per_km_rate: vals.per_km_rate,
                            parts_or_extra: vals.parts_or_extra,
                            extra_desc: vals.extra_desc,
                            force_new: forceNew
                        },
                        freeze: true,
                        callback(r) {
                            const res = r.message || {};
                            if (res.quotation) {
                                frappe.show_alert({ message: __("Quote {0} created (R {1} Incl. VAT)", [res.quotation, res.grand_total]), indicator: "green" });
                                frm.reload_doc();
                                if (res.wa_url) window.open(res.wa_url, "_blank");
                            }
                        }
                    });
                },
                __("Create & Send Pre-Dispatch Roadside Estimate"),
                __("Submit Quote & Open WhatsApp")
            );
        };

        frm.add_custom_button(__("Send Pre-Dispatch Quote (WhatsApp)"), () => {
            if (frm.doc.roadside_quotation) {
                let d = new frappe.ui.Dialog({
                    title: __("Pre-Dispatch Quote Already Exists"),
                    fields: [
                        {
                            fieldtype: "HTML",
                            fieldname: "msg_html",
                            options: `<p>Quotation <b>${frappe.utils.escape_html(frm.doc.roadside_quotation)}</b> (Status: <b>${frappe.utils.escape_html(frm.doc.quote_approval_status || "Pending")}</b>) is already created for this ticket.</p><p>Would you like to <b>resend the existing quote</b> via WhatsApp or create a <b>revised new quote</b>?</p>`
                        }
                    ],
                    primary_action_label: __("Resend Existing Quote (WhatsApp)"),
                    primary_action() {
                        d.hide();
                        frappe.call({
                            method: "fleet_roadcall.dispatch.resend_roadside_predispatch_quote",
                            args: { ticket_name: frm.doc.name },
                            freeze: true,
                            callback(r) {
                                const res = r.message || {};
                                frappe.show_alert({ message: __("Resending Quote {0} on WhatsApp", [res.quotation]), indicator: "green" });
                                if (res.wa_url) window.open(res.wa_url, "_blank");
                            }
                        });
                    },
                    secondary_action_label: __("Create Revised New Quote"),
                    secondary_action() {
                        d.hide();
                        openNewQuotePrompt(1);
                    }
                });
                d.show();
            } else {
                openNewQuotePrompt(0);
            }
        }, __("Roadside Dispatch"));
    }
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.is_new()) return;

        if (frm.doc.breakdown_latitude && frm.doc.breakdown_longitude) {
            const distLbl = frm.doc.distance_from_depot_km
                ? `${frm.doc.distance_from_depot_km} km (~${frm.doc.estimated_travel_mins || 0} mins from Depot)`
                : "GPS Pin Attached";
            frm.dashboard.add_comment(
                __("Breakdown GPS Location: <b>{0}</b> &bull; <a href='https://google.com/maps?q={1},{2}' target='_blank'>View Pin</a>", [distLbl, frm.doc.breakdown_latitude, frm.doc.breakdown_longitude]),
                "blue",
                true
            );

            frm.add_custom_button(__("Plan Rescue Trip (GPS Route)"), () => {
                frappe.prompt(
                    [
                        {
                            label: __("Select Service Van / Rescue Vehicle"),
                            fieldname: "rescue_vehicle",
                            fieldtype: "Link",
                            options: "Vehicle Unit",
                            default: frm.doc.vehicle_unit,
                            reqd: 1
                        },
                        {
                            label: __("Assigned Driver / Technician (Optional)"),
                            fieldname: "driver",
                            fieldtype: "Link",
                            options: "Employee"
                        }
                    ],
                    (vals) => {
                        frappe.call({
                            method: "fleet_roadcall.dispatch.plan_rescue_trip_from_ticket",
                            args: {
                                ticket_name: frm.doc.name,
                                rescue_vehicle_unit: vals.rescue_vehicle,
                                driver_employee: vals.driver
                            },
                            freeze: true,
                            callback(r) {
                                const res = r.message || {};
                                if (res.trip) {
                                    frappe.show_alert({
                                        message: __("Rescue Trip {0} planned ({1} km, ~{2} mins)", [res.trip, res.distance_km, res.eta_mins]),
                                        indicator: "green"
                                    });
                                    frm.reload_doc();
                                    if (res.nav_url) window.open(res.nav_url, "_blank");
                                }
                            }
                        });
                    },
                    __("Plan Rescue / Recovery Trip from Depot"),
                    __("Create Trip & Open Route")
                );
            }, __("Roadside Dispatch"));
        }
    }
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__("Digital E-Sign / WhatsApp Link"), () => {
            frappe.call({
                method: "fleet_roadcall.www.e_sign.get_esign_link_and_whatsapp",
                args: { dt: "HD Ticket", dn: frm.doc.name },
                callback(r) {
                    const res = r.message || {};
                    if (!res.sign_url) return;
                    let d = new frappe.ui.Dialog({
                        title: __("Digital Document Signature ({0})", [frm.doc.name]),
                        fields: [
                            {
                                fieldtype: "HTML",
                                fieldname: "esign_html",
                                options: `
                                    <p>Sign immediately on this tablet/screen or share the mobile E-Sign link via WhatsApp:</p>
                                    <input type="text" class="form-control" value="${res.sign_url}" readonly onclick="this.select()" style="margin-bottom:12px;">
                                    <div style="display:flex;gap:8px;flex-wrap:wrap;">
                                        <a href="${res.sign_url}" target="_blank" class="btn btn-primary btn-sm" style="font-weight:700;">Open Signature Pad Now &rarr;</a>
                                        <button type="button" class="btn btn-default btn-sm es-copy-btn" style="font-weight:700;">Copy Link</button>
                                        <a href="${res.wa_url}" target="_blank" class="btn btn-success btn-sm" style="font-weight:700;">Send via WhatsApp &rarr;</a>
                                    </div>
                                `
                            }
                        ]
                    });
                    d.show();
                    d.$wrapper.find(".es-copy-btn").on("click", () => {
                        frappe.utils.copy_to_clipboard(res.sign_url);
                    });
                }
            });
        }, __("Roadside Dispatch"));
    }
});
