# -*- coding: utf-8 -*-
"""Downloads BatteryPass-12K from Hugging Face into data/batterypass-12K.zip.

Source: https://huggingface.co/datasets/RECAT-LTU/batterypass12K (CC BY 4.0).
The zip (25 MB) holds 10,800 passport JSON files (training/validation x
conformant/nonconformant) and the metadata workbook with the conformance
labels and the injected inconsistency types. The held-out test split is not
published by the authors.
"""
import os
import sys
import urllib.request

URL = ("https://huggingface.co/datasets/RECAT-LTU/batterypass12K/resolve/main/"
       "batterypass-12K.zip")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "batterypass-12K.zip")


def main():
    if os.path.exists(OUT) and os.path.getsize(OUT) > 20_000_000:
        print(f"[OK] already present: {OUT}")
        return
    print(f"[..] downloading {URL}")
    urllib.request.urlretrieve(URL, OUT)
    print(f"[OK] {OUT} ({os.path.getsize(OUT)/1e6:.1f} MB)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
