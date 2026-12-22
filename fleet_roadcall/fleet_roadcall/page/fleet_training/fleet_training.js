frappe.pages["fleet-training"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: "Fleet, Managed Maintenance & Roadcall Training Guide",
        single_column: true,
    });

    page.set_primary_action(__("Print / Save PDF"), () => window.print());
    page.add_inner_button(__("Open Roadcall Command"), () => frappe.set_route("roadcall-command"));

    const $body = $(wrapper).find(".layout-main-section");
    $body.html(`
        <style>
            .ftrg-wrap { max-width: 1120px; margin: 0 auto; padding: 12px 4px 36px; font-family: system-ui, -apple-system, sans-serif; }
            .ftrg-hero { background: linear-gradient(135deg, #091326, #0369a1); color: #fff; padding: 22px 26px; border-radius: 12px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }
            .ftrg-search { width: 320px; max-width: 100%; height: 40px; border-radius: 8px; border: none; padding: 0 14px; font-size: 14px; color: #0f172a; }
            .ftrg-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
            .ftrg-tab { padding: 8px 15px; border-radius: 8px; border: 1px solid #cbd5e1; background: #fff; font-weight: 700; font-size: 13px; cursor: pointer; color: #0f172a; }
            .ftrg-tab.active { background: #0284c7; color: #fff; border-color: #0284c7; }
            .ftrg-card { background: #fff; border: 1px solid #cbd5e1; border-top: 4px solid #0284c7; border-radius: 10px; padding: 18px 20px; margin-bottom: 14px; box-shadow: 0 2px 8px rgba(15,23,42,0.04); }
            .ftrg-card h3 { margin: 0 0 8px 0; font-size: 16px; font-weight: 800; color: #0f172a; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
            .ftrg-role { font-size: 11px; background: #f0f9ff; color: #0369a1; border: 1px solid #bae6fd; padding: 2px 9px; border-radius: 999px; font-weight: 800; text-transform: uppercase; }
            .ftrg-steps { margin: 8px 0 12px 20px; color: #334155; font-size: 13.5px; line-height: 1.65; }
            .ftrg-steps li { margin-bottom: 5px; }
            .ftrg-links { display: flex; gap: 8px; flex-wrap: wrap; }
            .ftrg-link-btn { background: #f8fafc; border: 1px solid #cbd5e1; color: #0f172a; padding: 6px 12px; border-radius: 6px; font-size: 12.5px; font-weight: 700; text-decoration: none; }
            .ftrg-link-btn:hover { background: #0284c7; color: #fff; border-color: #0284c7; }
        </style>
        <div class="ftrg-wrap">
            <div class="ftrg-hero">
                <div>
                    <div style="font-size:11px;text-transform:uppercase;color:#7dd3fc;font-weight:700;letter-spacing:0.6px;">24/7 Operations &amp; Fleet SOPs</div>
                    <h2 style="margin:4px 0;font-size:21px;font-weight:900;color:#fff;">Fleet, Managed Maintenance &amp; Roadcall Training Hub</h2>
                    <div style="font-size:13px;color:#e0f2fe;">Step-by-step operational guides for Dispatchers, Fleet Controllers, Drivers &amp; Managers.</div>
                </div>
                <input type="text" id="fl-trg-search" class="ftrg-search" placeholder="Search SOPs (e.g. SOS, VMRS, DVIR, GPS, fuel)...">
            </div>

            <div class="ftrg-tabs">
                <button type="button" class="ftrg-tab active" data-role="all">All Roles</button>
                <button type="button" class="ftrg-tab" data-role="dispatch">24/7 Roadcall Dispatch</button>
                <button type="button" class="ftrg-tab" data-role="fleet">Fleet &amp; Maintenance</button>
                <button type="button" class="ftrg-tab" data-role="driver">Drivers (Mobile App)</button>
                <button type="button" class="ftrg-tab" data-role="admin">Admin &amp; Integrations</button>
            </div>

            <div id="fl-trg-list">
                <div class="ftrg-card" data-role="dispatch">
                    <h3><span>1. Handling Breakdown Calls &amp; Mobile SOS GPS Tickets</span><span class="ftrg-role">24/7 Roadcall Dispatch</span></h3>
                    <ol class="ftrg-steps">
                        <li>Monitor incoming tickets in the <b>24/7 Roadcall Command Center</b> or <b>Helpdesk Portal</b>.</li>
                        <li>Select or verify the <b>Vehicle Unit</b> — the top pinned banner automatically displays <b>Contract Coverage (FML / Standard / Ad-Hoc)</b>, <b>Primary Driver</b>, and <b>GPS Distance &amp; ETA from Depot</b>.</li>
                        <li>For non-FML / billable breakdowns, click <b>Send Pre-Dispatch Quote (WhatsApp)</b> to get customer approval before dispatching.</li>
                    </ol>
                    <div class="ftrg-links">
                        <a href="/desk/roadcall-command" class="ftrg-link-btn">24/7 Command Center &rarr;</a>
                        <a href="/helpdesk" class="ftrg-link-btn">Helpdesk Portal &rarr;</a>
                    </div>
                </div>

                <div class="ftrg-card" data-role="dispatch">
                    <h3><span>2. Dispatching In-House Vans, Rescue Trips &amp; 3rd-Party Tow Partners</span><span class="ftrg-role">24/7 Roadcall Dispatch</span></h3>
                    <ol class="ftrg-steps">
                        <li><b>In-House Service Van:</b> Click <b>Roadside Dispatch &rarr; Dispatch In-House</b> to create a Workshop Job Card, then click <b>Plan Rescue Trip (GPS Route)</b> to create a live trip and open Google Maps turn-by-turn directions.</li>
                        <li><b>3rd-Party Partner:</b> Click <b>Roadside Dispatch &rarr; Dispatch 3rd-Party Provider</b>, pick the approved <b>Roadside Provider</b>, and send the auto-created Purchase Order slip via WhatsApp.</li>
                        <li><b>Outside Workshop Quotes &amp; Photos:</b> Click <b>Send Merchant Quote Portal Link</b> so the vendor uploads itemized VMRS lines and worn-part photos online.</li>
                    </ol>
                    <div class="ftrg-links">
                        <a href="/desk/hd-ticket" class="ftrg-link-btn">Roadcall Tickets &rarr;</a>
                        <a href="/desk/roadside-provider" class="ftrg-link-btn">Roadside Providers &rarr;</a>
                        <a href="/desk/fleet-trip-map" class="ftrg-link-btn">Live Fleet GPS Map &rarr;</a>
                    </div>
                </div>

                <div class="ftrg-card" data-role="fleet">
                    <h3><span>3. Managed Maintenance Forecast, VMRS Vetting &amp; Spend Control</span><span class="ftrg-role">Fleet &amp; Maintenance</span></h3>
                    <ol class="ftrg-steps">
                        <li>Open <b>Managed Maintenance and Service Forecast</b> daily at 08:00 to view vehicles sorted by <b>OVERDUE &rarr; Due Soon &rarr; OK</b>.</li>
                        <li>Click <b>Actions &rarr; Schedule Preventive Service (Job Card)</b> on any due <b>Vehicle Unit</b> to pre-book a workshop bay before a breakdown occurs.</li>
                        <li>Review <b>Spend-Control &amp; Vetting</b> alerts (OEM warranty, repeat-part lookback window, and VMRS overcharges) and use <b>Actions &rarr; Manager Approve Spend Override</b> when authorized.</li>
                    </ol>
                    <div class="ftrg-links">
                        <a href="/desk/query-report/Managed Maintenance and Service Forecast" class="ftrg-link-btn">Service Forecast Report &rarr;</a>
                        <a href="/desk/vmrs-repair-code" class="ftrg-link-btn">VMRS Repair Codes &rarr;</a>
                        <a href="/desk/query-report/Total Fleet Cost-Per-KM and Vehicle PnL" class="ftrg-link-btn">Cost-Per-KM &amp; Vehicle P&amp;L &rarr;</a>
                    </div>
                </div>

                <div class="ftrg-card" data-role="driver">
                    <h3><span>4. Driver Mobile App: Daily Pre-Trip DVIR &amp; Emergency SOS</span><span class="ftrg-role">Drivers (Mobile App)</span></h3>
                    <ol class="ftrg-steps">
                        <li>Bookmark <b>/roadside-sos</b> on every driver&apos;s smartphone home screen (works with zero login).</li>
                        <li><b>Before Every Shift:</b> Switch to <b>Daily Pre-Trip Check (DVIR)</b>, enter Vehicle Reg, Odometer, and Driver Name, inspect all 6 safety items, and submit. Works offline in dead zones and auto-syncs when signal returns.</li>
                        <li><b>Breakdown Emergency:</b> Ensure phone <b>Location (GPS) is ON</b>, tap <b>Attach My Exact Phone GPS Pin</b>, answer the security check, and tap <b>Send Roadside SOS Now</b>.</li>
                    </ol>
                    <div class="ftrg-links">
                        <a href="/roadside-sos" target="_blank" class="ftrg-link-btn">Open Driver SOS &amp; DVIR App &rarr;</a>
                        <a href="/desk/fleet-dvir" class="ftrg-link-btn">View Submitted DVIRs &rarr;</a>
                    </div>
                </div>

                <div class="ftrg-card" data-role="admin">
                    <h3><span>5. GPS Hardware Webhook, Fuel Logs &amp; AARTO Fines</span><span class="ftrg-role">Admin &amp; Integrations</span></h3>
                    <ol class="ftrg-steps">
                        <li>Copy your <b>GPS Hardware Webhook Secret Token</b> from <b>Workshop Settings</b> and set each vehicle&apos;s <b>GPS Tracker IMEI</b> on <b>Vehicle Unit</b> to ingest live pings from Cartrack, Netstar, MiX, Teltonika, or Traccar.</li>
                        <li>Log fuel card swipes in <b>Fleet Fuel Log</b> to detect siphoning drops (&ge; 12L) and track <b>AARTO Traffic Fines</b> with 32-day discount reminders.</li>
                    </ol>
                    <div class="ftrg-links">
                        <a href="/desk/workshop-settings" class="ftrg-link-btn">Workshop &amp; Depot Settings &rarr;</a>
                        <a href="/desk/fleet-fuel-log" class="ftrg-link-btn">Fleet Fuel Logs &rarr;</a>
                        <a href="/desk/fleet-incident-and-fine" class="ftrg-link-btn">AARTO Fines &amp; Incidents &rarr;</a>
                    </div>
                </div>
            </div>
        </div>
    `);

    const filterCards = () => {
        const q = ($("#fl-trg-search").val() || "").toLowerCase();
        const role = $(".ftrg-tab.active").data("role");
        $("#fl-trg-list .ftrg-card").each(function () {
            const matchRole = role === "all" || $(this).data("role") === role;
            const matchText = !q || $(this).text().toLowerCase().includes(q);
            $(this).toggle(matchRole && matchText);
        });
    };

    $("#fl-trg-search").on("input", filterCards);
    $(".ftrg-tab").on("click", function () {
        $(".ftrg-tab").removeClass("active");
        $(this).addClass("active");
        filterCards();
    });
};
