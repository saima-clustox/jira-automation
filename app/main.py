import logging
from fastapi import FastAPI, Request, HTTPException
from app.config import settings
from app.webhook_handler import handle_webhook

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Jira Test Case Automation",
    description="Generates test cases and bug reports on Jira tickets using a local LLM",
)


@app.on_event("startup")
async def startup():
    errors = settings.validate()
    if errors:
        for e in errors:
            logger.error("Config error: %s", e)
        raise RuntimeError("Missing configuration: {}".format(", ".join(errors)))

    logger.info("Server started")
    logger.info("  Jira: %s", settings.JIRA_BASE_URL)
    logger.info("  LLM:  %s", settings.LLM_BASE_URL)
    logger.info("  Model: %s", settings.LLM_MODEL or "(default loaded in LM Studio)")
    logger.info(
        "  Trigger statuses: '%s' -> generate Selenium tests, '%s' -> execute tests",
        settings.JIRA_TODO_STATUS,
        settings.JIRA_READY_TO_DEV_STATUS,
    )


@app.post("/webhook/jira")
async def jira_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    logger.info(
        "Webhook received: event=%s, issue=%s",
        payload.get("webhookEvent", "unknown"),
        payload.get("issue", {}).get("key", "unknown"),
    )

    try:
        result = await handle_webhook(payload)
        return result
    except Exception as e:
        logger.error("Webhook processing failed: %s", str(e))
        return {"status": "error", "message": str(e)}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "jira_url": settings.JIRA_BASE_URL,
        "llm_url": settings.LLM_BASE_URL,
    }
