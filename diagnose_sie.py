import os
import httpx

model = "Snowflake/snowflake-arctic-embed-l-v2.0"
url = f"https://api.superlinked.com/v1/encode/{model}"

response = httpx.post(
    url,
    headers={"Authorization": f"Bearer {os.environ['SIE_API_KEY']}"},
    json={"items": [{"text": "Find code related to a login bug"}]},
    timeout=httpx.Timeout(150.0, connect=10.0),
)

print(f"HTTP {response.status_code}")
print(f"SIE error code: {response.headers.get('X-SIE-Error-Code', '(none)')}")
print("Response body:")
print(response.text[:2000])
