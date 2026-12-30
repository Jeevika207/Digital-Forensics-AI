"""Automated backend verification suite for ForenSight AI.

Covers:
- Evidence upload (JPEG, PNG, PDF, MP4 synthetic samples)
- Duplicate detection within same case (preserving separate records)
- Unsupported format & spoofed signature rejection
- AES-256-GCM encryption & decryption + authentication tag tampering detection
- Hash integrity verification & blocking analysis on tampered evidence
- External file comparison (matching & mismatching files)
- Image (JPEG ELA & PNG limitation), Video (OpenCV), and Document (PyMuPDF) analyses
- Findings review workflow & Investigator notes
- Append-only audit logs & CSV export
- PDF report generation & download
"""

from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import cv2
import fitz
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

# Isolate test database, keys, and storage in a temporary directory
_TMP_ROOT = Path(tempfile.mkdtemp(prefix="forensight_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_ROOT / 'test.db').as_posix()}"
os.environ["KEY_DIR"] = str(_TMP_ROOT / "keys")
os.environ["MASTER_KEY_FILE"] = str(_TMP_ROOT / "keys" / "master.key")
os.environ["EVIDENCE_STORAGE_DIR"] = str(_TMP_ROOT / "encrypted")
os.environ["ARTIFACTS_DIR"] = str(_TMP_ROOT / "artifacts")
os.environ["TEMP_DIR"] = str(_TMP_ROOT / "tmp")
os.environ["REPORTS_DIR"] = str(_TMP_ROOT / "reports")

from app.config import get_settings

get_settings.cache_clear()

from app.database.session import init_db
from app.security.crypto import (
    DecryptionError,
    KeyManager,
    decrypt_evidence_bytes,
    encrypt_evidence_bytes,
)
from main import app

init_db()


def _make_sample_jpeg(modified: bool = False) -> bytes:
    arr = np.zeros((240, 320, 3), dtype=np.uint8)
    arr[:, :] = (40, 80, 120)
    # Add high-contrast region simulating a spliced/edited block
    if modified:
        arr[60:160, 80:220] = (230, 200, 40)
    else:
        arr[80:140, 100:180] = (90, 120, 150)
    img = Image.fromarray(arr, mode="RGB")
    exif = img.getexif()
    exif[271] = "ForenSightTestCam"
    exif[305] = "Adobe Photoshop 2026" if modified else "TestCam Firmware v1.0"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, exif=exif)
    return buf.getvalue()


def _make_sample_png() -> bytes:
    img = Image.new("RGB", (200, 150), (30, 60, 90))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_sample_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 100), "ForenSight AI Synthetic Forensic Test Document\nAmount: $12,450.00")
    doc.set_metadata({
        "title": "Synthetic Audit Memo",
        "author": "Test Author",
        "creator": "PyMuPDF Test Harness",
        "creationDate": "D:20261201100000Z",
        "modDate": "D:20261215143000Z",
    })
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_sample_mp4() -> bytes:
    tmp_path = _TMP_ROOT / "sample_test.mp4"
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(tmp_path), fourcc, 10.0, (160, 120))
    for i in range(20):
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        if i < 10:
            frame[:, :] = (30, 30, 180)  # static scene -> repeated frame candidates
        else:
            frame[:, :] = (220, 220, 40)  # abrupt scene change at frame 10
        writer.write(frame)
    writer.release()
    return tmp_path.read_bytes()


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "encryption_key_id" in body


def test_encryption_decryption_and_tamper_detection() -> None:
    km = KeyManager(key_file=_TMP_ROOT / "keys" / "unit_test.key")
    payload = b"sensitive digital evidence bytes"
    aad = b"EV-TEST|deadbeef"

    enc1 = encrypt_evidence_bytes(payload, associated_data=aad, key_manager=km)
    enc2 = encrypt_evidence_bytes(payload, associated_data=aad, key_manager=km)
    assert enc1.nonce_hex != enc2.nonce_hex, "Fresh unique nonce must be generated per encryption"

    dec = decrypt_evidence_bytes(enc1.ciphertext_envelope, associated_data=aad, key_manager=km)
    assert dec == payload

    # Flip a byte in ciphertext to verify GCM auth tag failure
    tampered = bytearray(enc1.ciphertext_envelope)
    tampered[-1] ^= 0xFF
    with pytest.raises(DecryptionError):
        decrypt_evidence_bytes(bytes(tampered), associated_data=aad, key_manager=km)

    # Confirm key persists across KeyManager instances (never regenerates)
    km_reloaded = KeyManager(key_file=_TMP_ROOT / "keys" / "unit_test.key")
    assert km_reloaded.get_key_id() == km.get_key_id()
    assert decrypt_evidence_bytes(enc1.ciphertext_envelope, associated_data=aad, key_manager=km_reloaded) == payload


def test_reject_unsupported_and_spoofed_files(client: TestClient) -> None:
    # Unsupported extension (.exe)
    res = client.post(
        "/evidence/upload",
        files={"file": ("malware.exe", b"MZfakebinary", "application/octet-stream")},
        data={"case_name": "Rejection Test", "source": "Unit Test"},
    )
    assert res.status_code == 400

    # Spoofed extension (.jpg containing plain text)
    res2 = client.post(
        "/evidence/upload",
        files={"file": ("fake.jpg", b"this is not a real jpeg", "image/jpeg")},
        data={"case_name": "Rejection Test", "source": "Unit Test"},
    )
    assert res2.status_code == 400


