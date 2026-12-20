frappe.pages["roadcall-command"].on_page_load = function (wrapper) {
    let page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("24/7 Helpdesk & Roadcall Command Center"),
        single_column: true
    });

    page.main.html(`
        <style>
            .rc-cmd-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between; background:var(--fg-color,#fff); border:1px solid var(--border-color,#cbd5e1); border-radius:10px; padding:10px 14px; margin-bottom:12px; }
            .rc-kpi-grid { display:grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap:10px; margin-bottom:14px; }
            .rc-kpi-box { background:var(--fg-color,#fff); border:1px solid var(--border-color,#cbd5e1); border-top:4px solid #0284c7; border-radius:9px; padding:10px 14px; }
            .rc-kpi-lbl { font-size:11.5px; font-weight:700; color:var(--text-muted); text-transform:uppercase; }
            .rc-kpi-val { font-size:22px; font-weight:900; margin-top:2px; }
            .rc-main-grid { display:grid; grid-template-columns: 1.55fr 1fr; gap:14px; }
            @media (max-width: 992px) { .rc-main-grid { grid-template-columns: 1fr; } }
            .rc-panel { background:var(--fg-color,#fff); border:1px solid var(--border-color,#cbd5e1); border-radius:10px; padding:14px; }
            .rc-panel-hdr { display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; border-bottom:1px solid var(--border-color,#e2e8f0); padding-bottom:8px; }
            .rc-ticket-card { border:1px solid var(--border-color,#e2e8f0); border-left:4px solid #0284c7; border-radius:8px; padding:11px 13px; margin-bottom:10px; }
            .rc-trip-row { border:1px solid var(--border-color,#e2e8f0); border-left:4px solid #16a34a; border-radius:7px; padding:9px 11px; margin-bottom:8px; }
        </style>

        <!-- Quick Navigation Toolbar -->
        <div class="rc-cmd-bar">
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
                <a href="/desk/fleet-roadcall-desk" class="btn btn-sm btn-primary" style="font-weight:700;">+ New Roadcall Intake</a>
                <a href="/helpdesk/tickets" class="btn btn-sm btn-default" style="font-weight:700;">Helpdesk Agent Portal</a>
                <a href="/desk/fleet-trip-map" class="btn btn-sm btn-info" style="font-weight:700;">Live Fleet GPS Map</a>
                <a href="/desk/mobile-roadcall-driv" class="btn btn-sm btn-success" style="font-weight:700;">Mobile Driver App</a>
                <a href="/desk/query-report/Total%20Fleet%20Cost-Per-KM%20and%20Vehicle%20PnL" class="btn btn-sm btn-default" style="font-weight:700;">Fleet TCO &amp; P&amp;L</a>
                <a href="/desk/fleet-roadcall" class="btn btn-sm btn-default">All Fleet Masters</a>
            </div>
            <div style="display:flex;gap:8px;align-items:center;">
                <select class="form-control input-sm rc-cmd-filter" style="width:155px;font-weight:600;">
                    <option value="Open">Open Callouts Only</option>
                    <option value="All">All Tickets (Incl. Closed)</option>
                </select>
                <button class="btn btn-sm btn-default rc-cmd-refresh">Refresh</button>
            </div>
        </div>

        <!-- Real-Time KPI Strip -->
        <div class="rc-kpi-grid">
            <div class="rc-kpi-box" style="border-top-color:#dc2626;">
                <div class="rc-kpi-lbl">Open Roadcall Tickets</div>
                <div class="rc-kpi-val" style="color:#dc2626;"><span class="k-open">0</span> <small style="font-size:12px;color:#991b1b;">(<span class="k-urgent">0</span> SOS)</small></div>
            </div>
            <div class="rc-kpi-box" style="border-top-color:#0284c7;">
                <div class="rc-kpi-lbl">In-House vs 3rd-Party</div>
                <div class="rc-kpi-val" style="color:#0369a1;"><span class="k-inhouse">0</span> <small style="font-size:12px;">Van</small> / <span class="k-3rd">0</span> <small style="font-size:12px;">3rd</small></div>
            </div>
            <div class="rc-kpi-box" style="border-top-color:#16a34a;">
                <div class="rc-kpi-lbl">Active Fleet Trips</div>
                <div class="rc-kpi-val" style="color:#15803d;"><span class="k-trips">0</span> <small style="font-size:12px;color:#b45309;">(<span class="k-dev">0</span> Alerts)</small></div>
            </div>
            <div class="rc-kpi-box" style="border-top-color:#d97706;">
                <div class="rc-kpi-lbl">Fuel Alerts &amp; Fines</div>
                <div class="rc-kpi-val" style="color:#b45309;"><span class="k-fuel">0</span> <small style="font-size:12px;">Fuel</small> / <span class="k-fines">0</span> <small style="font-size:12px;">Fines</small></div>
            </div>
        </div>

        <!-- Main Operations Grid -->
        <div class="rc-main-grid">
            <div class="rc-panel">
                <div class="rc-panel-hdr">
                    <h5 style="margin:0;font-weight:800;">Live 24/7 Roadcall &amp; Helpdesk Queue</h5>
                    <span class="text-muted" style="font-size:11.5px;">Auto-refreshes every 30s</span>
                </div>
                <div class="rc-ticket-feed text-muted text-center" style="padding:24px;">Loading call-centre queue...</div>
            </div>

            <div>
                <div class="rc-panel" style="margin-bottom:14px;">
                    <div class="rc-panel-hdr">
                        <h5 style="margin:0;font-weight:800;">Live Fleet Trips &amp; Route Status</h5>
                        <a href="/desk/fleet-trip-map" style="font-size:12px;font-weight:700;">Open Map &rarr;</a>
                    </div>
                    <div class="rc-trip-feed text-muted text-center" style="padding:16px;">Loading live trips...</div>
                </div>

                <div class="rc-panel">
                    <div class="rc-panel-hdr">
                        <h5 style="margin:0;font-weight:800;">Fuel Security &amp; Fraud Watch</h5>
                        <a href="/desk/fleet-fuel-log" style="font-size:12px;font-weight:700;">Fuel Logs &rarr;</a>
                    </div>
                    <div class="rc-fuel-feed text-muted text-center" style="padding:16px;">Loading fuel security feed...</div>
                </div>
            </div>
        </div>
    `);

    const renderDashboard = () => {
        const statusFilter = page.main.find(".rc-cmd-filter").val();
        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.roadcall_command.roadcall_command.get_command_dashboard_data",
            args: { status_filter: statusFilter },
            callback(r) {
                const res = r.message || {};
                const k = res.kpis || {};
                page.main.find(".k-open").text(k.open_tickets || 0);
                page.main.find(".k-urgent").text(k.urgent_tickets || 0);
                page.main.find(".k-inhouse").text(k.inhouse_active || 0);
                page.main.find(".k-3rd").text(k.third_party_active || 0);
                page.main.find(".k-trips").text(k.active_trips || 0);
                page.main.find(".k-dev").text(k.deviated_trips || 0);
                page.main.find(".k-fuel").text(k.fuel_alerts || 0);
                page.main.find(".k-fines").text(k.open_fines || 0);

                // 1. Render Helpdesk + Roadcall Tickets
                const tickets = res.tickets || [];
                if (!tickets.length) {
                    page.main.find(".rc-ticket-feed").html(`<div class="text-muted text-center" style="padding:24px;">No tickets match filter.</div>`);
                } else {
                    page.main.find(".rc-ticket-feed").html(tickets.map((t) => {
                        const reg = t.registration_number || t.vehicle_unit || "No Vehicle";
                        const cov = t.contract_type || "Ad-Hoc";
                        const isFml = cov.includes("FML");
                        const borderCol = t.priority === "Urgent" ? "#dc2626" : (t.workshop_job_card || t.provider_po ? "#16a34a" : "#d97706");
                        const digits = (t.caller_mobile || "").replace(/\D/g, "");
                        const waDigits = digits.startsWith("0") && digits.length === 10 ? "27" + digits.slice(1) : digits;

                        return `
                            <div class="rc-ticket-card" style="border-left-color:${borderCol};">
                                <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px;">
                                    <div>
                                        <a href="/desk/hd-ticket/${encodeURIComponent(t.name)}" style="font-weight:800;font-size:13.5px;">${frappe.utils.escape_html(t.name)}</a>
                                        <span style="font-weight:800;margin-left:6px;">${frappe.utils.escape_html(reg)}</span>
                                        ${t.vin_number ? `<small class="text-muted">(${frappe.utils.escape_html(t.vin_number)})</small>` : ""}
                                    </div>
                                    <div style="display:flex;gap:5px;align-items:center;">
                                        <span class="badge" style="background:${isFml ? '#dcfce7' : '#e0f2fe'};color:${isFml ? '#166534' : '#075985'};">${frappe.utils.escape_html(cov)}</span>
                                        <span class="badge" style="background:${t.status === 'Closed' || t.status === 'Resolved' ? '#e2e8f0' : '#fee2e2'};color:${t.status === 'Closed' || t.status === 'Resolved' ? '#334155' : '#991b1b'};">${frappe.utils.escape_html(t.status)}</span>
                                    </div>
                                </div>
                                <div style="font-size:12.5px;margin-top:4px;font-weight:600;">
                                    ${frappe.utils.escape_html(t.breakdown_category || "Roadside Call")} &bull; ${frappe.utils.escape_html(t.subject)}
                                </div>
                                <div style="font-size:12px;color:var(--text-muted);margin-top:3px;">
                                    Driver: <b>${frappe.utils.escape_html(t.caller_name || "N/A")}</b> (${frappe.utils.escape_html(t.caller_mobile || "No Mobile")})
                                    ${t.breakdown_location ? ` &bull; Loc: <b>${frappe.utils.escape_html(t.breakdown_location)}</b>` : ""}
                                </div>
                                <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px;flex-wrap:wrap;gap:6px;">
                                    <div style="font-size:12px;">
                                        ${t.workshop_job_card ? `<a href="/desk/workshop-job-card/${encodeURIComponent(t.workshop_job_card)}" class="badge" style="background:#dbeafe;color:#1e40af;text-decoration:none;">Job Card: ${t.workshop_job_card} (${t.job_card_status || ""})</a>` : ""}
                                        ${t.provider_po ? `<a href="/desk/purchase-order/${encodeURIComponent(t.provider_po)}" class="badge" style="background:#fef3c7;color:#92400e;text-decoration:none;">3rd-Party PO: ${t.provider_po} (${frappe.utils.escape_html(t.roadside_provider || "")})</a>` : ""}
                                        ${t.roadside_quotation ? `<a href="/desk/quotation/${encodeURIComponent(t.roadside_quotation)}" class="badge" style="background:${t.quote_approval_status === 'Approved' ? '#dcfce7' : '#fef3c7'};color:${t.quote_approval_status === 'Approved' ? '#166534' : '#92400e'};text-decoration:none;margin-right:4px;">Quote ${t.roadside_quotation}: ${frappe.utils.escape_html(t.quote_approval_status || 'Pending')}</a>` : ""}
                                        ${(!t.workshop_job_card && !t.provider_po) ? `<span class="text-danger" style="font-weight:700;">Awaiting Dispatch</span>` : ""}
                                    </div>
                                    <div style="display:flex;gap:6px;">
                                        ${waDigits ? `<a href="https://wa.me/${waDigits}" target="_blank" class="btn btn-xs btn-success">WhatsApp</a>` : ""}
                                        <a href="/desk/hd-ticket/${encodeURIComponent(t.name)}" class="btn btn-xs btn-default">Manage</a>
                                        <a href="/helpdesk/tickets/${encodeURIComponent(t.name)}" class="btn btn-xs btn-default">Portal</a>
                                    </div>
                                </div>
                            </div>
                        `;
                    }).join(""));
                }

                // 2. Render Active Fleet Trips
                const trips = res.trips || [];
                if (!trips.length) {
                    page.main.find(".rc-trip-feed").html(`<div class="text-muted text-center" style="padding:12px;">No active fleet trips right now.</div>`);
                } else {
                    page.main.find(".rc-trip-feed").html(trips.map((tr) => {
                        const col = tr.trip_status === "Escalated" ? "#dc2626" : (tr.trip_status === "Deviated" ? "#d97706" : "#16a34a");
                        return `
                            <div class="rc-trip-row" style="border-left-color:${col};">
                                <div style="display:flex;justify-content:space-between;align-items:center;">
                                    <a href="/desk/fleet-trip/${encodeURIComponent(tr.name)}" style="font-weight:800;">${frappe.utils.escape_html(tr.registration_number || tr.vehicle_unit)}</a>
                                    <span class="badge" style="background:${col};color:#fff;">${tr.trip_status}</span>
                                </div>
                                <div style="font-size:12px;color:var(--text-muted);margin-top:2px;">
                                    Route: <b>${frappe.utils.escape_html(tr.route || "N/A")}</b> &bull; Offset: <b>${cint(tr.distance_from_route_m)}m</b>
                                    ${tr.convoy_group_id ? ` &bull; ${frappe.utils.escape_html(tr.convoy_group_id)}` : ""}
                                </div>
                            </div>
                        `;
                    }).join(""));
                }

                // 3. Render Fuel Security Alerts
                const fuels = res.fuel_alerts || [];
                if (!fuels.length) {
                    page.main.find(".rc-fuel-feed").html(`<div class="text-success text-center" style="padding:12px;font-weight:600;">No fuel theft or low-level alerts.</div>`);
                } else {
                    page.main.find(".rc-fuel-feed").html(fuels.map((f) => `
                        <div class="rc-trip-row" style="border-left-color:#dc2626;">
                            <div style="display:flex;justify-content:space-between;align-items:center;">
                                <a href="/desk/fleet-fuel-log/${encodeURIComponent(f.name)}" style="font-weight:800;">${frappe.utils.escape_html(f.registration_number || f.vehicle_unit)}</a>
                                <span class="badge" style="background:#fee2e2;color:#991b1b;">${frappe.utils.escape_html(f.fraud_flag)}</span>
                            </div>
                            <div style="font-size:11.5px;color:#b91c1c;margin-top:2px;">${frappe.utils.escape_html(f.fraud_notes || "")}</div>
                        </div>
                    `).join(""));
                }
            }
        });
    };

    page.main.on("change", ".rc-cmd-filter", renderDashboard);
    page.main.on("click", ".rc-cmd-refresh", renderDashboard);
    renderDashboard();

    wrapper._cmdInterval = setInterval(() => {
        if (cur_page && cur_page.page && cur_page.page.wrapper === wrapper) {
            renderDashboard();
        }
    }, 30000);
};
