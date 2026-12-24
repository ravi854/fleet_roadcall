const ESIGN_DOCTYPES = [
    "Workshop Job Card",
    "Inspection_M",
    "Inspection_Out",
    "Vehicle Deal Jacket",
    "HD Ticket",
    "Fleet Contract",
    "Fleet Trip",
    "Fleet Incident and Fine"
];

ESIGN_DOCTYPES.forEach((dt) => {
    frappe.ui.form.on(dt, {
        refresh(frm) {
            if (frm.is_new()) return;
            frm.add_custom_button(__("Digital E-Sign / WhatsApp Link"), () => {
                frappe.call({
                    method: "fleet_roadcall.www.e_sign.get_esign_link_and_whatsapp",
                    args: { dt: frm.doctype, dn: frm.doc.name },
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
            }, __("Actions"));
        }
    });
});

frappe.ui.form.on("Vehicle Unit", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__("Schedule Preventive Service (Job Card)"), () => {
            frappe.prompt(
                [{ label: __("Service Scope / Interval"), fieldname: "scope", fieldtype: "Data", default: "Scheduled Preventive Maintenance Service", reqd: 1 }],
                (vals) => {
                    frappe.call({
                        method: "fleet_roadcall.managed_maintenance.schedule_preventive_service_job_card",
                        args: { vehicle_unit: frm.doc.name, service_scope: vals.scope },
                        freeze: true,
                        callback(r) {
                            const res = r.message || {};
                            if (res.job_card) {
                                frappe.show_alert({ message: __("Service Job Card {0} ready!", [res.job_card]), indicator: "green" });
                                frappe.set_route("Form", "Workshop Job Card", res.job_card);
                            }
                        }
                    });
                },
                __("Book Managed Maintenance Service"),
                __("Create Workshop Job Card")
            );
        }, __("Actions"));
    }
});

["Quotation", "Workshop Job Card"].forEach((dt) => {
    frappe.ui.form.on(dt, {
        refresh(frm) {
            if (frm.is_new()) return;
            if (frm.doc.vetting_flags_summary && !frm._rc_vetting_shown) {
                frm._rc_vetting_shown = true;
                const isEsc = frm.doc.spend_approval_routing === "Requires Manager Approval";
                frm.dashboard.add_comment(
                    `<b>Spend-Control &amp; Vetting (${frappe.utils.escape_html(frm.doc.spend_approval_routing || "Checked")}):</b><br>${frappe.utils.escape_html(frm.doc.vetting_flags_summary).replace(/\n/g, "<br>")}`,
                    isEsc ? "orange" : "green",
                    true
                );
            }
            if (frm.doc.spend_approval_routing === "Requires Manager Approval" && ["System Manager", "Accounts Manager", "Support Team"].some((r) => frappe.user.has_role(r))) {
                frm.add_custom_button(__("Manager Approve Spend Override"), () => {
                    frappe.call({
                        method: "fleet_roadcall.spend_vetting.manager_approve_spend",
                        args: { doctype: frm.doctype, docname: frm.doc.name },
                        callback() {
                            frappe.show_alert({ message: __("Manager Spend Override Approved!"), indicator: "green" });
                            frm.reload_doc();
                        }
                    });
                }, __("Actions"));
            }
        }
    });
});

frappe.ui.form.on("HD Ticket", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__("Send Merchant Quote Portal Link"), () => {
            frappe.call({
                method: "fleet_roadcall.www.merchant_portal.get_merchant_portal_url",
                args: { ticket_name: frm.doc.name },
                callback(r) {
                    if (!r.message) return;
                    const url = r.message;
                    const waHref = "https://wa.me" + "/?text=" + encodeURIComponent(`Please submit your digital repair quote & worn-part photos for Roadside Ticket ${frm.doc.name}:\n${url}`);
                    let d = new frappe.ui.Dialog({
                        title: __("External Merchant & Workshop Portal ({0})", [frm.doc.name]),
                        fields: [{
                            fieldtype: "HTML",
                            fieldname: "mp_html",
                            options: `
                                <p>Share this link with any approved outside workshop/merchant to submit itemized VMRS quotes, upload worn-part photos, and log invoices:</p>
                                <input type="text" class="form-control" value="${url}" readonly onclick="this.select()" style="margin-bottom:12px;">
                                <div style="display:flex;gap:8px;">
                                    <a href="${url}" target="_blank" class="btn btn-primary btn-sm" style="font-weight:700;">Open Merchant Portal &rarr;</a>
                                    <button type="button" class="btn btn-default btn-sm mp-copy" style="font-weight:700;">Copy Link</button>
                                    <a href="${waHref}" target="_blank" class="btn btn-success btn-sm" style="font-weight:700;">Share on WhatsApp &rarr;</a>
                                </div>
                            `
                        }]
                    });
                    d.show();
                    d.$wrapper.find(".mp-copy").on("click", () => frappe.utils.copy_to_clipboard(url));
                }
            });
        }, __("Roadside Dispatch"));
    }
});

frappe.ui.form.on("Vehicle Unit", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__("Print Driver Cab Card (QR)"), () => {
            const url = `/printview?doctype=${encodeURIComponent("Vehicle Unit")}&name=${encodeURIComponent(frm.doc.name)}&format=${encodeURIComponent("Driver Cab Card - Laminated QR")}&trigger_print=1`;
            window.open(url, "_blank");
        }, __("Actions"));
    }
});
