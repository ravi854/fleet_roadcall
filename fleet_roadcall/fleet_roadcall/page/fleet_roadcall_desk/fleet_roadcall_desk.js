frappe.pages["fleet-roadcall-desk"].on_page_load = function (wrapper) {
    let page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("24/7 Roadcall Call-Centre Console"),
        single_column: true
    });

    page.main.html(`
        <style>
            @media (max-width: 768px) {
                .rc-btn-inhouse, .rc-btn-3rd { width: 100% !important; height: 46px !important; font-size: 14px !important; }
                .rc-reg, .rc-model, .rc-cat, .rc-caller, .rc-mobile, .rc-loc, .rc-subj, .rc-provider { height: 44px !important; font-size: 15px !important; }
            }
        </style>
        <div style="max-width:860px;margin:0 auto;background:var(--fg-color,#fff);border:1px solid var(--border-color,#cbd5e1);border-radius:10px;padding:20px;">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
                <h4 style="margin:0;font-weight:800;">Single-Screen Breakdown Intake &amp; Dispatch</h4>
                <span class="rc-coverage-badge badge" style="background:#e2e8f0;color:#1e293b;font-size:12px;padding:6px 10px;">Type or Select Reg No / VIN to Check Coverage</span>
            </div>
            <div class="row">
                <div class="col-sm-4 form-group">
                    <label style="font-weight:700;">1. Vehicle Reg No. or VIN (Type or Select) *</label>
                    <input type="text" list="rc-veh-datalist" class="form-control rc-reg" placeholder="Select or type Reg No / VIN" style="text-transform:uppercase;font-weight:800;">
                    <datalist id="rc-veh-datalist"></datalist>
                </div>
                <div class="col-sm-4 form-group">
                    <label style="font-weight:700;">Vehicle Make &amp; Model</label>
                    <input type="text" class="form-control rc-model" placeholder="e.g. Toyota Hilux 2.8">
                </div>
                <div class="col-sm-4 form-group">
                    <label style="font-weight:700;">Breakdown Category *</label>
                    <select class="form-control rc-cat">
                        <option>Mechanical Breakdown</option>
                        <option>Rollback / Towing Required</option>
                        <option>Tyre / Puncture</option>
                        <option>Battery / Jump Start</option>
                        <option>Accident / Recovery</option>
                        <option>Out of Fuel / Locksmith</option>
                    </select>
                </div>
            </div>
            <div class="row">
                <div class="col-sm-6 form-group">
                    <label style="font-weight:700;">2. Caller / Driver Full Name *</label>
                    <input type="text" class="form-control rc-caller" placeholder="Auto-fills if existing vehicle, or type new caller">
                </div>
                <div class="col-sm-6 form-group">
                    <label style="font-weight:700;">Caller / Driver Mobile (SA) *</label>
                    <input type="text" class="form-control rc-mobile" placeholder="e.g. 0821234567">
                </div>
            </div>
            <div class="row">
                <div class="col-sm-6 form-group">
                    <label style="font-weight:700;">3. Breakdown Location / Highway / GPS Pin *</label>
                    <input type="text" class="form-control rc-loc" placeholder="e.g. N1 North near 14th Ave, Roodepoort">
                </div>
                <div class="col-sm-6 form-group">
                    <label style="font-weight:700;">Fault Summary</label>
                    <input type="text" class="form-control rc-subj" placeholder="e.g. Vehicle overheating / blown radiator hose">
                </div>
            </div>
            <hr>
            <div class="row" style="align-items:flex-end;">
                <div class="col-sm-6 form-group">
                    <label style="font-weight:700;">3rd-Party Roadside Provider (Only if outsourcing)</label>
                    <select class="form-control rc-provider">
                        <option value="">-- Select 3rd-Party Tow / Tyre / Battery Provider --</option>
                    </select>
                </div>
                <div class="col-sm-6 form-group" style="display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap;">
                    <button class="btn btn-primary rc-btn-inhouse" style="font-weight:700;">1. Log &amp; Dispatch In-House (Job Card)</button>
                    <button class="btn btn-warning rc-btn-3rd" style="font-weight:700;">2. Log &amp; Dispatch 3rd-Party (PO + WhatsApp)</button>
                </div>
            </div>
        </div>
    `);

    // Populate type-or-select Vehicle Reg/VIN datalist
    frappe.call({
        method: "fleet_roadcall.fleet_roadcall.page.fleet_roadcall_desk.fleet_roadcall_desk.get_fleet_vehicles_list",
        callback(r) {
            const vehs = r.message || [];
            const optsHtml = vehs.map((v) => {
                const reg = v.registration_number || v.name;
                const vin = v.vin_number && v.vin_number !== reg ? ` | VIN: ${v.vin_number}` : "";
                const mm = `${v.make || ""} ${v.model || ""}`.trim();
                const person = v.driver_name || v.owner_name || "";
                const label = `${reg}${vin}${mm ? " | " + mm : ""}${person ? " | " + person : ""}`;
                return `<option value="${frappe.utils.escape_html(label)}">`;
            }).join("");
            page.main.find("#rc-veh-datalist").html(optsHtml);
        }
    });

    // Load active Roadside Providers into dropdown
    frappe.db.get_list("Roadside Provider", {
        filters: { is_active: 1 },
        fields: ["name", "service_specialty", "province_area"],
        limit: 100
    }).then((provs) => {
        let opts = `<option value="">-- Select 3rd-Party Tow / Tyre / Battery Provider --</option>` +
            (provs || []).map((p) => `<option value="${frappe.utils.escape_html(p.name)}">${frappe.utils.escape_html(p.name)} (${p.service_specialty}${p.province_area ? " - " + p.province_area : ""})</option>`).join("");
        page.main.find(".rc-provider").html(opts);
    });

    const checkReg = () => {
        let reg = page.main.find(".rc-reg").val().trim();
        if (!reg) return;
        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.fleet_roadcall_desk.fleet_roadcall_desk.lookup_vehicle_by_reg",
            args: { reg_or_vin: reg },
            callback(r) {
                let v = r.message;
                if (v) {
                    page.main.find(".rc-model").val(`${v.make || ""} ${v.model || ""}`.trim());
                    if (v.customer_name) page.main.find(".rc-caller").val(v.customer_name);
                    if (v.mobile_no) page.main.find(".rc-mobile").val(v.mobile_no);
                    let cov = v.contract_type || "Ad-Hoc / Spot Rate";
                    let bg = cov.includes("FML") ? "#dcfce7" : "#e0f2fe";
                    let fg = cov.includes("FML") ? "#166534" : "#075985";
                    page.main.find(".rc-coverage-badge").text(`EXISTING FLEET: ${cov}`).css({ background: bg, color: fg });
                } else {
                    page.main.find(".rc-coverage-badge").text("NEW / UNLISTED VEHICLE (Will Auto-Register as Ad-Hoc)").css({ background: "#fef3c7", color: "#92400e" });
                }
            }
        });
    };
    page.main.find(".rc-reg").on("change blur", checkReg).on("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); checkReg(); } });

    const submitCall = (action) => {
        let payload = {
            reg_no: page.main.find(".rc-reg").val(),
            make_model: page.main.find(".rc-model").val(),
            breakdown_category: page.main.find(".rc-cat").val(),
            caller_name: page.main.find(".rc-caller").val(),
            caller_mobile: page.main.find(".rc-mobile").val(),
            breakdown_location: page.main.find(".rc-loc").val(),
            subject: page.main.find(".rc-subj").val(),
            dispatch_action: action,
            roadside_provider: page.main.find(".rc-provider").val(),
        };
        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.fleet_roadcall_desk.fleet_roadcall_desk.create_and_dispatch_roadcall",
            args: { payload: payload },
            freeze: true,
            freeze_message: __("Logging Call & Dispatching..."),
            callback(r) {
                let res = r.message || {};
                if (res.mode === "in_house" && res.job_card) {
                    frappe.show_alert({ message: __("Ticket {0} & Job Card {1} created!", [res.ticket, res.job_card]), indicator: "green" });
                    frappe.set_route("Form", "Workshop Job Card", res.job_card);
                } else if (res.mode === "third_party") {
                    frappe.show_alert({ message: __("Ticket {0} & Callout PO {1} created!", [res.ticket, res.po_name]), indicator: "green" });
                    if (res.wa_url) window.open(res.wa_url, "_blank");
                    frappe.set_route("Form", "HD Ticket", res.ticket);
                }
            }
        });
    };

    page.main.find(".rc-btn-inhouse").on("click", () => submitCall("in_house"));
    page.main.find(".rc-btn-3rd").on("click", () => submitCall("third_party"));
};
