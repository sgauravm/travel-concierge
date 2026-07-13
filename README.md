# ✈️ The Personal Travel & Activity Concierge

Welcome to the **Personal Travel & Activity Concierge**—a state-of-the-art multi-agent travel planner built using Google's **Agent Development Kit (ADK) 2.0**. 

This system acts as a premium travel agent, helping users plan tailored multi-day itineraries, lookup flights and hotels, calculate exact budgets with deterministic math tools, and securely draft booking reservations using advanced **Human-in-the-Loop (HITL)** interaction models.

---

## 🗺️ System Architecture

The application implements a robust **Coordinator-Specialist** design pattern to separate concerns and maximize LLM execution quality. It strictly adheres to ADK tool-mixing constraints by dividing web search and function calling across dedicated sub-agents:

```mermaid
graph TD
    User([User Client]) <--> Coordinator[Travel Concierge Coordinator]
    Coordinator <-->|AgentTool| Researcher[Destination Researcher]
    Coordinator <-->|AgentTool| Booking[Booking & Budget Assistant]

    Researcher -->|Grounding| GoogleSearch[Built-in Google Search]
    Booking -->|Simulated Tools| ToolFlights[search_mock_flights]
    Booking -->|Simulated Tools| ToolHotels[search_mock_hotels]
    Booking -->|Simulated Tools| ToolMath[calculate_trip_total]
    Coordinator -->|HITL Authorization| ToolBooking[generate_booking_draft]
```

### 🧠 Agent Persona Breakdown:
1. **Travel Concierge Coordinator (`root_agent`)**:
   * **Role**: Primary user-facing orchestrator. Interviews the traveler to gather details (destination, dates, origin airport, budget) and coordinates specialists.
   * **HITL Integration**: Holds the `generate_booking_draft` tool directly on the root agent so confirmation signals properly bubble up to the user interface.
2. **Destination Researcher**:
   * **Role**: Sourcing local attractions, sightseeing timelines, and travel tips.
   * **Tools**: Only equipped with Gemini's built-in `google_search` tool (to avoid mixing custom transfer tools with search grounding).
3. **Booking & Budget Assistant**:
   * **Role**: Technical booking validation and math totals.
   * **Tools**: Equipped with custom Python tools (`search_mock_flights`, `search_mock_hotels`, `calculate_trip_total`) backed by explicit `Pydantic` schemas.

---

## 🗂️ Project Structure

```text
travel-concierge/
├── app/                  # Core Agent Application Code
│   ├── agent.py               # Persona configurations, agent instantiations, and App definition
│   ├── fast_api_app.py        # FastAPI server wrapping agent sessions
│   ├── tools.py               # Custom mock flight/hotel tools with PII redaction & structured logging
│   └── app_utils/             # Shared application utilities
│       ├── logging_utils.py       # Custom JSON Formatter & direct Cloud Logging streaming
│       ├── redact.py              # PII regex masking engine (Emails, Cards, Phones)
│       └── services.py            # Session caching and database storage hooks for redacting PII
├── evals/                # Automated Evaluation Harness
│   ├── travel_concierge.evalset.json  # Golden Dataset containing multi-turn test scenarios
│   └── test_config.json               # Custom evaluation metrics and selection config
├── infra/                # Infrastructure as Code (IaC) Templates
│   └── main.tf                # Production provisioning script (Secret Manager, GCS logs bucket, IAM)
├── tests/                # Unit and Integration Test Suites
│   ├── unit/test_redact.py    # Unit tests validating PII redaction accuracy
│   └── integration/           # Integration tests validating agent routing
├── GEMINI.md             # AI-Assisted development guide
├── pyproject.toml        # Python project configuration and package dependencies
└── uv.lock               # Package manager lockfile
```

---

## ⚙️ Core Technical Features

### 1. Robust Type Validation & Error Handling
All custom tools in `app/tools.py` run strict runtime type validation against custom Pydantic `BaseModel` schemas. In the event of a validation error (e.g., an invalid travel date, non-IATA airport code, or negative daily budget), the tool returns a standardized error payload with explicit feedback instructions. The coordinator handles these errors gracefully to guide the traveler back to valid inputs.

### 2. Enterprise-Grade Observability (Phase 2)
The application implements highly sophisticated tracing and monitoring:
* **Trace-Linked Logging**: A custom `StructuredJsonFormatter` extracts the active OpenTelemetry `trace_id` and `span_id` at runtime, embedding them into all stdout JSON logs. This links standard logs directly to Vertex AI / Cloud Trace.
* **Direct GCP Log Streaming**: Uses `CloudLoggingHandler` to stream local log messages directly to GCP Cloud Logging. This can be enabled or disabled via environment toggles.
* **Non-PII Telemetry**: Configured to restrict raw message content from trace spans via `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` and `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT=NO_CONTENT`.

