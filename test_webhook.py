"""
Test script to simulate Jira webhooks locally.
Run the server first: uvicorn app.main:app --host 0.0.0.0 --port 8000
Then run this: python test_webhook.py
"""
import httpx
import sys
import json

SERVER_URL = "http://localhost:8000"

FAKE_TICKET_TODO = {
    "webhookEvent": "jira:issue_updated",
    "issue": {
        "key": "TEST-101",
        "fields": {
            "summary": "Add user login page with email and password",
            "description": {
                "version": 1,
                "type": "doc",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {
                                "type": "text",
                                "text": "As a user, I want to log in to the application using my email and password. "
                                        "Requirements: "
                                        "1. Email field with validation (must be valid email format). "
                                        "2. Password field (minimum 8 characters, must contain uppercase, lowercase, number). "
                                        "3. 'Remember me' checkbox. "
                                        "4. 'Forgot password' link that sends reset email. "
                                        "5. Show error message on invalid credentials. "
                                        "6. Lock account after 5 failed attempts. "
                                        "7. Redirect to dashboard on successful login. "
                                        "8. Support Google and Microsoft SSO."
                            }
                        ]
                    }
                ]
            },
            "issuetype": {"name": "Story"},
            "priority": {"name": "High"},
            "labels": ["frontend", "auth"],
            "status": {"name": "To Do"}
        }
    },
    "changelog": {
        "items": [
            {
                "field": "status",
                "fromString": "Backlog",
                "toString": "To Do"
            }
        ]
    }
}

FAKE_TICKET_READY_TO_DEV = {
    "webhookEvent": "jira:issue_updated",
    "issue": {
        "key": "TEST-101",
        "fields": {
            "summary": "Add user login page with email and password",
            "description": {
                "version": 1,
                "type": "doc",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [
                            {
                                "type": "text",
                                "text": "As a user, I want to log in to the application using my email and password. "
                                        "Requirements: "
                                        "1. Email field with validation (must be valid email format). "
                                        "2. Password field (minimum 8 characters, must contain uppercase, lowercase, number). "
                                        "3. 'Remember me' checkbox. "
                                        "4. 'Forgot password' link that sends reset email. "
                                        "5. Show error message on invalid credentials. "
                                        "6. Lock account after 5 failed attempts. "
                                        "7. Redirect to dashboard on successful login. "
                                        "8. Support Google and Microsoft SSO."
                            }
                        ]
                    }
                ]
            },
            "issuetype": {"name": "Story"},
            "priority": {"name": "High"},
            "labels": ["frontend", "auth"],
            "status": {"name": "Ready to Dev"}
        }
    },
    "changelog": {
        "items": [
            {
                "field": "status",
                "fromString": "To Do",
                "toString": "Ready to Dev"
            }
        ]
    }
}


def test_todo():
    print("=" * 60)
    print("SIMULATING: Ticket TEST-101 moved to 'To Do'")
    print("=" * 60)
    resp = httpx.post(SERVER_URL + "/webhook/jira", json=FAKE_TICKET_TODO, timeout=120)
    print("Status:", resp.status_code)
    print("Response:", json.dumps(resp.json(), indent=2))
    print()


def test_ready_to_dev():
    print("=" * 60)
    print("SIMULATING: Ticket TEST-101 moved to 'Ready to Dev'")
    print("=" * 60)
    resp = httpx.post(SERVER_URL + "/webhook/jira", json=FAKE_TICKET_READY_TO_DEV, timeout=120)
    print("Status:", resp.status_code)
    print("Response:", json.dumps(resp.json(), indent=2))
    print()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "ready":
        test_ready_to_dev()
    elif len(sys.argv) > 1 and sys.argv[1] == "todo":
        test_todo()
    else:
        print("Usage:")
        print("  python test_webhook.py todo       # Simulate ticket -> To Do (generates test cases)")
        print("  python test_webhook.py ready      # Simulate ticket -> Ready to Dev (generates bug report)")
