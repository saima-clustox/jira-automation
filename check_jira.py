"""Quick script to check your Jira project's issue types."""
import httpx
import base64
from app.config import settings

token = base64.b64encode(
    "{}:{}".format(settings.JIRA_EMAIL, settings.JIRA_API_TOKEN).encode()
).decode()

headers = {
    "Authorization": "Basic {}".format(token),
    "Accept": "application/json",
}

print("Jira URL:", settings.JIRA_BASE_URL)
print()

# Get project issue types
resp = httpx.get(
    "{}/rest/api/3/issue/createmeta?expand=projects.issuetypes".format(settings.JIRA_BASE_URL),
    headers=headers,
    timeout=30,
)

if resp.status_code == 200:
    data = resp.json()
    for project in data.get("projects", []):
        print("Project: {} ({})".format(project["name"], project["key"]))
        print("Issue types:")
        for it in project.get("issuetypes", []):
            print("  - {} (subtask: {})".format(it["name"], it.get("subtask", False)))
        print()
else:
    print("Error:", resp.status_code, resp.text)
    print()
    print("Trying alternative endpoint...")
    resp2 = httpx.get(
        "{}/rest/api/3/issuetype".format(settings.JIRA_BASE_URL),
        headers=headers,
        timeout=30,
    )
    if resp2.status_code == 200:
        for it in resp2.json():
            print("  - {} (subtask: {})".format(it["name"], it.get("subtask", False)))
    else:
        print("Error:", resp2.status_code, resp2.text)