### 3. Deep Privacy & PII Redaction
* **Regex Protection**: Installs a multi-pattern matching engine in `app/app_utils/redact.py` that automatically scrubs emails, credit cards, and telephone numbers.
* **Persistence Sanitization**: Custom session handlers (`RedactingDatabaseSessionService` and `RedactingInMemorySessionService` in `app/app_utils/services.py`) hook the session persistence loop, sanitizing all messages recursively before writing them to the local SQLite database (`session.db`) or caching in memory.

---

## 🛠️ Installation & Setup

### Requirements:
* **uv**: Python package manager - [Install](https://docs.astral.sh/uv/getting-started/installation/)
* **agents-cli**: Google Agent Platform CLI - Install with:
  ```bash
  uv tool install google-agents-cli
  ```
* **Terraform**: For infrastructure provisioning.

### Local Setup:
1. Install project dependencies:
   ```bash
   agents-cli install
   ```
2. Create and configure your local environment file:
   ```bash
   cp .env.example .env
   ```
3. Update `.env` with your GCP project ID and credentials.

4. Start the interactive local developer playground:
   ```bash
   agents-cli playground
   ```

---

## 🔬 1. Running Automated Evaluations (Phase 3)

The evaluation harness evaluates your agent's task execution and tool usage over a **Golden Dataset** and grades performance using both LLM judges and deterministic custom python logic.

### File Manifest:
* **Golden Dataset** (`evals/travel_concierge.evalset.json`): Contains 3 detailed multi-turn travel planning interaction scenarios (Tokyo, Paris, and NYC).
* **Evaluation Config** (`evals/test_config.json`): Configures two standard LLM metrics (`multi_turn_task_success`, `multi_turn_tool_use_quality`) and two custom deterministic checks:
  * `trajectory_match_metric`: Validates that the model successfully invoked the required flight, hotel, and math tools.
  * `keyword_match_metric`: Ensures the agent's response contains key words matching the user's constraints.

### How to Run:
1. **Run Inference & Generate Traces**:
   Executes the agent over your golden dataset and writes the interaction traces:
   ```bash
   agents-cli eval generate --dataset evals/travel_concierge.evalset.json
   ```
2. **Grade Traces**:
   Scores the generated traces using the custom metrics config:
   ```bash
   agents-cli eval grade --config evals/test_config.json
   ```
3. **Compare Results**:
   Compare any two grading results to check for regressions:
   ```bash
   agents-cli eval compare <baseline_results>.json <candidate_results>.json
   ```

---

## 🏗️ 2. Provisioning Infrastructure (Phase 3)

`infra/main.tf` provides declarative configurations for the production resources.

### Provisioned Resources:
* **Google Secret Manager Secret**: Stores the `GEMINI_API_KEY` securely.
* **GCS Storage Bucket**: Stores log archives with Nearline storage transition lifecycle rules after 30 days and cleanup/deletion after 90 days.
* **Service Account (`travel-concierge-executor`)**: Runs the reasoning engine with strict least-privileged permissions.
* **IAM Role Bindings**: Grants logging writer (`roles/logging.logWriter`), tracing agent (`roles/cloudtrace.agent`), storage object creator (`roles/storage.objectCreator`), and secret accessor (`roles/secretmanager.secretAccessor`) to the service account.

### Execution:
1. Log in to GCP and select your project:
   ```bash
   gcloud auth login
   gcloud config set project generic-project-502001
   ```
2. Initialize and Apply Terraform:
   ```bash
   cd infra/
   terraform init
   terraform apply -var="project_id=generic-project-502001"
   ```

---

## 🔒 3. Secure Secret Management (Phase 3)

API keys and credentials **must never** be hardcoded in version control or stored in insecure files in production.

### local execution:
* Store keys in the local git-ignored `.env` file.

### Production execution (Google Secret Manager):
1. **Create and Upload Key**:
   Create the secret version directly in Secret Manager:
   ```bash
   gcloud secrets create travel-concierge-gemini-api-key-dev --data-file=- <<< "YOUR_API_KEY_HERE"
   ```
2. **Accessing Secrets at Runtime**:
   Our Terraform configuration automatically grants your agent executor identity access to this secret. In production, you can inject it as an environment variable in Cloud Run:
   ```bash
   gcloud run deploy travel-concierge-service \
     --image=gcr.io/generic-project-502001/travel-concierge \
     --set-secrets="GEMINI_API_KEY=travel-concierge-gemini-api-key-dev:latest"
   ```

---

## 🧪 Testing and Quality Checks

Run the python unit test suite (validating the PII regex masking engine):
```bash
uv run pytest tests/unit tests/integration
```

Ensure ruff linting, codespell, and type checking are completely passing:
```bash
agents-cli lint
```
