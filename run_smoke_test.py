import requests
import time
import json

BASE_URL = "http://localhost:8000/api/v1"

print("1. Fetching Bearer Token...")
token_res = requests.post(
    f"{BASE_URL}/auth/token",
    data={"grant_type": "password", "username": "test@accp.dev", "password": "Test1234!"}
)
token = token_res.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

print("2. Establishing/Fetching Project...")
unique_project_name = f"Epic Story Engine {int(time.time())}"
proj_res = requests.post(
    f"{BASE_URL}/projects",
    headers=headers,
    json={"name": unique_project_name, "description": "Full End-to-End Core Verification Run"}
)
proj_id = proj_res.json()["id"]

print("3. Executing Multipart Form Document Upload...")
with open("sample_draft.txt", "rb") as f:
    files = {"file": ("sample_draft.txt", f, "text/plain")}
    data = {
        "project_id": proj_id,
        "title": "Chronicles of Eldoria v1",
        "document_type": "LORE"  # <-- Fixed to valid Enum value!
    }
    upload_res = requests.post(f"{BASE_URL}/documents/upload", headers=headers, files=files, data=data)

upload_data = upload_res.json()

if "detail" in upload_data:
    print("\n? Server Validation Error on Upload:")
    print(json.dumps(upload_data, indent=4))
    exit(1)

doc_id = upload_data["document_id"]
ver_id = upload_data["version_id"]
print(f"   Uploaded! Doc UUID: {doc_id} | Version UUID: {ver_id}")

print("4. Sleeping 3 seconds for background tokenization...")
time.sleep(3)

print("5. Triggering Core Continuity Evaluation Brain...")
analyze_res = requests.post(
    f"{BASE_URL}/analyze",
    headers=headers,
    json={
        "project_id": proj_id,
        "document_id": doc_id,
        "version_id": ver_id,
        "analysis_mode": "SEMANTIC_ONLY"
    }
)
if analyze_res.status_code != 202:
    print(f"\n[FAIL] /analyze returned HTTP {analyze_res.status_code}:")
    print(json.dumps(analyze_res.json(), indent=4))
    exit(1)
report_id = analyze_res.json()["report_id"]
print(f"   Analysis Enqueued! Report UUID: {report_id}")

print("6. Sleeping 6 seconds for Gemini AI evaluation...")
time.sleep(6)

print("7. Fetching Final Core Matrix Results:")
report_res = requests.get(f"{BASE_URL}/analyze/{report_id}", headers=headers)
print(json.dumps(report_res.json(), indent=4))
