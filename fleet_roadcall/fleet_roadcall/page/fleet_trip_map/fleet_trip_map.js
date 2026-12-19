frappe.pages["fleet-trip-map"].on_page_load = function (wrapper) {
    let page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("Live Fleet GPS & Convoy Control Map"),
        single_column: true
    });

    page.main.html(`
        <style>
            .ftm-toolbar { display:flex; gap:10px; flex-wrap:wrap; align-items:center; justify-content:space-between; background:var(--fg-color,#fff); padding:10px 14px; border:1px solid var(--border-color,#cbd5e1); border-radius:8px; margin-bottom:12px; }
            .ftm-kpi-row { display:flex; gap:8px; flex-wrap:wrap; }
            .ftm-pill { padding:4px 10px; border-radius:999px; font-size:12px; font-weight:700; }
            .ftm-grid { display:grid; grid-template-columns: 360px 1fr; gap:12px; height:calc(100vh - 210px); min-height:540px; }
            @media (max-width: 992px) { .ftm-grid { grid-template-columns: 1fr; height:auto; } #ftm-map { height:460px !important; } }
            .ftm-sidebar { background:var(--fg-color,#fff); border:1px solid var(--border-color,#cbd5e1); border-radius:8px; overflow-y:auto; padding:10px; }
            .ftm-card { border:1px solid var(--border-color,#e2e8f0); border-left:4px solid #0284c7; border-radius:7px; padding:10px; margin-bottom:9px; cursor:pointer; transition:all .15s; }
            .ftm-card:hover { box-shadow:0 4px 12px rgba(15,23,42,0.08); transform:translateY(-1px); }
            #ftm-map { width:100%; height:100%; border-radius:8px; border:1px solid var(--border-color,#cbd5e1); z-index:1; }
        </style>
        <div class="ftm-toolbar">
            <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                <select class="form-control input-sm ftm-status-filter" style="width:165px;font-weight:600;">
                    <option value="Active">All Active Trips</option>
                    <option value="Alerts Only">Deviated / Escalated Only</option>
                    <option value="All">All Trips (Incl. Completed)</option>
                </select>
                <select class="form-control input-sm ftm-convoy-filter" style="width:210px;font-weight:600;">
                    <option value="">All Convoys &amp; Solo Vehicles</option>
                </select>
                <button class="btn btn-sm btn-default ftm-btn-group-convoy">Group Same-Direction Convoys</button>
                <button class="btn btn-sm btn-primary ftm-btn-refresh">Refresh Map</button>
            </div>
            <div class="ftm-kpi-row">
                <span class="ftm-pill" style="background:#dcfce7;color:#166534;">En Route: <b class="kpi-enroute">0</b></span>
                <span class="ftm-pill" style="background:#fef3c7;color:#92400e;">Deviated: <b class="kpi-deviated">0</b></span>
                <span class="ftm-pill" style="background:#fee2e2;color:#991b1b;">Escalated: <b class="kpi-escalated">0</b></span>
                <span class="ftm-pill" style="background:#e0f2fe;color:#075985;">Convoys: <b class="kpi-convoys">0</b></span>
            </div>
        </div>
        <div class="ftm-grid">
            <div class="ftm-sidebar"><div class="ftm-trip-list text-muted text-center" style="padding:24px;">Loading live fleet telemetry...</div></div>
            <div id="ftm-map"></div>
        </div>
    `);

    let map = null;
    let layerGroup = null;
    let markersByTrip = {};

    const statusColor = (st) => {
        if (st === "Escalated") return "#dc2626";
        if (st === "Deviated") return "#d97706";
        if (st === "En Route") return "#16a34a";
        if (st === "Completed") return "#64748b";
        return "#0284c7";
    };

    const ensureLeaflet = (cb) => {
        if (window.L) return cb();
        if (!document.getElementById("leaflet-css")) {
            let link = document.createElement("link");
            link.id = "leaflet-css";
            link.rel = "stylesheet";
            link.href = "https://unpkg.com";
            document.head.appendChild(link);
        }
        let script = document.createElement("script");
        script.src = "https://unpkg.com";
        script.onload = cb;
        document.head.appendChild(script);
    };

    const initMap = () => {
        if (map) return;
        // Centered on Roodepoort / Johannesburg by default
        map = L.map("ftm-map").setView([-26.1355, 27.8482], 11);
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19,
            attribution: "&copy; OpenStreetMap contributors"
        }).addTo(map);
        layerGroup = L.layerGroup().addTo(map);
    };

    const renderData = () => {
        const statusFilter = page.main.find(".ftm-status-filter").val();
        const selectedConvoy = page.main.find(".ftm-convoy-filter").val();

        frappe.call({
            method: "fleet_roadcall.fleet_roadcall.page.fleet_trip_map.fleet_trip_map.get_live_fleet_map_data",
            args: { status_filter: statusFilter },
            callback(r) {
                const res = r.message || {};
                const allTrips = res.trips || [];
                const routes = res.routes || {};
                const convoys = res.convoys || [];

                // Refresh convoy dropdown options while keeping selection
                let $cSel = page.main.find(".ftm-convoy-filter");
                $cSel.html(`<option value="">All Convoys &amp; Solo Vehicles</option>` + convoys.map((c) => `<option value="${frappe.utils.escape_html(c)}" ${c === selectedConvoy ? "selected" : ""}>${frappe.utils.escape_html(c)}</option>`).join(""));

                const trips = selectedConvoy ? allTrips.filter((t) => t.convoy_group_id === selectedConvoy) : allTrips;

                page.main.find(".kpi-enroute").text(trips.filter((t) => t.trip_status === "En Route").length);
                page.main.find(".kpi-deviated").text(trips.filter((t) => t.trip_status === "Deviated").length);
                page.main.find(".kpi-escalated").text(trips.filter((t) => t.trip_status === "Escalated").length);
                page.main.find(".kpi-convoys").text(convoys.length);

                layerGroup.clearLayers();
                markersByTrip = {};
                let bounds = [];

                // 1. Draw assigned route polylines & waypoint pins
                const drawnRoutes = new Set();
                trips.forEach((t) => {
                    if (!t.route || drawnRoutes.has(t.route) || !routes[t.route]) return;
                    drawnRoutes.add(t.route);
                    let wps = routes[t.route];
                    let latlngs = wps.map((w) => [w.lat, w.lng]);
                    if (latlngs.length >= 2) {
                        L.polyline(latlngs, { color: "#2563eb", weight: 4, opacity: 0.65, dashArray: "8, 6" })
                            .bindPopup(`<b>Route: ${frappe.utils.escape_html(t.route)}</b>`)
                            .addTo(layerGroup);
                    }
                    wps.forEach((w) => {
                        bounds.push([w.lat, w.lng]);
                        L.circleMarker([w.lat, w.lng], { radius: 5, color: "#1e3a8a", fillColor: "#3b82f6", fillOpacity: 0.9 })
                            .bindTooltip(`Stop #${w.idx}: ${w.stop_name}`)
                            .addTo(layerGroup);
                    });
                });

                // 2. Plot live vehicle markers & build sidebar list
                if (!trips.length) {
                    page.main.find(".ftm-trip-list").html(`<div class="text-muted text-center" style="padding:24px;">No trips match current filter.</div>`);
                    return;
                }

                let cardsHtml = trips.map((t) => {
                    let col = statusColor(t.trip_status);
                    let reg = t.registration_number || t.vehicle_unit;
                    let hasGps = flt(t.current_lat) !== 0 && flt(t.current_lng) !== 0;

                    if (hasGps) {
                        let latlng = [flt(t.current_lat), flt(t.current_lng)];
                        bounds.push(latlng);
                        let icon = L.divIcon({
                            className: "ftm-veh-pin",
                            html: `<div style="background:${col};color:#fff;padding:3px 7px;border-radius:12px;font-size:11px;font-weight:800;white-space:nowrap;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${frappe.utils.escape_html(reg)}</div>`,
                            iconSize: [80, 24],
                            iconAnchor: [40, 12]
                        });
                        let m = L.marker(latlng, { icon: icon }).bindPopup(`
                            <div style="font-size:12.5px;line-height:1.45;">
                                <b>${frappe.utils.escape_html(reg)}</b> (${frappe.utils.escape_html(t.name)})<br>
                                Status: <b style="color:${col};">${t.trip_status}</b><br>
                                Driver: ${frappe.utils.escape_html(t.driver_name || "Unassigned")}<br>
                                Route: ${frappe.utils.escape_html(t.route || "N/A")}<br>
                                ${t.convoy_group_id ? `Convoy: <b>${frappe.utils.escape_html(t.convoy_group_id)}</b><br>` : ""}
                                Speed: <b>${flt(t.current_speed_kmh)} km/h</b> | Offset: <b>${cint(t.distance_from_route_m)}m</b><br>
                                <a href="/desk/fleet-trip/${encodeURIComponent(t.name)}" style="font-weight:700;">Open Trip &rarr;</a>
                            </div>
                        `).addTo(layerGroup);
                        markersByTrip[t.name] = m;
                    }

                    return `
                        <div class="ftm-card" data-trip="${frappe.utils.escape_html(t.name)}" style="border-left-color:${col};">
                            <div style="display:flex;justify-content:space-between;align-items:center;">
                                <span style="font-weight:800;font-size:13.5px;">${frappe.utils.escape_html(reg)}</span>
                                <span class="badge" style="background:${col};color:#fff;">${t.trip_status}</span>
                            </div>
                            <div style="font-size:12px;color:var(--text-muted);margin-top:2px;">
                                ${frappe.utils.escape_html(t.name)} &bull; ${frappe.utils.escape_html(t.driver_name || "No Driver")}
                            </div>
                            <div style="font-size:12px;margin-top:4px;">
                                <b>Route:</b> ${frappe.utils.escape_html(t.route || "N/A")}
                            </div>
                            ${t.convoy_group_id ? `<div style="font-size:11.5px;color:#0369a1;font-weight:700;margin-top:2px;">🚚 ${frappe.utils.escape_html(t.convoy_group_id)}</div>` : ""}
                            <div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;font-size:11.5px;color:#475569;">
                                <span>${hasGps ? `Speed: ${flt(t.current_speed_kmh)} km/h | Offset: ${cint(t.distance_from_route_m)}m` : "Awaiting first GPS ping"}</span>
                                <a href="/desk/fleet-trip/${encodeURIComponent(t.name)}" onclick="event.stopPropagation();">Open</a>
                            </div>
                        </div>
                    `;
                }).join("");

                page.main.find(".ftm-trip-list").html(cardsHtml);
                if (bounds.length && !wrapper._initialFitDone) {
                    map.fitBounds(bounds, { padding: [35, 35], maxZoom: 14 });
                    wrapper._initialFitDone = true;
                }
            }
        });
    };

    ensureLeaflet(() => {
        initMap();
        renderData();
        wrapper._pollInterval = setInterval(() => {
            if (cur_page && cur_page.page && cur_page.page.wrapper === wrapper) {
                renderData();
            }
        }, 15000);
    });

    page.main.on("change", ".ftm-status-filter, .ftm-convoy-filter", () => {
        wrapper._initialFitDone = false;
        renderData();
    });
    page.main.on("click", ".ftm-btn-refresh", renderData);
    page.main.on("click", ".ftm-btn-group-convoy", () => {
        frappe.call({
            method: "fleet_roadcall.trip_tracking.group_same_direction_convoys",
            callback(r) {
                if (r.message) {
                    frappe.show_alert({ message: __("Grouped {0} trip(s) into {1} convoy(s)", [r.message.grouped_trips, r.message.convoys_created]), indicator: "blue" });
                    renderData();
                }
            }
        });
    });
    page.main.on("click", ".ftm-card", function () {
        let tname = $(this).data("trip");
        let m = markersByTrip[tname];
        if (m && map) {
            map.flyTo(m.getLatLng(), 14);
            m.openPopup();
        } else {
            frappe.show_alert({ message: __("No GPS coordinates received for {0} yet.", [tname]), indicator: "orange" });
        }
    });
};