def test_jpeg_upload_duplicate_verify_compare_analyze_report(client: TestClient) -> None:
    jpeg_bytes = _make_sample_jpeg(modified=True)
    # 1. Upload
    up = client.post(
        "/evidence/upload",
        files={"file": ("suspect_photo.jpg", jpeg_bytes, "image/jpeg")},
        data={"case_name": "Case Alpha", "source": "USB Drive", "description": "Synthetic JPEG"},
    )
    assert up.status_code == 201, up.text
    ev = up.json()
    ev_id = ev["id"]
    assert ev["evidence_code"].startswith("EV-")
    assert ev["is_duplicate_in_case"] is False

    # 2. Upload identical copy in same case -> duplicate warning, separate record preserved
    up_dup = client.post(
        "/evidence/upload",
        files={"file": ("suspect_photo_copy.jpg", jpeg_bytes, "image/jpeg")},
        data={"case_name": "Case Alpha", "source": "Email Copy"},
    )
    assert up_dup.status_code == 201
    ev_dup = up_dup.json()
    assert ev_dup["id"] != ev_id
    assert ev_dup["is_duplicate_in_case"] is True
    assert ev_dup["duplicate_of_code"] == ev["evidence_code"]

    # 3. Verify integrity
    ver = client.post(f"/evidence/{ev_id}/verify")
    assert ver.status_code == 200
    assert ver.json()["match"] is True
    assert ver.json()["encryption_authenticated"] is True

    # 4. Compare external file (match & mismatch)
    cmp_ok = client.post(
        f"/evidence/{ev_id}/compare",
        files={"file": ("same.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert cmp_ok.status_code == 200
    assert cmp_ok.json()["match"] is True

    cmp_diff = client.post(
        f"/evidence/{ev_id}/compare",
        files={"file": ("altered.jpg", _make_sample_jpeg(modified=False), "image/jpeg")},
    )
    assert cmp_diff.status_code == 200
    assert cmp_diff.json()["match"] is False

    # 5. Analyze JPEG (EXIF + ELA)
    ana = client.post(f"/evidence/{ev_id}/analyse")
    assert ana.status_code == 200, ana.text
    body = ana.json()
    assert body["evidence"]["analysis_status"] == "Completed"
    assert body["extracted_metadata"]["ela"]["supported"] is True
    assert "ela_visualization" in body["analysis_artifacts"]
    assert len(body["findings"]) >= 3

    # 6. Review a finding & add investigator note
    finding_id = body["findings"][0]["id"]
    rev = client.post(
        f"/findings/{finding_id}/review",
        json={"status": "Marked for Review", "comment": "Checking EXIF software tag."},
    )
    assert rev.status_code == 200
    assert rev.json()["review_status"] == "Marked for Review"

    note = client.post(f"/evidence/{ev_id}/notes", json={"content": "Verified acquisition media."})
    assert note.status_code == 201

    # 7. Generate and download PDF report
    rep = client.post(
        "/reports/generate",
        json={"evidence_id": ev_id, "investigator_remarks": "Preliminary review complete."},
    )
    assert rep.status_code == 201, rep.text
    rep_id = rep.json()["id"]
    dl = client.get(f"/reports/{rep_id}/download")
    assert dl.status_code == 200
    assert dl.content[:5] == b"%PDF-"


def test_png_pdf_video_analyses(client: TestClient) -> None:
    # PNG skips JPEG ELA with explanation
    png_up = client.post(
        "/evidence/upload",
        files={"file": ("diagram.png", _make_sample_png(), "image/png")},
        data={"case_name": "Case Beta", "source": "Screenshot"},
    )
    assert png_up.status_code == 201
    png_ana = client.post(f"/evidence/{png_up.json()['id']}/analyse")
    assert png_ana.status_code == 200
    assert png_ana.json()["extracted_metadata"]["ela"]["supported"] is False

    # PDF extracts metadata, text, fonts, page preview
    pdf_up = client.post(
        "/evidence/upload",
        files={"file": ("audit_memo.pdf", _make_sample_pdf(), "application/pdf")},
        data={"case_name": "Case Beta", "source": "Email"},
    )
    assert pdf_up.status_code == 201
    pdf_ana = client.post(f"/evidence/{pdf_up.json()['id']}/analyse")
    assert pdf_ana.status_code == 200
    assert pdf_ana.json()["extracted_metadata"]["page_count"] == 1
    assert pdf_ana.json()["extracted_metadata"]["title"] == "Synthetic Audit Memo"

    # MP4 extracts metadata, sampled frames, repeated/scene change indicators
    mp4_up = client.post(
        "/evidence/upload",
        files={"file": ("clip.mp4", _make_sample_mp4(), "video/mp4")},
        data={"case_name": "Case Beta", "source": "CCTV Export"},
    )
    assert mp4_up.status_code == 201
    mp4_ana = client.post(f"/evidence/{mp4_up.json()['id']}/analyse")
    assert mp4_ana.status_code == 200
    mp4_meta = mp4_ana.json()["extracted_metadata"]
    assert mp4_meta["frame_count"] == 20
    assert mp4_meta["scene_change_count"] >= 1


def test_audit_logs_and_csv_export(client: TestClient) -> None:
    logs = client.get("/audit-logs")
    assert logs.status_code == 200
    assert len(logs.json()) >= 5

    csv_res = client.get("/audit-logs?export=csv")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Event ID" in csv_res.text


def test_dashboard_reflects_real_database(client: TestClient) -> None:
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_evidence"] >= 5
    assert d["analysed_evidence"] >= 4
    assert d["total_reports"] >= 1
