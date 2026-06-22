from typing import List

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    JIRA_BASE_URL = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
    JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")

    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:1234/v1")
    LLM_MODEL = os.getenv("LLM_MODEL", "")

    JIRA_TODO_STATUS = os.getenv("JIRA_TODO_STATUS", "To Do")
    JIRA_READY_TO_DEV_STATUS = os.getenv("JIRA_READY_TO_DEV_STATUS", "Ready to Dev")

    TEST_ATTACHMENT_PREFIX = "test_"

    def validate(self):
        # type: () -> List[str]
        errors = []
        if not self.JIRA_BASE_URL:
            errors.append("JIRA_BASE_URL is required")
        if not self.JIRA_EMAIL:
            errors.append("JIRA_EMAIL is required")
        if not self.JIRA_API_TOKEN:
            errors.append("JIRA_API_TOKEN is required")
        return errors


settings = Settings()
