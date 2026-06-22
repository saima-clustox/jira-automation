import json
import logging
import re
from openai import AsyncOpenAI
from app.config import settings

logger = logging.getLogger(__name__)

_client = AsyncOpenAI(
    base_url=settings.LLM_BASE_URL,
    api_key="lm-studio",
)

SYSTEM_PROMPT_SELENIUM_TESTS = """You are a senior QA automation engineer. You write executable Python test code.

CRITICAL RULES:
1. Read ONLY the Jira ticket description and summary. Do NOT assume any URL, app name, or feature that is not written in the ticket.
2. If the description mentions a Website URL (e.g. "Website: http://..."), use that exact URL as BASE_URL in the tests.
3. If no URL is given in the description, use a placeholder BASE_URL = "" and add a comment at the top that URL is required in the ticket.
4. Generate complete, runnable pytest + Selenium code only. No markdown, no explanations outside code.
5. Use headless Chrome: Options with --headless, --no-sandbox, --disable-dev-shm-usage.
6. One test function per requirement/check listed in the description (test_home_..., test_login_..., etc.).
7. Use WebDriverWait with expected_conditions for flaky elements (up to 10 seconds).
8. Import: pytest, selenium webdriver, By, Options, WebDriverWait, expected_conditions as EC.

Output ONLY valid Python code starting with imports. Include this fixture:

@pytest.fixture
def driver():
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    d = webdriver.Chrome(options=options)
    yield d
    d.quit()

Map each numbered or bulleted requirement in the ticket to at least one test_* function."""


async def generate_selenium_tests(issue_details):
    # type: (dict) -> str
    prompt = (
        "Write Selenium/pytest tests for this Jira ticket. "
        "Use ONLY information from the ticket below. "
        "Extract the target URL from the description if present.\n\n"
        "**Ticket Key:** {key}\n"
        "**Summary:** {summary}\n"
        "**Type:** {issue_type}\n"
        "**Priority:** {priority}\n\n"
        "**Description (this is what to test):**\n{description}"
    ).format(
        key=issue_details["key"],
        summary=issue_details["summary"],
        issue_type=issue_details["issue_type"],
        priority=issue_details["priority"],
        description=issue_details["description"] or "No description provided.",
    )

    logger.info("Generating Selenium tests for %s from ticket description", issue_details["key"])

    kwargs = {"model": settings.LLM_MODEL} if settings.LLM_MODEL else {}

    response = await _client.chat.completions.create(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT_SELENIUM_TESTS},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=4096,
        **kwargs,
    )

    return response.choices[0].message.content


def extract_url_from_description(description):
    # type: (str) -> str
    """Pull first http(s) URL from ticket description for validation messages."""
    if not description:
        return ""
    match = re.search(r"https?://[^\s\)\]>]+", description)
    if match:
        return match.group(0).rstrip("/") + "/"
    return ""


async def generate_test_cases(issue_details):
    # type: (dict) -> str
    """Alias for Selenium test generation (used by webhook handler)."""
    return await generate_selenium_tests(issue_details)
