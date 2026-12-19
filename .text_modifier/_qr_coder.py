import qrcode


def generate_qr_code(data: str):
    # Image example (QR code for test)
    qr = qrcode.make(data)
    return qr
