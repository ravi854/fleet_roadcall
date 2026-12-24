import io
import urllib.parse
import frappe

def get_cab_card_qr_svg(vehicle_name):
    if not vehicle_name:
        return ""
    reg = (frappe.db.get_value("Vehicle Unit", vehicle_name, "registration_number") or vehicle_name).strip().upper()
    base = frappe.utils.get_url().rstrip("/")
    target_url = f"{base}/roadside-sos?reg={urllib.parse.quote(reg)}"

    import qrcode
    import qrcode.image.svg
    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=6, border=1)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    svg_str = buf.getvalue().decode("utf-8")
    # Ensure explicit 128x128 sizing for print & wkhtmltopdf
    svg_str = svg_str.replace("<svg ", '<svg style="width:128px;height:128px;display:block;margin:0 auto;" ', 1)
    return svg_str
