(function () {
    let lastCheckedVal = "";
    let lastPortalTicketId = "";

    function setInputReactively(inp, val) {
        if (!inp || !val) return;
        const proto = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value");
        if (proto && proto.set) {
            proto.set.call(inp, val);
        } else {
            inp.value = val;
        }
        inp.dispatchEvent(new Event("input", { bubbles: true }));
        inp.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function findDirectFieldInput(exactLabel) {
        const labels = document.querySelectorAll("label, span");
        for (const lbl of labels) {
            if (lbl.children.length > 0) continue;
            if ((lbl.textContent || "").trim() === exactLabel) {
                const wrapper = lbl.parentElement;
                if (wrapper) {
                    const inp = wrapper.querySelector("input:not([type='hidden']):not([type='file']):not([type='checkbox'])");
                    if (inp) return inp;
                }
            }
        }
        return null;
    }

    function readSelectedVehicleText() {
        const labels = document.querySelectorAll("label, span");
        for (const lbl of labels) {
            if (lbl.children.length > 0) continue;
            const t = (lbl.textContent || "").trim();
            if (t.startsWith("Vehicle Unit")) {
                const box = lbl.parentElement;
                if (!box) continue;
                const inp = box.querySelector("input:not([type='hidden'])");
                if (inp && inp.value && inp.value.trim() && inp.value.trim() !== "Select an option") {
                    return inp.value.trim();
                }
                const displays = box.querySelectorAll("button, span, div");
                for (const el of displays) {
                    if (el.children.length > 0) continue;
                    const v = (el.textContent || "").trim();
                    if (!v || v.startsWith("Vehicle Unit") || v === "Select an option" || v === "Type something") continue;
                    return v;
                }
            }
        }
        return "";
    }

    function openHelpdeskQuoteModal(ticketName, existingQtn, existingStatus) {
        document.getElementById("rc-hd-quote-modal")?.remove();
        const modal = document.createElement("div");
        modal.id = "rc-hd-quote-modal";
        modal.style.cssText = "position:fixed;inset:0;background:rgba(15,23,42,0.6);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px;";

        const showForm = () => {
            modal.innerHTML = `
                <div style="background:#fff;border-radius:12px;max-width:460px;width:100%;padding:20px;box-shadow:0 12px 32px rgba(0,0,0,0.25);font-family:inherit;">
                    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
                        <h4 style="margin:0;font-weight:800;font-size:16px;color:#0f172a;">Pre-Dispatch Roadside Estimate (${ticketName})</h4>
                        <button type="button" id="rc-qm-close" style="border:none;background:none;font-size:20px;cursor:pointer;">&times;</button>
                    </div>
                    <div style="margin-bottom:10px;">
                        <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Callout Base Fee (Excl. VAT) *</label>
                        <input type="number" id="rc-qm-callout" value="850" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                    </div>
                    <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
                        <div>
                            <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Est. Tow Distance (km)</label>
                            <input type="number" id="rc-qm-km" value="0" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                        </div>
                        <div>
                            <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Per KM Rate (R)</label>
                            <input type="number" id="rc-qm-rate" value="28" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                        </div>
                    </div>
                    <div style="margin-bottom:10px;">
                        <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Parts / Battery / Tyre Estimate (Excl. VAT)</label>
                        <input type="number" id="rc-qm-parts" value="0" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                    </div>
                    <div style="margin-bottom:14px;">
                        <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Parts / Extra Description</label>
                        <input type="text" id="rc-qm-desc" placeholder="Optional parts description" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                    </div>
                    <div style="display:flex;gap:8px;justify-content:flex-end;">
                        <button type="button" id="rc-qm-cancel" style="padding:8px 14px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;font-weight:700;cursor:pointer;">Cancel</button>
                        <button type="button" id="rc-qm-submit" style="padding:8px 14px;border-radius:6px;border:none;background:#16a34a;color:#fff;font-weight:800;cursor:pointer;">Submit Quote &amp; Open WhatsApp</button>
                    </div>
                </div>
            `;
            modal.querySelector("#rc-qm-close").onclick = () => modal.remove();
            modal.querySelector("#rc-qm-cancel").onclick = () => modal.remove();
            modal.querySelector("#rc-qm-submit").onclick = async () => {
                const btn = modal.querySelector("#rc-qm-submit");
                btn.disabled = true;
                btn.textContent = "Creating Quote...";
                const params = new URLSearchParams({
                    ticket_name: ticketName,
                    callout_fee: modal.querySelector("#rc-qm-callout").value || "0",
                    est_tow_km: modal.querySelector("#rc-qm-km").value || "0",
                    per_km_rate: modal.querySelector("#rc-qm-rate").value || "0",
                    parts_or_extra: modal.querySelector("#rc-qm-parts").value || "0",
                    extra_desc: modal.querySelector("#rc-qm-desc").value || "",
                    force_new: existingQtn ? "1" : "0",
                });
                try {
                    const resp = await fetch(`/api/method/fleet_roadcall.dispatch.create_roadside_predispatch_quote?${params.toString()}`, { credentials: "same-origin" });
                    const data = await resp.json();
                    const res = data.message || {};
                    if (res.wa_url) {
                        window.open(res.wa_url, "_blank");
                        modal.innerHTML = `
                            <div style="background:#fff;border-radius:12px;max-width:440px;width:100%;padding:20px;box-shadow:0 12px 32px rgba(0,0,0,0.25);">
                                <h4 style="margin:0 0 8px 0;font-weight:800;color:#166534;">Quote ${res.quotation} Created!</h4>
                                <p style="font-size:13px;color:#334155;">Total: <b>R ${Number(res.grand_total || 0).toFixed(2)} (Incl. VAT)</b></p>
                                <div style="display:flex;gap:8px;margin-top:12px;">
                                    <a href="${res.wa_url}" target="_blank" style="background:#16a34a;color:#fff;padding:8px 14px;border-radius:6px;font-weight:700;text-decoration:none;">Open WhatsApp &rarr;</a>
                                    <button type="button" id="rc-qm-done" style="padding:8px 14px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;font-weight:700;cursor:pointer;">Close</button>
                                </div>
                            </div>
                        `;
                        modal.querySelector("#rc-qm-done").onclick = () => { modal.remove(); lastPortalTicketId = ""; };
                    } else if (data._server_messages) {
                        alert(JSON.parse(JSON.parse(data._server_messages)[0]).message);
                        modal.remove();
                    }
                } catch (e) {
                    alert("Error creating quote.");
                    modal.remove();
                }
            };
        };

        if (existingQtn) {
            modal.innerHTML = `
                <div style="background:#fff;border-radius:12px;max-width:440px;width:100%;padding:20px;box-shadow:0 12px 32px rgba(0,0,0,0.25);font-family:inherit;">
                    <h4 style="margin:0 0 8px 0;font-weight:800;color:#0f172a;">Pre-Dispatch Quote Already Exists</h4>
                    <p style="font-size:13px;color:#334155;">Quotation <b>${existingQtn}</b> (Status: <b>${existingStatus || "Pending"}</b>) is already linked to this ticket.</p>
                    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;">
                        <button type="button" id="rc-qm-resend" style="background:#16a34a;color:#fff;border:none;padding:8px 14px;border-radius:6px;font-weight:700;cursor:pointer;">Resend Existing Quote (WhatsApp)</button>
                        <button type="button" id="rc-qm-revise" style="background:#f59e0b;color:#fff;border:none;padding:8px 14px;border-radius:6px;font-weight:700;cursor:pointer;">Create Revised New Quote</button>
                        <button type="button" id="rc-qm-cancel2" style="background:#f1f5f9;color:#334155;border:1px solid #cbd5e1;padding:8px 12px;border-radius:6px;font-weight:700;cursor:pointer;">Close</button>
                    </div>
                </div>
            `;
            modal.querySelector("#rc-qm-cancel2").onclick = () => modal.remove();
            modal.querySelector("#rc-qm-revise").onclick = () => showForm();
            modal.querySelector("#rc-qm-resend").onclick = async () => {
                const resp = await fetch(`/api/method/fleet_roadcall.dispatch.resend_roadside_predispatch_quote?ticket_name=${encodeURIComponent(ticketName)}`, { credentials: "same-origin" });
                const data = await resp.json();
                const res = data.message || {};
                if (res.wa_url) window.open(res.wa_url, "_blank");
                modal.remove();
            };
        } else {
            showForm();
        }

        document.body.appendChild(modal);
    }


    function openHelpdeskRescueTripModal(ticketName, defaultVeh, existingTrip) {
        if (existingTrip) {
            window.open(`/desk/fleet-trip/${encodeURIComponent(existingTrip)}`, "_blank");
            return;
        }
        document.getElementById("rc-hd-trip-modal")?.remove();
        const modal = document.createElement("div");
        modal.id = "rc-hd-trip-modal";
        modal.style.cssText = "position:fixed;inset:0;background:rgba(15,23,42,0.6);z-index:9999;display:flex;align-items:center;justify-content:center;padding:16px;";
        modal.innerHTML = `
            <div style="background:#fff;border-radius:12px;max-width:440px;width:100%;padding:20px;box-shadow:0 12px 32px rgba(0,0,0,0.25);font-family:inherit;">
                <h4 style="margin:0 0 10px 0;font-weight:800;color:#0f172a;">Plan Rescue Trip from Depot (${ticketName})</h4>
                <div style="margin-bottom:12px;">
                    <label style="font-size:12px;font-weight:700;display:block;margin-bottom:4px;">Service Van / Rescue Vehicle Unit *</label>
                    <input type="text" id="rc-tm-veh" value="${defaultVeh || ""}" placeholder="Enter Rescue Van Reg / ID" style="width:100%;height:38px;border:1px solid #cbd5e1;border-radius:6px;padding:6px 10px;">
                </div>
                <div style="display:flex;gap:8px;justify-content:flex-end;">
                    <button type="button" id="rc-tm-cancel" style="padding:8px 14px;border-radius:6px;border:1px solid #cbd5e1;background:#f8fafc;font-weight:700;cursor:pointer;">Cancel</button>
                    <button type="button" id="rc-tm-submit" style="padding:8px 14px;border-radius:6px;border:none;background:#16a34a;color:#fff;font-weight:800;cursor:pointer;">Create Trip &amp; Open Route</button>
                </div>
            </div>
        `;
        modal.querySelector("#rc-tm-cancel").onclick = () => modal.remove();
        modal.querySelector("#rc-tm-submit").onclick = async () => {
            const veh = (modal.querySelector("#rc-tm-veh").value || "").trim();
            if (!veh) { alert("Please enter the Service Van / Rescue Vehicle Unit."); return; }
            const btn = modal.querySelector("#rc-tm-submit");
            btn.disabled = true;
            btn.textContent = "Planning Trip...";
            const params = new URLSearchParams({ ticket_name: ticketName, rescue_vehicle_unit: veh });
            const resp = await fetch(`/api/method/fleet_roadcall.dispatch.plan_rescue_trip_from_ticket?${params.toString()}`, { credentials: "same-origin" });
            const data = await resp.json();
            const res = data.message || {};
            if (res.trip) {
                modal.remove();
                lastPortalTicketId = "";
                if (res.nav_url) window.open(res.nav_url, "_blank");
            } else {
                alert("Unable to create trip. Please verify Vehicle Unit ID.");
                modal.remove();
            }
        };
        document.body.appendChild(modal);
    }

    function renderHelpdeskTopPinnedCard(info, ticketDoc) {
        let existing = document.getElementById("rc-helpdesk-pinned-vehicle");
        if (!info || !info.vehicle_unit) {
            if (existing) existing.remove();
            return;
        }

        const cov = info.contract_type || "Ad-Hoc / Spot Rate";
        const isFml = cov.includes("FML");
        const badgeBg = isFml ? "#dcfce7" : "#e0f2fe";
        const badgeFg = isFml ? "#166534" : "#075985";
        const digits = (info.caller_mobile || "").replace(/\D/g, "");
        const waDigits = digits.startsWith("0") && digits.length === 10 ? "27" + digits.slice(1) : digits;
        const waHref = waDigits ? ("https://wa.me" + "/" + waDigits) : "";

        const ticketName = ticketDoc?.name || "";
        const qtnName = ticketDoc?.roadside_quotation || "";
        const qtnStatus = ticketDoc?.quote_approval_status || "";
        const distKm = ticketDoc?.distance_from_depot_km;
        const etaMins = ticketDoc?.estimated_travel_mins;
        const bLat = ticketDoc?.breakdown_latitude;
        const bLng = ticketDoc?.breakdown_longitude;
        const pinUrl = (bLat && bLng) ? ("https://google.com" + "/maps?q=" + bLat + "," + bLng) : "";
        const gpsBadgeHtml = (bLat && bLng)
            ? `<span style="font-size:11.5px;background:#0284c7;color:#fff;padding:2px 9px;border-radius:999px;font-weight:800;">GPS: ${distKm || 0} km (~${etaMins || 0}m)</span>`
            : "";

        const actionBarHtml = ticketName ? `
            <div style="width:100%;border-top:1px solid #334155;padding-top:10px;margin-top:4px;display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;">
                <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
                    <button type="button" id="rc-hd-btn-quote" style="background:#f59e0b;color:#0f172a;border:none;padding:6px 12px;border-radius:6px;font-size:12px;font-weight:800;cursor:pointer;">
                        ${qtnName ? `Pre-Dispatch Quote (${qtnName}: ${qtnStatus || "Pending"})` : "Send Pre-Dispatch Quote (WhatsApp)"}
                    </button>
                    ${(bLat && bLng) ? `<button type="button" id="rc-hd-btn-trip" style="background:${qtnStatus === 'Approved' ? '#16a34a' : '#0284c7'};color:#fff;border:none;padding:6px 12px;border-radius:6px;font-size:12px;font-weight:800;cursor:pointer;">${ticketDoc?.rescue_fleet_trip ? ("Rescue Trip: " + ticketDoc.rescue_fleet_trip) : ("Plan Rescue Trip (" + (distKm || 0) + " km)")}</button>` : ""}
                    <a href="/desk/hd-ticket/${encodeURIComponent(ticketName)}" style="background:#334155;color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;font-weight:700;text-decoration:none;">
                        Full Dispatch &rarr;
                    </a>
                </div>
                ${pinUrl ? `<a href="${pinUrl}" target="_blank" style="color:#38bdf8;font-size:12px;font-weight:700;text-decoration:none;margin-right:10px;">View GPS Pin &rarr;</a>` : ""}${qtnName ? `<a href="/desk/quotation/${encodeURIComponent(qtnName)}" style="color:#38bdf8;font-size:12px;font-weight:700;text-decoration:none;">View ${qtnName}</a>` : ""}
            </div>
        ` : "";

        const html = `
            <div style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);color:#f8fafc;border-radius:10px;padding:12px 16px;margin:8px 16px 10px 16px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;box-shadow:0 4px 12px rgba(15,23,42,0.16);font-family:inherit;">
                <div>
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                        <span style="font-size:15px;font-weight:800;color:#38bdf8;">${info.registration_number}</span>
                        <span style="font-size:11.5px;background:#334155;color:#e2e8f0;padding:2px 8px;border-radius:6px;font-weight:700;">VIN: ${info.vin_number}</span>
                        <span style="font-size:11.5px;background:${badgeBg};color:${badgeFg};padding:2px 9px;border-radius:999px;font-weight:800;">${cov}</span> ${gpsBadgeHtml}
                        ${(info.open_ticket && info.open_ticket.name && window.location.pathname.endsWith("/new")) ? `<a href="/helpdesk/tickets/${encodeURIComponent(info.open_ticket.name)}" style="font-size:11.5px;background:#dc2626;color:#fff;padding:2px 9px;border-radius:999px;font-weight:800;text-decoration:none;">OPEN TICKET EXISTS: ${info.open_ticket.name} &rarr;</a>` : ""}
                    </div>
                    <div style="font-size:12px;color:#cbd5e1;margin-top:4px;">
                        <b>${info.make_model || "Vehicle"}</b>
                        ${info.odometer ? ` &bull; Odometer: <b>${Number(info.odometer).toLocaleString()} km</b>` : ""}
                        ${info.customer_name ? ` &bull; Client: <b>${info.customer_name}</b>` : ""}
                    </div>
                </div>
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
                    <div style="text-align:right;">
                        <div style="font-size:10.5px;text-transform:uppercase;color:#94a3b8;font-weight:700;">Primary Driver</div>
                        <div style="font-size:13px;font-weight:800;color:#fff;">${info.caller_name || "Unassigned"}</div>
                        <div style="font-size:12px;color:#38bdf8;">${info.caller_mobile || "No Mobile"}</div>
                    </div>
                    ${digits ? `<a href="tel:${digits}" style="background:#334155;color:#fff;padding:5px 10px;border-radius:6px;font-size:12px;font-weight:700;text-decoration:none;">Call</a>` : ""}
                    ${waHref ? `<a href="${waHref}" target="_blank" style="background:#16a34a;color:#fff;padding:5px 10px;border-radius:6px;font-size:12px;font-weight:700;text-decoration:none;">WhatsApp</a>` : ""}
                </div>
                ${actionBarHtml}
            </div>
        `;

        if (!existing) {
            existing = document.createElement("div");
            existing.id = "rc-helpdesk-pinned-vehicle";
            const appRoot = document.getElementById("app") || document.body;
            appRoot.prepend(existing);
        }
        existing.innerHTML = html;

        const tBtn = document.getElementById("rc-hd-btn-trip");
        if (tBtn && ticketName) {
            tBtn.onclick = () => openHelpdeskRescueTripModal(ticketName, info.vehicle_unit, ticketDoc?.rescue_fleet_trip);
        }
        const qBtn = document.getElementById("rc-hd-btn-quote");
        if (qBtn && ticketName) {
            qBtn.onclick = () => openHelpdeskQuoteModal(ticketName, qtnName, qtnStatus);
        }
    }

    function pollHelpdeskPortal() {
        const path = window.location.pathname;
        if (!path.includes("/helpdesk")) {
            document.getElementById("rc-helpdesk-pinned-vehicle")?.remove();
            return;
        }

        const match = path.match(/\/helpdesk\/tickets\/([^\/]+)$/);
        if (match && match[1] !== "new") {
            const tid = decodeURIComponent(match[1]);
            if (tid !== lastPortalTicketId) {
                lastPortalTicketId = tid;
                fetch(`/api/resource/HD Ticket/${encodeURIComponent(tid)}`, { credentials: "same-origin" })
                    .then((r) => r.json())
                    .then((res) => {
                        const doc = res?.data;
                        if (doc && doc.vehicle_unit) {
                            fetch(`/api/method/fleet_roadcall.dispatch.get_vehicle_caller_info?vehicle_unit=${encodeURIComponent(doc.vehicle_unit)}`, { credentials: "same-origin" })
                                .then((r2) => r2.json())
                                .then((res2) => renderHelpdeskTopPinnedCard(res2?.message || {}, doc));
                        } else {
                            renderHelpdeskTopPinnedCard(null, null);
                        }
                    })
                    .catch(() => {});
            }
            return;
        }

        if (path.endsWith("/new")) {
            lastPortalTicketId = "";
            const raw = readSelectedVehicleText();
            if (!raw) {
                if (lastCheckedVal) {
                    lastCheckedVal = "";
                    renderHelpdeskTopPinnedCard(null, null);
                }
                return;
            }
            if (raw === lastCheckedVal) return;
            lastCheckedVal = raw;

            fetch(`/api/method/fleet_roadcall.dispatch.get_vehicle_caller_info?vehicle_unit=${encodeURIComponent(raw)}`, {
                credentials: "same-origin"
            })
                .then((r) => r.json())
                .then((res) => {
                    const info = (res && res.message) || {};
                    if (!info.vehicle_unit) return;

                    renderHelpdeskTopPinnedCard(info, null);

                    const nameInp = findDirectFieldInput("Caller / Driver Name");
                    const mobInp = findDirectFieldInput("Caller / Driver Mobile");
                    if (info.caller_name && nameInp) setInputReactively(nameInp, info.caller_name);
                    if (info.caller_mobile && mobInp) setInputReactively(mobInp, info.caller_mobile);
                })
                .catch(() => {});
        } else {
            lastPortalTicketId = "";
            renderHelpdeskTopPinnedCard(null, null);
        }
    }

    document.addEventListener("click", () => setTimeout(pollHelpdeskPortal, 180), true);
    setInterval(pollHelpdeskPortal, 700);
})();
