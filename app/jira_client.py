from typing import Dict, List, Optional

import httpx
import base64
import logging
import os
import tempfile
from app.config import settings

logger = logging.getLogger(__name__)

COMMENT_MARKER_TEST_CASES = "[AUTO-TEST-CASES]"
COMMENT_MARKER_BUG_REPORT = "[AUTO-BUG-REPORT]"
ATTACHMENT_PREFIX = "test_cases_"


def _auth_header():
    # type: () -> Dict[str, str]
    token = base64.b64encode(
        "{}:{}".format(settings.JIRA_EMAIL, settings.JIRA_API_TOKEN).encode()
    ).decode()
    return {
        "Authorization": "Basic {}".format(token),
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _auth_header_no_content():
    # type: () -> Dict[str, str]
    """Auth header without Content-Type (needed for file uploads)."""
    token = base64.b64encode(
        "{}:{}".format(settings.JIRA_EMAIL, settings.JIRA_API_TOKEN).encode()
    ).decode()
    return {
        "Authorization": "Basic {}".format(token),
        "X-Atlassian-Token": "no-check",
    }


async def get_issue(issue_key):
    # type: (str) -> dict
    url = "{}/rest/api/3/issue/{}".format(settings.JIRA_BASE_URL, issue_key)
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, headers=_auth_header(), timeout=30)
        resp.raise_for_status()
        return resp.json()


async def get_comments(issue_key):
    # type: (str) -> List[dict]
    url = "{}/rest/api/3/issue/{}/comment".format(settings.JIRA_BASE_URL, issue_key)
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, headers=_auth_header(), timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data.get("comments", [])


def _extract_comment_text(comment):
    # type: (dict) -> str
    """Extract plain text from Jira's Atlassian Document Format (ADF) comment body."""
    body = comment.get("body", {})
    texts = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "text":
                texts.append(node.get("text", ""))
            for child in node.get("content", []):
                walk(child)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(body)
    return "\n".join(texts)


async def find_test_cases_comment(issue_key):
    # type: (str) -> Optional[str]
    """Find the auto-generated test cases comment on a ticket."""
    comments = await get_comments(issue_key)
    for comment in comments:
        text = _extract_comment_text(comment)
        if COMMENT_MARKER_TEST_CASES in text:
            return text
    return None


async def add_comment(issue_key, text):
    # type: (str, str) -> dict
    """Add a plain-text comment to a Jira issue using ADF format."""
    url = "{}/rest/api/3/issue/{}/comment".format(settings.JIRA_BASE_URL, issue_key)
    body = {
        "body": {
            "version": 1,
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": text}],
                }
            ],
        }
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url, headers=_auth_header(), json=body, timeout=30
        )
        resp.raise_for_status()
        logger.info("Comment added to %s", issue_key)
        return resp.json()


def _mime_for_filename(filename):
    # type: (str) -> str
    if filename.endswith(".py"):
        return "text/x-python"
    if filename.endswith(".md"):
        return "text/markdown"
    return "text/plain"


async def attach_file(issue_key, filename, content):
    # type: (str, str, str) -> dict
    """Attach a text file to a Jira issue."""
    url = "{}/rest/api/3/issue/{}/attachments".format(settings.JIRA_BASE_URL, issue_key)

    tmp_path = os.path.join(tempfile.gettempdir(), filename)
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(content)

    mime = _mime_for_filename(filename)
    async with httpx.AsyncClient() as client:
        with open(tmp_path, "rb") as f:
            resp = await client.post(
                url,
                headers=_auth_header_no_content(),
                files={"file": (filename, f, mime)},
                timeout=30,
            )
        resp.raise_for_status()
        logger.info("File '%s' attached to %s", filename, issue_key)
        return resp.json()


async def download_attachment(issue_key, filename_prefix):
    # type: (str, str) -> Optional[str]
    """Download the content of an attachment that starts with the given prefix."""
    issue_data = await get_issue(issue_key)
    attachments = issue_data.get("fields", {}).get("attachment", [])

    for att in reversed(attachments):
        if att.get("filename", "").startswith(filename_prefix):
            download_url = att.get("content", "")
            if download_url:
                async with httpx.AsyncClient(follow_redirects=True) as client:
                    resp = await client.get(
                        download_url,
                        headers=_auth_header_no_content(),
                        timeout=30,
                    )
                    resp.raise_for_status()
                    logger.info("Downloaded attachment '%s' from %s", att["filename"], issue_key)
                    return resp.text
    return None


async def get_project_key(issue_key):
    # type: (str) -> str
    """Extract project key from issue key (e.g., SCRUM-13 -> SCRUM)."""
    return issue_key.split("-")[0]


async def create_bug_ticket(project_key, summary, description, parent_issue_key):
    # type: (str, str, str, str) -> dict
    """Create a Bug ticket and link it to the parent issue."""
    url = "{}/rest/api/3/issue".format(settings.JIRA_BASE_URL)
    body = {
        "fields": {
            "project": {"key": project_key},
            "summary": summary,
            "description": {
                "version": 1,
                "type": "doc",
                "content": [
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": description}],
                    }
                ],
            },
            "issuetype": {"name": "Bug"},
        }
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=_auth_header(), json=body, timeout=30)
        if resp.status_code >= 400:
            logger.error("Jira API error creating bug: %s", resp.text)
            resp.raise_for_status()
        bug_data = resp.json()
        bug_key = bug_data.get("key", "")
        logger.info("Bug ticket %s created", bug_key)

    try:
        await link_issues(parent_issue_key, bug_key)
    except Exception as e:
        logger.error("Failed to link %s to %s: %s", bug_key, parent_issue_key, str(e))

    return bug_data


async def link_issues(inward_key, outward_key):
    # type: (str, str) -> None
    """Link two issues (outward 'is caused by' inward)."""
    url = "{}/rest/api/3/issueLink".format(settings.JIRA_BASE_URL)
    body = {
        "type": {"name": "Blocks"},
        "inwardIssue": {"key": inward_key},
        "outwardIssue": {"key": outward_key},
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=_auth_header(), json=body, timeout=30)
        resp.raise_for_status()
        logger.info("Linked %s -> %s", outward_key, inward_key)


def extract_issue_details(issue_data):
    """Pull out the useful fields from a Jira issue response."""
    fields = issue_data.get("fields", {})

    description_text = ""
    desc_body = fields.get("description")
    if desc_body:
        texts = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "text":
                    texts.append(node.get("text", ""))
                for child in node.get("content", []):
                    walk(child)

        walk(desc_body)
        description_text = "\n".join(texts)

    return {
        "key": issue_data.get("key", ""),
        "summary": fields.get("summary", ""),
        "description": description_text,
        "issue_type": fields.get("issuetype", {}).get("name", ""),
        "priority": fields.get("priority", {}).get("name", ""),
        "labels": fields.get("labels", []),
        "status": fields.get("status", {}).get("name", ""),
    }
