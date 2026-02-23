"""
Chat orchestration service.
Handles message processing, AI agent invocation, and response storage.
"""
import logging
import re
from uuid import UUID
from sqlmodel import Session
from models.message import Message
from services.conversations import (
    store_message,
    get_recent_messages
)
from mcp.agent import ChatAgent
from mcp.tools import add_task, list_tasks, complete_task, update_task, delete_task
from core.config import settings

logger = logging.getLogger(__name__)


def _is_openai_configured() -> bool:
    key = (settings.OPENAI_API_KEY or "").strip()
    return bool(key) and not key.startswith("sk-your-openai-api-key")


def _extract_task_title(message: str) -> str | None:
    patterns = [
        r"^(?:add|create)(?:\s+a|\s+an)?(?:\s+new)?\s+task(?:\s+for\s+me)?(?:\s*(?::|to))?\s+(.+)$",
        r"^(?:add|create)\s+(?:a\s+)?task(?:\s+(?:to|:))?\s+(.+)$",
        r"^(?:add|create)\s+(.+?)\s+(?:as\s+)?(?:a\s+)?task$",
        r"^task\s*:\s*(.+)$",
    ]
    text = message.strip()
    for pattern in patterns:
        match = re.match(pattern, text, flags=re.IGNORECASE)
        if match:
            title = match.group(1).strip().strip("'\"")
            return title if title else None
    return None


def _fallback_reply(session: Session, user_id: UUID, message_content: str) -> str | None:
    msg = message_content.strip()
    low = msg.lower()

    title = _extract_task_title(msg)
    if title:
        result = add_task(session, user_id, title=title)
        return result.get("message")

    if "list" in low and "task" in low or "show" in low and "task" in low:
        result = list_tasks(session, user_id)
        tasks = result.get("tasks", [])
        if not tasks:
            return "You have no tasks yet."
        lines = []
        for task in tasks[:20]:
            mark = "x" if task.get("is_completed") else " "
            lines.append(f"- [{mark}] {task.get('title')}")
        return "Here are your tasks:\n" + "\n".join(lines)

    if ("complete" in low or "done" in low) and "task" in low:
        identifier = msg
        for prefix in ["mark task", "complete task", "task"]:
            if low.startswith(prefix):
                identifier = msg[len(prefix):].strip()
                break
        identifier = identifier.strip("'\"")
        if identifier:
            result = complete_task(session, user_id, task_identifier=identifier)
            return result.get("message")

    if "delete" in low and "task" in low:
        identifier = msg.replace("delete task", "", 1).strip().strip("'\"")
        if identifier:
            result = delete_task(session, user_id, task_identifier=identifier)
            return result.get("message")

    if "update task" in low or "rename task" in low:
        return "Please use this format: update task <old title> -> <new title>."

    return None

def process_user_message(session: Session, user_id: UUID, message_content: str, conversation_id: UUID) -> Message:
    """
    Process a user message: persist it, invoke AI agent, and persist response.
    """
    # 1. Store the user's message
    store_message(session, conversation_id, "user", message_content)
    
    # 2. Get conversation history for context
    recent_messages = get_recent_messages(session, conversation_id)
    history = [{"role": m.role, "content": m.content} for m in recent_messages]
    
    # 3. Try AI agent first when configured; otherwise use deterministic fallback.
    response_content = None
    if _is_openai_configured():
        try:
            agent = ChatAgent(session, user_id)
            response_content = agent.process_message(history)
        except Exception:
            logger.exception("AI agent failed; switching to fallback handler")

    if not response_content:
        response_content = _fallback_reply(session, user_id, message_content)

    if not response_content:
        response_content = (
            "I could not process that yet. "
            "If you want full AI behavior, set a valid OPENAI_API_KEY in backend/.env and restart backend."
        )
    
    # 4. Store assistant's response
    assistant_message = store_message(session, conversation_id, "assistant", response_content)
    
    return assistant_message
