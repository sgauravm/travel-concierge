# Personal Travel & Activity Concierge

Agent generated with `agents-cli` version `1.0.0` and upgraded to Phase 3 with advanced Observability, automated Evaluation, secure Secret Management, and Infrastructure-as-Code (IaC).

---

## 📂 Project Structure

```text
travel-concierge/
├── app/                  # Core agent application logic
│   ├── agent.py               # Coordinator-Specialist definitions
│   ├── fast_api_app.py        # FastAPI Backend entrypoint
│   ├── tools.py               # Custom mock flight/hotel tools with PII redaction & structured logging
│   └── app_utils/             # App helper utilities (PII scrubbing, logging, and metrics)
├── evals/                # Automated Evaluation Harness (Phase 3)
│   ├── travel_concierge.evalset.json  # Golden Dataset containing multi-turn test scenarios
│   └── test_config.json               # Custom evaluation metrics & selection configuration
├── infra/                # Infrastructure-as-Code templates (Phase 3)
│   └── main.tf                # Production provisioning plan (Secret Manager, GCS logs bucket, IAM)
├── tests/                # Unit & Integration test suites
│   └── unit/test_redact.py    # Unit tests validating PII redaction engine
├── GEMINI.md             # AI-assisted development instructions
├── pyproject.toml        # Unified project dependency file
└── uv.lock               # Deterministic dependency lockfile
```

---

## ⚙️ Prerequisites

Ensure you have the following installed:
*   **uv**: Python dependency manager (used for all virtual environments in this project) - [Install](https://docs.astral.sh/uv/getting-started/installation/)
*   **agents-cli**: Google Agent Platform CLI. Install with:
    ```bash
    uv tool install google-agents-cli
    ```
*   **Google Cloud SDK**: For provisioning and GCP authentication - [Install](https://cloud.google.com/sdk/docs/install)
*   **Terraform**: For provisioning cloud infrastructure - [Install](https://developer.hashicorp.com/terraform/downloads)

---

## 🚀 Quick Start

1. **Install dependencies**:
   ```bash
   agents-cli install
   ```

2. **Launch local playground**:
   Run the interactive developer playground to chat with the agent and trigger mock tools:
   ```bash
   agents-cli playground
   ```

---

## 🔬 1. Automated Evaluation Suite (Phase 3)

We have created an automated evaluation suite that executes the agent over a **Golden Dataset** and grades performance using both LLM judges and deterministic custom python logic.

### File Manifest:
*   **Golden Dataset** (`evals/travel_concierge.evalset.json`): Contains 3 complex, multi-step travel planning scenarios (Tokyo, Paris, and NYC).
*   **Eval Config** (`evals/test_config.json`): Configures two standard LLM metrics (`multi_turn_task_success`, `multi_turn_tool_use_quality`) and two custom deterministic checks:
    *   `trajectory_match_metric`: Validates that the model successfully invoked the required flight, hotel, and math tools.
    *   `keyword_match_metric`: Ensures the agent's response contains key words matching the user's constraints.

### How to Run Evaluations Programmatically:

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

## 🏗️ 2. Infrastructure as Code (Phase 3)

The `infra/main.tf` template contains the declarative provisioning instructions for taking this agent to production.

### Resources Provisioned:
*   **Secret Manager Secret**: Stores the `GEMINI_API_KEY` securely.
*   **Cloud Storage Bucket**: Stores log archives with a 30-day lifecycle rule to transition to Nearline and a 90-day delete rule.
*   **Service Account (`travel-concierge-executor`)**: Runs the reasoning engine with strict least-privilege permissions.
*   **IAM Bindings**: Restricts Secret Accessor, storage write access, Log Writer, and Cloud Trace Agent to the service account.

### How to Provision Infrastructure:

1. Authenticate with Google Cloud:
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

The application code contains **zero hardcoded secrets** and relies entirely on secure environment variables or production secrets services.

### Local Secret Execution:
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Put your development keys inside `.env`.

### Production Secret Injection (Google Secret Manager):
To securely feed the Gemini API key to your agent on Cloud Run or Vertex AI Reasoning Engine without placing it inside file directories:

1. **Create the Secret and upload the key**:
   ```bash
   gcloud secrets create travel-concierge-gemini-api-key-dev --data-file=- <<< "YOUR_API_KEY_HERE"
   ```
2. **Grant access to the runtime Service Account** (automatically performed by our Terraform configuration!).
3. **Bind the Secret as an Environment Variable** in your cloud container spec:
   ```bash
   gcloud run deploy travel-concierge-service \
     --image=gcr.io/generic-project-502001/travel-concierge \
     --set-secrets="GEMINI_API_KEY=travel-concierge-gemini-api-key-dev:latest"
   ```

---

## 🧪 Running Unit Tests

To run local Python unit tests (such as validating the Regex PII Redaction engine):
```bash
uv run pytest tests/unit tests/integration
```
