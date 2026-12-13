#!/usr/bin/env python3
"""Usage: qr.py <base-url>  -> writes web/m/qr.png encoding <base-url>/m"""
import sys, pathlib, qrcode
if len(sys.argv) != 2:
    sys.exit("usage: qr.py <url>")
url = sys.argv[1].rstrip("/") + "/m"
out = pathlib.Path(__file__).resolve().parent.parent / "web" / "m" / "qr.png"
qrcode.make(url, box_size=14, border=3).save(out)
print(url, "->", out)
