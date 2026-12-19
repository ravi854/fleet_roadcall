function render_pinned_vehicle_banner(frm, info) {
    const $host = frm.$wrapper.find(".form-layout");
    if (!$host.length) return;
    $host.find(".rc-desk-pinned-vehicle").remove();
    if (!info || !info.vehicle_unit) return;

    const cov = info.contract_type || "Ad-Hoc / Spot Rate";
    const isFml = cov.includes("FML");
    const badgeBg = isFml ? "#dcfce7" : "#e0f2fe";
    const badgeFg = isFml ? "#166534" : "#075985";
    const digits = (info.caller_mobile || "").replace(/\D/g, "");
    const waDigits = digits.startsWith("0") && digits.length === 10 ? "27" + digits.slice(1) : digits;

    $host.prepend(`
        <div class="rc-desk-pinned-vehicle" style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);color:#f8fafc;border-radius:10px;padding:12px 16px;margin:10px 15px 6px 15px;display:flex;flex-wrap:wrap;gap:14px;align-items:center;justify-content:space-between;box-shadow:0 4px 12px rgba(15,23,42,0.14);">
            <div>
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span style="font-size:16px;font-weight:900;letter-spacing:0.4px;color:#38bdf8;">${frappe.utils.escape_html(info.registration_number)}</span>
                    <span style="font-size:12px;background:#334155;color:#e2e8f0;padding:2px 8px;border-radius:6px;font-weight:700;">VIN: ${frappe.utils.escape_html(info.vin_number)}</span>
                    <span style="font-size:12px;background:${badgeBg};color:${badgeFg};padding:2px 9px;border-radius:999px;font-weight:800;">${frappe.utils.escape_html(cov)}</span>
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
}

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.doc.vehicle_unit) {
            frappe.call({
                method: "fleet_roadcall.dispatch.get_vehicle_caller_info",
                args: { vehicle_unit: frm.doc.vehicle_unit },
                callback(r) {
                    render_pinned_vehicle_banner(frm, r.message || {});
                }
            });
        } else {
            render_pinned_vehicle_banner(frm, null);
        }
    },
    vehicle_unit(frm) {
        if (!frm.doc.vehicle_unit) {
            render_pinned_vehicle_banner(frm, null);
            return;
        }
        frappe.call({
            method: "fleet_roadcall.dispatch.get_vehicle_caller_info",
            args: { vehicle_unit: frm.doc.vehicle_unit },
            callback(r) {
                const info = r.message || {};
                if (info.customer) frm.set_value("customer", info.customer);
                if (info.vin_number && frm.fields_dict.pinned_vin_number) frm.set_value("pinned_vin_number", info.vin_number);
                if (info.make_model && frm.fields_dict.pinned_make_model) frm.set_value("pinned_make_model", info.make_model);
                if (info.caller_name && frm.fields_dict.caller_name) frm.set_value("caller_name", info.caller_name);
                if (info.caller_mobile && frm.fields_dict.caller_mobile) frm.set_value("caller_mobile", info.caller_mobile);
                render_pinned_vehicle_banner(frm, info);
            }
        });
    }
});
