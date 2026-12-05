"""Payment QR codes: the Swiss QR-bill (SPC) and the European EPC/GiroCode (BCD).

The QR code encodes the payment fields digitally, so long digit strings (IBAN, reference) come
out exactly, where reading them from a photo is error-prone. Decoding is plain code (zxing-cpp,
Apache-2.0), not a model: it checks and corrects what Apertus read.
"""

import zxingcpp


def decode_images(images):
    """First payment QR payload found in the PIL images (last page first).

    Both payment standards use QR codes, so zxing looks for nothing else: about 3 times faster
    than trying every barcode format, with the same payload on all 600 train and test PDFs.
    """
    for image in reversed(images):
        for variant in (image, image.convert("L")):
            for result in zxingcpp.read_barcodes(variant, formats=zxingcpp.BarcodeFormat.QRCode):
                text = result.text or ""
                if text.startswith(("SPC", "BCD")):
                    return parse(text)
    return None


def parse(text):
    lines = text.replace("\r\n", "\n").split("\n")
    if lines[0] == "SPC":
        return _parse_spc(lines)
    if lines[0] == "BCD":
        return _parse_bcd(lines)
    return None


def _at(lines, i):
    return lines[i].strip() if i < len(lines) and lines[i].strip() else None


def _parse_spc(lines):
    # Swiss Payment Standards 2.x: fixed line positions.
    kind = _at(lines, 4)  # S = structured, K = combined
    out = {"source": "SPC", "iban": _at(lines, 3), "name": _at(lines, 5)}
    if kind == "S":
        out.update(
            street=_at(lines, 6), house_number=_at(lines, 7), zip=_at(lines, 8), city=_at(lines, 9)
        )
    else:
        out.update(address_line1=_at(lines, 6), address_line2=_at(lines, 7))
    out["country"] = _at(lines, 10)
    amount = _at(lines, 18)
    out["total"] = float(amount) if amount else None
    out["currency"] = _at(lines, 19)
    out["reference_type"] = _at(lines, 27)
    out["reference"] = _at(lines, 28)
    out["message"] = _at(lines, 29)
    return out


def _parse_bcd(lines):
    # EPC069-12: BCD, version, charset, SCT, BIC, name, IBAN, EUR123.45, purpose, structured ref, text.
    amount = _at(lines, 7) or ""
    return {
        "source": "BCD",
        "name": _at(lines, 5),
        "iban": _at(lines, 6),
        "currency": amount[:3] or None,
        "total": float(amount[3:]) if amount[3:] else None,
        "reference": _at(lines, 9) or None,
        "message": _at(lines, 10),
    }
