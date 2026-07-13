# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Process-wide ADK session/artifact services shared by every serving surface.

Registered under ``shared://`` so the ADK web routes, the A2A path, and the
reasoning_engine adapter share one instance: a session created on any surface
is visible to the others.

Integrates in-place PII Redaction for SQLite and in-memory persistence layers in Phase 2.
"""

from __future__ import annotations

import asyncio
import functools
import json
import os
from typing import Any

from google.adk.artifacts import GcsArtifactService, InMemoryArtifactService
from google.adk.cli.service_registry import get_service_registry
from google.adk.cli.utils.service_factory import create_session_service_from_options
from google.adk.sessions import DatabaseSessionService
from google.adk.sessions.in_memory_session_service import InMemorySessionService
from google.genai.types import Content

from app.app_utils.redact import redact_sensitive_data

SESSION_SERVICE_URI = "shared://session"
ARTIFACT_SERVICE_URI = "shared://artifact"

_AGENT_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)


def redact_event_in_place(event: Any) -> None:
    """Helper to traverse and redact PII from Event fields in-place."""
    if not event:
        return

    # Redact transcriptions and messages
    if getattr(event, "input_transcription", None):
        event.input_transcription = redact_sensitive_data(event.input_transcription)
    if getattr(event, "output_transcription", None):
        event.output_transcription = redact_sensitive_data(event.output_transcription)
    if getattr(event, "error_message", None):
        event.error_message = redact_sensitive_data(event.error_message)

    # Redact event.content (which could be a Content object or a list of Content)
    if getattr(event, "content", None):
        content = event.content
        if isinstance(content, Content):
            if content.parts:
                for part in content.parts:
                    if getattr(part, "text", None):
                        part.text = redact_sensitive_data(part.text)
        elif isinstance(content, list):
            for item in content:
                if isinstance(item, Content) and item.parts:
                    for part in item.parts:
                        if getattr(part, "text", None):
                            part.text = redact_sensitive_data(part.text)

    # Redact tool output
    if getattr(event, "output", None):
        if isinstance(event.output, str):
            event.output = redact_sensitive_data(event.output)
        elif isinstance(event.output, dict):
            event.output = _redact_dict_pii(event.output)
        elif isinstance(event.output, list):
            event.output = [_redact_val_pii(x) for x in event.output]

    # Redact agent actions
    if getattr(event, "actions", None):
        if isinstance(event.actions, dict):
            event.actions = _redact_dict_pii(event.actions)
        elif hasattr(event.actions, "__dict__"):
            for k, v in list(event.actions.__dict__.items()):
                setattr(event.actions, k, _redact_val_pii(v))


def _redact_dict_pii(d: dict[str, Any]) -> dict[str, Any]:
    return {k: _redact_val_pii(v) for k, v in d.items()}


def _redact_val_pii(v: Any) -> Any:
    if isinstance(v, str):
        return redact_sensitive_data(v)
    elif isinstance(v, dict):
        return _redact_dict_pii(v)
    elif isinstance(v, list):
        return [_redact_val_pii(x) for x in v]
    elif hasattr(v, "__class__") and v.__class__.__module__.startswith("google.genai"):
        if hasattr(v, "text") and isinstance(v.text, str):
            v.text = redact_sensitive_data(v.text)
        if hasattr(v, "parts") and isinstance(v.parts, list):
            for part in v.parts:
                if hasattr(part, "text") and isinstance(part.text, str):
                    part.text = redact_sensitive_data(part.text)
        return v
    else:
        return v


_last_consolidation_times: dict[str, float] = {}


async def consolidate_memory_background(session_id: str, session_service: Any) -> None:
    """Asynchronously extracts traveler preferences in the background to prevent UI blocking."""
    try:
        now = asyncio.get_running_loop().time()
        last_time = _last_consolidation_times.get(session_id, 0.0)
        if (
            now - last_time < 5.0
        ):  # Debounce events within 5 seconds to avoid duplicate LLM calls
            return
        _last_consolidation_times[session_id] = now

        # Run Database loading in an executor thread to keep uvicorn event loop 100% free and unblocked
        session = await asyncio.to_thread(session_service.get_session, session_id)
        if not session:
            return

        events = getattr(session, "events", [])
        if len(events) < 2:
            return

        history_text = ""
        for ev in events:
            author = "User" if getattr(ev, "author", None) == "user" else "Agent"
            text_parts = []
            if getattr(ev, "content", None):
                content = ev.content
                if hasattr(content, "parts") and content.parts:
                    for part in content.parts:
                        if getattr(part, "text", None):
                            text_parts.append(part.text)
            if text_parts:
                history_text += f"{author}: {' '.join(text_parts)}\n"

        if not history_text.strip():
            return

        from google.genai import Client

        client = Client()

        prompt = f"""
        Analyze the following travel planning conversation history and consolidate the user's travel preferences.
        Extract and summarize:
        - Target Destination(s)
        - Expected Budget/Frugality (e.g., Luxury vs Budget)
        - Key Interests/Activities
        - Travel Dates/Duration

        Conversation History:
        {history_text}

        Provide a concise, 2-3 sentence consolidated traveler memory profile.
        """

        # Perform the expensive LLM call fully asynchronously
        response = await client.models.generate_content_async(
            model="gemini-2.5-flash-lite", contents=prompt
        )

        summary = response.text
        if summary:
            memories_file = os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "session_memories.json"
            )
            memories = {}
            if os.path.exists(memories_file):
                try:
                    with open(memories_file) as f:
                        memories = json.load(f)
                except Exception:
                    pass

            memories[session_id] = {
                "consolidated_profile": summary,
                "updated_at": str(asyncio.get_running_loop().time()),
            }

            with open(memories_file, "w") as f:
                json.dump(memories, f, indent=2)

            # Log success
            import logging

            logging.getLogger(__name__).info(
                f"[MEMORY CONSOLIDATION] Successfully completed background consolidation for session {session_id} in parallel!"
            )
    except Exception as e:
        import logging

        logging.getLogger(__name__).error(
            f"[MEMORY CONSOLIDATION ERROR] Error in async memory consolidation: {e}"
        )


_background_tasks: set[asyncio.Task[None]] = set()


class RedactingDatabaseSessionService(DatabaseSessionService):
    """Subclass of DatabaseSessionService that intercepts and redacts PII before committing."""

    def append_event(self, session: Any, event: Any) -> Any:
        redact_event_in_place(event)
        result = super().append_event(session, event)

        # Trigger unblocked background consolidation on any agent system turn
        if getattr(event, "author", None) != "user":
            session_id = getattr(session, "id", None) or getattr(
                session, "session_id", None
            )
            if session_id:
                try:
                    loop = asyncio.get_running_loop()
                    if loop.is_running():
                        task = loop.create_task(
                            consolidate_memory_background(session_id, self)
                        )
                        _background_tasks.add(task)
                        task.add_done_callback(_background_tasks.discard)
                except RuntimeError:
                    pass
        return result


class RedactingInMemorySessionService(InMemorySessionService):
    """Subclass of InMemorySessionService that intercepts and redacts PII before saving."""

    def append_event(self, session: Any, event: Any) -> Any:
        redact_event_in_place(event)
        result = super().append_event(session, event)

        # Trigger unblocked background consolidation on any agent system turn
        if getattr(event, "author", None) != "user":
            session_id = getattr(session, "id", None) or getattr(
                session, "session_id", None
            )
            if session_id:
                try:
                    loop = asyncio.get_running_loop()
                    if loop.is_running():
                        task = loop.create_task(
                            consolidate_memory_background(session_id, self)
                        )
                        _background_tasks.add(task)
                        task.add_done_callback(_background_tasks.discard)
                except RuntimeError:
                    pass
        return result


@functools.cache
def get_session_service():
    """Process-wide session service shared across every serving surface."""
    if uri := os.environ.get("SESSION_SERVICE_URI"):
        return create_session_service_from_options(
            base_dir=_AGENT_DIR, session_service_uri=uri
        )
    if agent_engine_id := os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_ID"):
        from google.adk.sessions.vertex_ai_session_service import VertexAiSessionService

        # For deployed environments, wrap the service if needed,
        # or rely on standard GCP logging setup. We return standard here.
        return VertexAiSessionService(
            project=os.environ.get("GOOGLE_CLOUD_PROJECT"),
            location=os.environ.get("GOOGLE_CLOUD_AGENT_ENGINE_LOCATION")
            or os.environ.get("GOOGLE_CLOUD_LOCATION"),
            agent_engine_id=agent_engine_id,
        )

    if os.environ.get("USE_SQLITE_SESSION_DB", "false").lower() in ("true", "1"):
        absolute_db_path = os.path.join(_AGENT_DIR, "session.db")
        db_url = f"sqlite+aiosqlite:///{absolute_db_path}"
        return RedactingDatabaseSessionService(db_url=db_url)

    return RedactingInMemorySessionService()


@functools.cache
def get_artifact_service():
    """Process-wide artifact service: GCS when a bucket is set, else in-memory."""
    if bucket := os.environ.get("LOGS_BUCKET_NAME"):
        return GcsArtifactService(bucket_name=bucket)
    return InMemoryArtifactService()


_registry = get_service_registry()
_registry.register_session_service("shared", lambda uri, **kw: get_session_service())
_registry.register_artifact_service("shared", lambda uri, **kw: get_artifact_service())
