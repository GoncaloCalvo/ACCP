import requests
import time
import json

BASE_URL = "http://localhost:8000/api/v1"


def _ok(res: requests.Response, label: str) -> dict:
    """Return parsed JSON or print the raw body and exit with a clear message."""
    try:
        body = res.json()
    except Exception:
        body = res.text
    if not res.ok:
        print(f"\n[FAIL] {label} — HTTP {res.status_code}:")
        print(json.dumps(body, indent=4) if isinstance(body, dict) else body)
        exit(1)
    return body


print("1. Fetching Bearer Token...")
token_res = requests.post(f"{BASE_URL}/auth/token", data={"grant_type": "password", "username": "test@accp.dev", "password": "Test1234!"})
token = _ok(token_res, "POST /auth/token")["access_token"]
headers = {"Authorization": f"Bearer {token}"}

print("2. Launching Unique Project...")
proj_name = f"Chronicles of Eldoria {int(time.time())}"
proj_res = requests.post(f"{BASE_URL}/projects", headers=headers, json={"name": proj_name, "description": "Verification of Rule Retrieval Matrix"})
proj_id = _ok(proj_res, "POST /projects")["id"]

print("3. Seeding Reference Narrative Continuity Rule...")
rule_payload = {
    "rule_key": "TRUMPET_LOCATION",
    "rule_type": "MECHANIC",
    "rule_text": "The vintage brass trumpet must always remain hidden inside the dusty attic space. Moving it into the city limits triggers automated inspector alerts.",
    "is_active": True
}
rule_res = requests.post(f"{BASE_URL}/projects/{proj_id}/rules", headers=headers, json=rule_payload)
rule_data = _ok(rule_res, "POST /rules")
rule_id = rule_data["id"]
print(f"   Rule Saved and Vectorized! Rule UUID: {rule_id}")

print("4. Uploading Contradictory Chapter Draft...")
with open("sample_draft.txt", "w") as f:
    f.write("Chapter 2: The protagonist packed the brass trumpet directly into his leather satchel and marched straight down through the main gates into the highly guarded city center.")

with open("sample_draft.txt", "rb") as f:
    files = {"file": ("sample_draft.txt", f, "text/plain")}
    data = {"project_id": proj_id, "title": "Chapter 2 - City Crossing", "document_type": "LORE"}
    upload_res = requests.post(f"{BASE_URL}/documents/upload", headers=headers, files=files, data=data)

upload_data = _ok(upload_res, "POST /documents/upload")
doc_id = upload_data["document_id"]
ver_id = upload_data["version_id"]
print(f"   Draft Uploaded! Doc UUID: {doc_id} | Version UUID: {ver_id}")

print("5. Pausing 4 seconds for vectorization storage sync...")
time.sleep(4)

print("6. Executing FULL Evaluation Mode (Semantic Rules Retrieval Enabled)...")
analyze_res = requests.post(
    f"{BASE_URL}/analyze/",
    headers=headers,
    json={
        "project_id": proj_id,
        "document_id": doc_id,
        "version_id": ver_id,
        "analysis_mode": "FULL"
    }
)
analyze_data = _ok(analyze_res, "POST /analyze")
report_id = analyze_data["report_id"]
print(f"   Analysis Enqueued! Report UUID: {report_id}")

print("7. Processing through Gemini AI Core Engine...")
time.sleep(7)

print("\n-- FINAL PRODUCTION EVALUATION REPORT MATRIX RESULTS:")
report_res = requests.get(f"{BASE_URL}/analyze/{report_id}", headers=headers)
print(json.dumps(_ok(report_res, "GET /analyze/{report_id}"), indent=4))
