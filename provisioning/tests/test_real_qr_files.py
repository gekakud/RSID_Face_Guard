"""The real Id Factory DEV QR files must be accepted by the device's QR parser."""

import glob
import os

from qr_scanner.payload import parse_payload

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QR_DIR = os.path.join(ROOT, "docs", "id_factory_API-Itsu-Integration", "03-QR-Codes")


def test_real_dev_qr_files_parse():
    files = glob.glob(os.path.join(QR_DIR, "*.txt"))
    assert files
    for path in files:
        with open(path, encoding="utf-8") as f:
            payload = parse_payload(f.read())
        assert payload["serverLink"].startswith("https://")
        assert payload["installationId"]
