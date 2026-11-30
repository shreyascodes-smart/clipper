import time
import requests

job_id = "4d6f0fb4a3214436bea2aca06e15f733"
base_url = "http://localhost:8000"

for i in range(60):
    time.sleep(2)
    try:
        response = requests.get(f"{base_url}/api/jobs/{job_id}")
        if response.status_code == 200:
            job = response.json()
            status = job.get("status")
            progress = job.get("progress", 0)
            message = job.get("message", "")
            print(f"[{i}] Status: {status}, Progress: {progress}%, Message: {message}")
            
            if status in ["COMPLETED", "FAILED"]:
                if status == "FAILED":
                    print(f"Error: {job.get('error')}")
                break
        else:
            print(f"[{i}] HTTP {response.status_code}")
    except Exception as e:
        print(f"[{i}] Error: {e}")
