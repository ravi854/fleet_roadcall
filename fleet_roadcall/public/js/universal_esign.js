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
