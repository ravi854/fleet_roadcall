frappe.pages["mobile-roadcall-driv"].on_page_load = function (wrapper) {
    let page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("Mobile Driver & Roadside Van App"),
        single_column: true
    });

    page.main.html(`
        <style>
            .mrd-wrap { max-width: 560px; margin: 0 auto; padding-bottom: 30px; }
            .mrd-card { background: var(--fg-color,#fff); border: 1px solid var(--border-color,#cbd5e1); border-radius: 12px; padding: 16px; margin-bottom: 14px; box-shadow: 0 2px 8px rgba(15,23,42,0.05); }
            .mrd-title { font-size: 15px; font-weight: 800; margin: 0 0 10px 0; display: flex; align-items: center; justify-content: space-between; }
            .mrd-input { height: 44px !important; font-size: 15px !important; border-radius: 8px !important; }
            .mrd-btn { width: 100%; height: 48px; font-size: 15px; font-weight: 800; border-radius: 10px; }
            .mrd-ticket { border: 1px solid #e2e8f0; border-left: 4px solid #0284c7; border-radius: 8px; padding: 10px; margin-bottom: 8px; }
        </style>
        <div class="mrd-wrap">
            <div class="mrd-card" style="border-top: 4px solid #16a34a;">
                <div class="mrd-title">
                    <span>1. Live Trip GPS Location Ping</span>
                    <span class="badge mrd-gps-status" style="background:#dcfce7;color:#166534;">GPS Ready</span>
                </div>
                <div class="form-group">
                    <select class="form-control mrd-input mrd-trip-select">
                        <option value="">-- Select Active Trip --</option>
                    </select>
                </div>
                <button class="btn btn-success mrd-btn mrd-btn-gps">Share My Live GPS Location Now</button>
                <div class="mrd-gps-hint" style="font-size:11.5px;color:#475569;margin-top:6px;">Please make sure your phone&apos;s <b>Location (GPS) is turned ON</b> and browser location permission is allowed.</div>
            </div>

            <div class="mrd-card" style="border-top: 4px solid #dc2626;">
                <div class="mrd-title">
                    <span style="color:#b91c1c;">2. Breakdown / Roadside SOS</span>
                    <span class="badge" style="background:#fee2e2;color:#991b1b;">24/7 Dispatch</span>
                </div>
                <div class="form-group">
                    <select class="form-control mrd-input mrd-sos-veh">
                        <option value="">-- Select Your Vehicle --</option>
                    </select>
                </div>
                <div class="form-group">
                    <select class="form-control mrd-input mrd-sos-cat">
                        <option>Mechanical Breakdown</option>
                        <option>Rollback / Towing Required</option>
                        <option>Tyre / Puncture</option>
                        <option>Battery / Jump Start</option>
                        <option>Accident / Recovery</option>
                        <option>Out of Fuel / Locksmith</option>
                    </select>
                </div>
                <div class="form-group">
                    <input type="text" class="form-control mrd-input mrd-sos-notes" placeholder="Highway / Landmark / Notes (GPS auto-attached)">
                </div>
                <button class="btn btn-danger mrd-btn mrd-btn-sos">SEND SOS WITH LIVE GPS PIN</button>
            </div>

            <div class="mrd-card" style="border-top: 4px solid #d97706;">
                <div class="mrd-title">
                    <span>3. Log Fuel Card / Bowser Fill</span>
                </div>
                <div class="form-group">
                    <select class="form-control mrd-input mrd-fuel-veh">
                        <option value="">-- Select Vehicle --</option>
                    </select>
                </div>
                <div class="row">
                    <div class="col-xs-6 form-group">
                        <input type="number" class="form-control mrd-input mrd-fuel-odo" placeholder="Odometer (km)">
                    </div>
                    <div class="col-xs-6 form-group">
                        <input type="number" step="0.01" class="form-control mrd-input mrd-fuel-litres" placeholder="Litres Filled">
                    </div>
                </div>
                <div class="row">
                    <div class="col-xs-6 form-group">
                        <input type="number" step="0.01" class="form-control mrd-input mrd-fuel-price" placeholder="Price / Litre (R)">
                    </div>
                    <div class="col-xs-6 form-group">
                        <input type="number" step="0.1" class="form-control mrd-input mrd-fuel-after" placeholder="Tank Level After (L)">
                    </div>
                </div>
                <button class="btn btn-warning mrd-btn mrd-btn-fuel">Submit Fuel Fill</button>
            </div>

            <div class="mrd-card">
                <div class="mrd-title">
                    <span>4. Active Roadside Callouts</span>
                    <button class="btn btn-xs btn-default mrd-btn-reload">Refresh</button>
                </div>
                <div class="mrd-tickets-list text-muted">Loading active callouts...</div>
            </div>
        </div>
    `);

    const loadContext = () => {
        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.mobile_roadcall_driv.mobile_roadcall_driv.get_mobile_driver_context",
            callback(r) {
                const res = r.message || {};
                const trips = res.trips || [];
                const vehicles = res.vehicles || [];
                const tickets = res.tickets || [];

                page.main.find(".mrd-trip-select").html(
                    `<option value="">-- Select Active Trip --</option>` +
                    trips.map((t) => `<option value="${t.name}">${frappe.utils.escape_html(t.registration_number || t.vehicle_unit)} — ${frappe.utils.escape_html(t.route || t.name)} (${t.trip_status})</option>`).join("")
                );

                const vehOpts = `<option value="">-- Select Vehicle (Reg / VIN) --</option>` +
                    vehicles.map((v) => {
                        const reg = v.registration_number || v.name;
                        const vin = v.vin_number && v.vin_number !== reg ? ` | VIN: ${v.vin_number}` : "";
                        const mm = `${v.make || ""} ${v.model || ""}`.trim();
                        return `<option value="${v.name}">${frappe.utils.escape_html(reg + vin + (mm ? " (" + mm + ")" : ""))}</option>`;
                    }).join("");
                page.main.find(".mrd-sos-veh, .mrd-fuel-veh").html(vehOpts);

                if (!tickets.length) {
                    page.main.find(".mrd-tickets-list").html(`<div class="text-center" style="padding:12px;">No open roadside callouts right now.</div>`);
                } else {
                    page.main.find(".mrd-tickets-list").html(tickets.map((tk) => `
                        <div class="mrd-ticket">
                            <div style="display:flex;justify-content:space-between;align-items:center;">
                                <b>${frappe.utils.escape_html(tk.vehicle_unit || tk.name)}</b>
                                <span class="badge">${frappe.utils.escape_html(tk.breakdown_category || tk.status)}</span>
                            </div>
                            <div style="font-size:12.5px;margin-top:4px;">${frappe.utils.escape_html(tk.breakdown_location || tk.subject)}</div>
                            <div style="margin-top:8px;display:flex;gap:8px;">
                                <a href="/desk/hd-ticket/${encodeURIComponent(tk.name)}" class="btn btn-xs btn-default">Open Ticket</a>
                                ${tk.workshop_job_card ? `<a href="/desk/workshop-job-card/${encodeURIComponent(tk.workshop_job_card)}" class="btn btn-xs btn-primary">Open Job Card</a>` : ""}
                            </div>
                        </div>
                    `).join(""));
                }
            }
        });
    };

    const getCoords = (cb) => {
        if (!navigator.geolocation) {
            cb(null, null);
            return;
        }
        navigator.geolocation.getCurrentPosition(
            (pos) => cb(pos.coords.latitude, pos.coords.longitude, pos.coords.speed ? Math.round(pos.coords.speed * 3.6) : 0),
            () => cb(null, null, 0),
            { enableHighAccuracy: true, timeout: 8000 }
        );
    };

    page.main.on("click", ".mrd-btn-gps", () => {
        const trip = page.main.find(".mrd-trip-select").val();
        if (!trip) {
            frappe.msgprint(__("Please select your active trip first."));
            return;
        }
        page.main.find(".mrd-gps-status").text("Locating...");
        getCoords((lat, lng, spd) => {
            if (!lat || !lng) {
                page.main.find(".mrd-gps-status").text("GPS Blocked");
                frappe.msgprint({ title: __("Phone Location Required"), indicator: "red", message: __("Unable to read phone GPS. Please make sure your phone&apos;s <b>Location (GPS) is turned ON</b> and allow Location permission in your browser settings, then tap again.") });
                return;
            }
            frappe.call({
                method: "fleet_roadcall.fleet_roadcall.page.mobile_roadcall_driv.mobile_roadcall_driv.mobile_send_gps_update",
                args: { trip_name: trip, latitude: lat, longitude: lng, speed_kmh: spd },
                callback(r) {
                    const d = r.message || {};
                    page.main.find(".mrd-gps-status").text(`${d.trip_status} (${d.offset_m}m)`);
                    frappe.show_alert({ message: __("GPS Updated: {0} ({1}m from route)", [d.trip_status, d.offset_m]), indicator: d.trip_status === "En Route" ? "green" : "red" });
                }
            });
        });
    });

    page.main.on("click", ".mrd-btn-sos", () => {
        const veh = page.main.find(".mrd-sos-veh").val();
        const cat = page.main.find(".mrd-sos-cat").val();
        const notes = page.main.find(".mrd-sos-notes").val();
        if (!veh) {
            frappe.msgprint(__("Please select your Vehicle first."));
            return;
        }
        getCoords((lat, lng) => {
            frappe.call({
                method: "fleet_roadcall.fleet_roadcall.page.mobile_roadcall_driv.mobile_roadcall_driv.mobile_trigger_sos",
                args: { vehicle_unit: veh, breakdown_category: cat, latitude: lat, longitude: lng, notes: notes },
                freeze: true,
                callback(r) {
                    if (r.message) {
                        frappe.show_alert({ message: __("SOS Sent! Ticket {0} created with GPS pin.", [r.message]), indicator: "red" }, 6);
                        page.main.find(".mrd-sos-notes").val("");
                        loadContext();
                    }
                }
            });
        });
    });

    page.main.on("click", ".mrd-btn-fuel", () => {
        const veh = page.main.find(".mrd-fuel-veh").val();
        const odo = page.main.find(".mrd-fuel-odo").val();
        const litres = page.main.find(".mrd-fuel-litres").val();
        const price = page.main.find(".mrd-fuel-price").val();
        const afterL = page.main.find(".mrd-fuel-after").val();
        const trip = page.main.find(".mrd-trip-select").val();
        if (!veh || !odo || !litres) {
            frappe.msgprint(__("Please select Vehicle and enter Odometer and Litres Filled."));
            return;
        }
        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.mobile_roadcall_driv.mobile_roadcall_driv.mobile_log_fuel",
            args: { vehicle_unit: veh, odometer_km: odo, litres_filled: litres, price_per_litre: price, sensor_after_l: afterL, trip_name: trip },
            freeze: true,
            callback(r) {
                const res = r.message || {};
                frappe.show_alert({
                    message: __("Fuel Logged ({0}): R {1} | {2} L/100km | Status: {3}", [res.name, res.total_cost, res.l100, res.fraud_flag]),
                    indicator: res.fraud_flag === "Normal" ? "green" : "red"
                }, 6);
                page.main.find(".mrd-fuel-odo, .mrd-fuel-litres, .mrd-fuel-price, .mrd-fuel-after").val("");
            }
        });
    });

    page.main.on("click", ".mrd-btn-reload", loadContext);
    loadContext();
};
