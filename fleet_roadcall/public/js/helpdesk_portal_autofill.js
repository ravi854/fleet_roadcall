(function () {
    let lastCheckedVal = "";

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

    function renderHelpdeskTopPinnedCard(info) {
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

        const html = `
            <div style="background:linear-gradient(135deg,#0f172a 0%,#1e293b 100%);color:#f8fafc;border-radius:10px;padding:12px 16px;margin:10px 16px 12px 16px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;box-shadow:0 4px 12px rgba(15,23,42,0.16);font-family:inherit;z-index:20;position:relative;">
                <div>
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                        <span style="font-size:15px;font-weight:800;color:#38bdf8;">${info.registration_number}</span>
                        <span style="font-size:11.5px;background:#334155;color:#e2e8f0;padding:2px 8px;border-radius:6px;font-weight:700;">VIN: ${info.vin_number}</span>
                        <span style="font-size:11.5px;background:${badgeBg};color:${badgeFg};padding:2px 9px;border-radius:999px;font-weight:800;">${cov}</span>${(info.open_ticket && info.open_ticket.name && window.location.pathname.endsWith("/new")) ? `<a href="/helpdesk/tickets/${encodeURIComponent(info.open_ticket.name)}" style="font-size:11.5px;background:#dc2626;color:#fff;padding:2px 9px;border-radius:999px;font-weight:800;text-decoration:none;">OPEN TICKET EXISTS: ${info.open_ticket.name} &rarr;</a>` : ""}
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
                    ${waDigits ? `<a href="https://wa.me/${waDigits}" target="_blank" style="background:#16a34a;color:#fff;padding:5px 10px;border-radius:6px;font-size:12px;font-weight:700;text-decoration:none;">WhatsApp</a>` : ""}
                </div>
            </div>
        `;

        if (!existing) {
            existing = document.createElement("div");
            existing.id = "rc-helpdesk-pinned-vehicle";
            const host = document.querySelector("main") || document.querySelector(".overflow-y-auto") || document.body;
            host.prepend(existing);
        }
        existing.innerHTML = html;
    }

    function pollHelpdeskVehicle() {
        if (!window.location.pathname.includes("/helpdesk")) return;

        const raw = readSelectedVehicleText();
        if (!raw) {
            if (lastCheckedVal) {
                lastCheckedVal = "";
                renderHelpdeskTopPinnedCard(null);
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

                renderHelpdeskTopPinnedCard(info);

                const nameInp = findDirectFieldInput("Caller / Driver Name");
                const mobInp = findDirectFieldInput("Caller / Driver Mobile");
                if (info.caller_name && nameInp) setInputReactively(nameInp, info.caller_name);
                if (info.caller_mobile && mobInp) setInputReactively(mobInp, info.caller_mobile);
            })
            .catch(() => {});
    }

    document.addEventListener("click", () => setTimeout(pollHelpdeskVehicle, 180), true);
    setInterval(pollHelpdeskVehicle, 700);
})();
