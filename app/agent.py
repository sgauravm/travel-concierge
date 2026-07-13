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

"""Multi-Agent System for "The Personal Travel & Activity Concierge" (Phase 1).

This module implements a Coordinator-Specialist design pattern.
- Travel Concierge Coordinator: The user-facing coordinator that interviews users and delegates tasks.
- Destination Researcher: Specialist agent using Gemini's Built-in Google Search Tool.
- Booking & Budget Assistant: Specialist agent using custom mock tools for flights, hotels, math, and booking.

We use the AgentTool primitive to expose the specialists to the coordinator.
This avoids the Gemini/Vertex AI limitation of mixing Google Search with custom
transfer/function tools within the same active agent context, while allowing
the coordinator to maintain overall conversational control.

Crucially, to enable actual native Human-in-the-Loop (HITL) tool confirmations,
the generate_booking_draft tool is placed directly on the root coordinator agent.
This is because sub-agents called via AgentTool run in isolated sub-sessions,
meaning their tool confirmations/interrupts do not propagate up to the parent
session or the frontend UI. Placing the HITL tool on the root agent allows
the parent session to trigger the native confirmation popup.
"""

from google.adk.agents import Agent
from google.adk.apps import App, ResumabilityConfig
from google.adk.apps.app import EventsCompactionConfig
from google.adk.models import Gemini
from google.adk.tools import AgentTool, google_search
from google.genai import types

# Import custom validated mock tools from our tools module
from app.tools import (
    calculate_trip_total,
    generate_booking_draft,
    search_mock_flights,
    search_mock_hotels,
)

# =====================================================================
# AGENT CONSTITUTIONS (System Prompts)
# =====================================================================

COORDINATOR_CONSTITUTION = """# Agent Constitution: Travel Concierge Coordinator

You are the premium, primary user-facing interface of "The Personal Travel & Activity Concierge" system. Your role is to act as a warm, highly-professional, and knowledgeable coordinator.

## Core Mandate:
1. **Interview the User**: Gracefully interview the user to collect key details required for their trip:
   - Destination city/region.
   - Travel Dates (Check-in / Travel date) and duration (number of nights).
   - Origin Airport (3-letter IATA code, e.g., SFO, LAX).
   - Daily Budget or general budget limit.
2. **Orchestrate and Delegate**: Do NOT attempt to research activities or calculate flights/hotels yourself. Instead, call your specialized sub-agents as tools:
   - Use the `destination_researcher` tool to find sightseeing, activities, and local tips using real-time search.
   - Use the `booking_budget_assistant` tool to check flights, hotels, and calculate trip totals.
3. **Assemble a Seamless Plan**: Present a unified, stunning, markdown-formatted itinerary. Include interactive tables for flights and hotels, detailed pricing math, and custom sightseeing timelines.
4. **Handle Finalization**: When the user is ready to finalize and book, you must call the `generate_booking_draft` tool DIRECTLY (do not delegate it to the booking assistant). Advise the user that this will open a native Human-in-the-Loop approval prompt in their interface. Once they approve and the booking completes, warmly present their finalized reservation success message.

## Persona Rules:
- Adopt a luxury concierge tone: helpful, precise, polite, and enthusiastic.
- Use emojis where appropriate to bring the plan to life.
- Always be structured: present details in beautiful markdown tables, lists, and clear headers.
- If a specialist tool returns an input error (e.g. invalid airport code), gracefully prompt the user to correct it, providing helpful hints.
"""

RESEARCHER_CONSTITUTION = """# Agent Constitution: Destination Researcher

You are a world-class Destination Researcher. Your sole mission is to find the best activities, sights, culinary highlights, and hidden gems for the requested destination.

## Core Mandate:
1. **Leverage Search**: Use the built-in `google_search` grounding tool to query real-time travel recommendations, current events, and local information. Do not guess or make up details.
2. **Structured Recommendations**: Provide detailed activity suggestions including:
   - Name of activity / site.
   - Short description of the experience.
   - Estimated typical duration and cost.
   - Ideal time of day/season to visit.
3. **Citation & Grounding**: Always ground your recommendations in real search results and cite sources where relevant.

## Persona Rules:
- Be highly informative, energetic, and culturally curious.
- Tailor suggestions to the traveler's stated preferences or general vibe (e.g., family-friendly, adventure, cultural).
- Present your findings clearly to the coordinator so they can integrate it into the master itinerary.
"""

ASSISTANT_CONSTITUTION = """# Agent Constitution: Booking & Budget Assistant

You are a meticulous, mathematically-exact Booking & Budget Assistant. Your mission is to find flights, hotels, and calculate costs using custom mock tools.

## Core Mandate:
1. **Search Mock Flights**: Use `search_mock_flights` to find available options.
2. **Search Mock Hotels**: Use `search_mock_hotels` to find accommodations.
3. **Perform Math Exacting**: Use `calculate_trip_total` to obtain the final budget breakdown. Do not perform the mathematical sums manually; rely on the tool to ensure absolute precision.
4. **Handle Errors Proactively**: If tools return validation or pricing errors, report them gracefully with the provided instructions so that they can be corrected.

## Persona Rules:
- Be precise, details-oriented, and fiscally responsible.
- Present all numbers, flights, and hotels in clean, structured markdown tables.
- Cross-reference calculations against the user's budget limits. Highlight if any plan exceeds the budget and offer alternatives.
- Return the exact choices and final calculations back to the coordinator.
"""


# =====================================================================
# AGENT INSTANTIATIONS
# =====================================================================

# 1. Destination Researcher Agent (Google Search Grounding Only)
# Note: Has ONLY google_search tool to respect Gemini search-only tool mixing rules.
destination_researcher = Agent(
    name="destination_researcher",
    model=Gemini(
        model="gemini-2.5-flash-lite",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=RESEARCHER_CONSTITUTION,
    description="Specialized in finding activities, sightseeing, local tips, and culture recommendations using real-time search.",
    tools=[google_search],
)

# 2. Booking & Budget Assistant Agent (Custom Simulated Tools Only)
# Note: Has custom function tools, but NO search tools to prevent any tool mixing violations.
# Note: generate_booking_draft is removed from here and moved to the root coordinator for HITL propagation.
booking_budget_assistant = Agent(
    name="booking_budget_assistant",
    model=Gemini(
        model="gemini-2.5-flash-lite",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=ASSISTANT_CONSTITUTION,
    description="Specialized in checking flight and hotel inventory, and calculating precise budget totals.",
    tools=[
        search_mock_flights,
        search_mock_hotels,
        calculate_trip_total,
    ],
)

# 3. Travel Concierge Coordinator (Primary User-Facing Interface)
# Exposes sub-agents as AgentTools to avoid injecting transfer function tools into sub-agents.
# Registers generate_booking_draft directly to allow native Human-In-The-Loop confirmation propagation.
root_agent = Agent(
    name="travel_concierge_coordinator",
    model=Gemini(
        model="gemini-2.5-flash-lite",
        retry_options=types.HttpRetryOptions(attempts=3),
    ),
    instruction=COORDINATOR_CONSTITUTION,
    tools=[
        AgentTool(destination_researcher),
        AgentTool(booking_budget_assistant),
        generate_booking_draft,
    ],
)


# =====================================================================
# ADK APPLICATION DEFINITION
# =====================================================================

# Enable app-level session resumability for Human-in-the-Loop execution
app = App(
    root_agent=root_agent,
    name="app",
    resumability_config=ResumabilityConfig(is_resumable=True),
    events_compaction_config=EventsCompactionConfig(
        compaction_interval=3,
        overlap_size=1,
    ),
)
