import asyncio
import logging
import os
import re
import subprocess
import tempfile
from typing import Dict, List

logger = logging.getLogger(__name__)


def _extract_python_code(raw):
    # type: (str) -> str
    """Strip markdown code fences if the model wrapped the output."""
    text = raw.strip()
    if "```python" in text:
        start = text.find("```python") + len("```python")
        end = text.find("```", start)
        if end != -1:
            return text[start:end].strip()
    if "```" in text:
        start = text.find("```") + 3
        end = text.find("```", start)
        if end != -1:
            return text[start:end].strip()
    return text


def save_test_file(issue_key, content):
    # type: (str, str) -> str
    """Write test file to a temp directory and return the path."""
    code = _extract_python_code(content)
    tests_dir = os.path.join(tempfile.gettempdir(), "jira_tests")
    os.makedirs(tests_dir, exist_ok=True)
    path = os.path.join(tests_dir, "test_{}.py".format(issue_key.replace("-", "_")))
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    logger.info("Saved test file to %s", path)
    return path


def run_pytest(test_file_path, timeout_seconds=300):
    # type: (str, int) -> Dict
    """
    Run pytest on the given file. Returns dict with passed, failed, errors, report.
    """
    tests_dir = os.path.dirname(test_file_path)
    cmd = [
        "python3",
        "-m",
        "pytest",
        test_file_path,
        "-v",
        "--tb=short",
        "-q",
    ]

    logger.info("Running: %s", " ".join(cmd))
    try:
        proc = subprocess.run(
            cmd,
            cwd=tests_dir,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=os.environ.copy(),
        )
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
        combined = stdout + "\n" + stderr

        passed, failed, errors = _parse_pytest_output(combined, proc.returncode)
        failures = _parse_failure_details(combined)

        return {
            "exit_code": proc.returncode,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "stdout": stdout,
            "stderr": stderr,
            "failures": failures,
            "report": _format_report(passed, failed, errors, failures, combined),
        }
    except subprocess.TimeoutExpired:
        logger.error("pytest timed out after %s seconds", timeout_seconds)
        return {
            "exit_code": -1,
            "passed": 0,
            "failed": 0,
            "errors": 1,
            "stdout": "",
            "stderr": "Test run timed out after {} seconds".format(timeout_seconds),
            "failures": [
                {
                    "test_name": "pytest_timeout",
                    "message": "Execution exceeded {} seconds".format(timeout_seconds),
                }
            ],
            "report": "Test execution timed out.",
        }
    except Exception as e:
        logger.error("pytest failed to run: %s", str(e))
        return {
            "exit_code": -1,
            "passed": 0,
            "failed": 0,
            "errors": 1,
            "stdout": "",
            "stderr": str(e),
            "failures": [{"test_name": "runner_error", "message": str(e)}],
            "report": "Could not run tests: {}".format(str(e)),
        }


async def run_pytest_async(test_file_path, timeout_seconds=300):
    # type: (str, int) -> Dict
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, lambda: run_pytest(test_file_path, timeout_seconds)
    )


def _parse_pytest_output(output, returncode):
    # type: (str, int) -> tuple
    passed = 0
    failed = 0
    errors = 0

    summary = re.search(
        r"(\d+)\s+passed", output, re.IGNORECASE
    )
    if summary:
        passed = int(summary.group(1))

    fail_match = re.search(r"(\d+)\s+failed", output, re.IGNORECASE)
    if fail_match:
        failed = int(fail_match.group(1))

    err_match = re.search(r"(\d+)\s+error", output, re.IGNORECASE)
    if err_match:
        errors = int(err_match.group(1))

    if passed == 0 and failed == 0 and errors == 0 and returncode != 0:
        if "FAILED" in output or "FAIL" in output:
            failed = max(1, output.count("FAILED"))
        elif "ERROR" in output:
            errors = 1
        else:
            errors = 1

    return passed, failed, errors


def _parse_failure_details(output):
    # type: (str) -> List[Dict]
    failures = []
    pattern = re.compile(
        r"FAILED\s+([\w:/.-]+::\w+)",
        re.MULTILINE,
    )
    for match in pattern.finditer(output):
        test_id = match.group(1)
        test_name = test_id.split("::")[-1] if "::" in test_id else test_id
        failures.append(
            {
                "test_name": test_name,
                "test_id": test_id,
                "message": "Test failed during execution. See pytest output in ticket comment.",
            }
        )

    if not failures and ("AssertionError" in output or "FAILED" in output):
        failures.append(
            {
                "test_name": "unknown_test",
                "message": output[-2000:] if len(output) > 2000 else output,
            }
        )

    return failures


def _format_report(passed, failed, errors, failures, raw_output):
    # type: (int, int, int, List, str) -> str
    lines = [
        "[AUTO-TEST-RESULTS]",
        "",
        "## Test Execution Report",
        "",
        "- **Passed:** {}".format(passed),
        "- **Failed:** {}".format(failed),
        "- **Errors:** {}".format(errors),
        "",
    ]
    if failures:
        lines.append("### Failed Tests")
        for f in failures:
            lines.append("- **{}**: {}".format(
                f.get("test_name", "unknown"),
                (f.get("message", "")[:500]),
            ))
        lines.append("")
    lines.append("### Pytest Output (excerpt)")
    excerpt = raw_output[-3000:] if len(raw_output) > 3000 else raw_output
    lines.append("```")
    lines.append(excerpt)
    lines.append("```")
    return "\n".join(lines)
