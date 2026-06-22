from typing import Optional, Dict, Set

import logging
from app.config import settings
from app import jira_client, llm_service, test_runner

logger = logging.getLogger(__name__)

_processing_lock = set()  # type: Set[str]
_completed_flows = {}  # type: Dict[str, str]

TEST_FILE_PREFIX = "test_"


def get_status_change(payload):
    # type: (dict) -> Optional[str]
    changelog = payload.get("changelog", {})
    for item in changelog.get("items", []):
        if item.get("field") == "status":
            return item.get("toString")
    return None


async def handle_webhook(payload):
    # type: (dict) -> dict
    webhook_event = payload.get("webhookEvent", "")
    issue_data = payload.get("issue", {})
    issue_key = issue_data.get("key", "")

    if not issue_key:
        return {"status": "ignored", "reason": "no issue key found"}

    if webhook_event != "jira:issue_updated":
        return {"status": "ignored", "reason": "not handled"}

    new_status = get_status_change(payload)
    if not new_status:
        return {"status": "ignored", "reason": "no status change"}

    lock_key = "{}:{}".format(issue_key, new_status.lower())
    if lock_key in _processing_lock:
        logger.info("SKIP %s - already processing '%s'", issue_key, new_status)
        return {"status": "ignored", "reason": "already processing"}

    if _completed_flows.get(issue_key) == new_status.lower():
        logger.info("SKIP %s - '%s' already completed", issue_key, new_status)
        return {"status": "ignored", "reason": "already completed"}

    logger.info("Issue %s moved to '%s'", issue_key, new_status)

    if new_status.lower() == settings.JIRA_TODO_STATUS.lower():
        _processing_lock.add(lock_key)
        try:
            result = await handle_todo(issue_key)
            _completed_flows[issue_key] = new_status.lower()
            return result
        finally:
            _processing_lock.discard(lock_key)

    elif new_status.lower() == settings.JIRA_READY_TO_DEV_STATUS.lower():
        _processing_lock.add(lock_key)
        try:
            result = await handle_ready_to_dev(issue_key)
            _completed_flows[issue_key] = new_status.lower()
            return result
        finally:
            _processing_lock.discard(lock_key)

    return {"status": "ignored", "reason": "status not handled"}


async def handle_todo(issue_key):
    # type: (str) -> dict
    logger.info("=== FLOW 1: Generate Selenium tests for %s ===", issue_key)

    existing = await jira_client.download_attachment(issue_key, TEST_FILE_PREFIX)
    if existing and ("import pytest" in existing or "from selenium" in existing):
        logger.info("SKIP %s - test file already attached", issue_key)
        return {"status": "skipped", "reason": "test file already attached"}

    issue_data = await jira_client.get_issue(issue_key)
    details = jira_client.extract_issue_details(issue_data)

    if not details["description"]:
        logger.warning("SKIP %s - no description (dev must specify what to test)", issue_key)
        return {"status": "skipped", "reason": "no description on ticket"}

    test_code = await llm_service.generate_selenium_tests(details)

    filename = "test_{}.py".format(issue_key)
    await jira_client.attach_file(issue_key, filename, test_code)

    url_hint = llm_service.extract_url_from_description(details["description"])
    url_note = " Target URL from ticket: {}".format(url_hint) if url_hint else " (no URL found in description — add Website: http://... in ticket)"

    await jira_client.add_comment(
        issue_key,
        "Selenium test file attached as '{}'.{} Move to '{}' to execute tests.".format(
            filename,
            url_note,
            settings.JIRA_READY_TO_DEV_STATUS,
        ),
    )

    logger.info("DONE Flow 1 for %s", issue_key)
    return {"status": "success", "action": "selenium_tests_attached", "issue": issue_key, "file": filename}


async def handle_ready_to_dev(issue_key):
    # type: (str) -> dict
    logger.info("=== FLOW 2: Execute Selenium tests for %s ===", issue_key)

    issue_data = await jira_client.get_issue(issue_key)
    details = jira_client.extract_issue_details(issue_data)

    test_content = await jira_client.download_attachment(issue_key, TEST_FILE_PREFIX)
    if not test_content:
        logger.warning("No test file for %s, generating from description first", issue_key)
        if not details["description"]:
            return {"status": "skipped", "reason": "no test file and no description"}
        test_content = await llm_service.generate_selenium_tests(details)
        await jira_client.attach_file(issue_key, "test_{}.py".format(issue_key), test_content)

    test_path = test_runner.save_test_file(issue_key, test_content)
    results = await test_runner.run_pytest_async(test_path, timeout_seconds=300)

    await jira_client.add_comment(issue_key, results["report"])

    project_key = await jira_client.get_project_key(issue_key)
    created_bugs = []

    for failure in results.get("failures", []):
        title = "[{}] Test failed: {}".format(
            issue_key,
            failure.get("test_name", "unknown_test"),
        )
        description = (
            "Automated Selenium test failed for ticket {}.\n\n"
            "Test: {}\n\n"
            "Details:\n{}"
        ).format(
            issue_key,
            failure.get("test_id", failure.get("test_name", "")),
            failure.get("message", results.get("stderr", ""))[:1500],
        )
        try:
            bug_data = await jira_client.create_bug_ticket(
                project_key, title, description, issue_key
            )
            created_bugs.append(bug_data.get("key", ""))
        except Exception as e:
            logger.error("Failed to create bug: %s", str(e))

    summary = (
        "Test execution complete. Passed: {}, Failed: {}, Errors: {}. "
        "Bug tickets created: {}"
    ).format(
        results["passed"],
        results["failed"],
        results["errors"],
        ", ".join(created_bugs) if created_bugs else "none",
    )
    await jira_client.add_comment(issue_key, summary)

    logger.info(
        "DONE Flow 2 for %s - passed=%s failed=%s bugs=%s",
        issue_key,
        results["passed"],
        results["failed"],
        ", ".join(created_bugs),
    )
    return {
        "status": "success",
        "action": "tests_executed",
        "issue": issue_key,
        "passed": results["passed"],
        "failed": results["failed"],
        "bugs": created_bugs,
    }
