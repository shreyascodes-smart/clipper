"""Manually create a clip for testing."""
import requests
import time
import json

BASE_URL = "http://localhost:8000"
PROJECT_ID = "262a5d6df1b1407086e26fd7af1ee840"

# Create a clip manually from the full video
payload = {
    "project_id": PROJECT_ID,
    "start_time": 0.0,
    "end_time": 14.5,  # Almost the full video
    "width": 720,
    "height": 1280,
    "fps": 30,
    "settings": {
        "caption_preset": "clean_minimal"
    }
}

print("Creating clip manually...")
response = requests.post(f"{BASE_URL}/api/clips", json=payload)

if response.status_code == 200:
    result = response.json()
    job_id = result.get("job_id")
    clip_id = result.get("clip_id")
    if job_id and clip_id:
        print(f"Job created: {job_id}")
        print(f"Clip ID: {clip_id}")
        
        # Monitor job
        for i in range(60):
            time.sleep(2)
            job_response = requests.get(f"{BASE_URL}/api/jobs/{job_id}")
            if job_response.status_code == 200:
                job = job_response.json()
                status = job["status"]
                progress = job.get("progress", 0)
                message = job.get("message", "")
                print(f"[{i}] Status: {status}, Progress: {progress}%, Message: {message}")
                
                if status == "COMPLETED":
                    # Get clip details
                    clip_response = requests.get(f"{BASE_URL}/api/clips/{clip_id}")
                    if clip_response.status_code == 200:
                        clip = clip_response.json()
                        print(f"\n✅ Clip created successfully!")
                        print(f"Output path: {clip.get('output_path')}")
                        print(json.dumps(clip, indent=2))
                    break
                elif status == "FAILED":
                    print(f"\n❌ Job failed: {job.get('error')}")
                    break
    else:
        print("No job/clip ID returned")
else:
    print(f"Failed to create clip: {response.status_code}")
    print(response.text)
