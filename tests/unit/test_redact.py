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

"""Unit tests for the PII Redaction utility."""

from app.app_utils.redact import redact_sensitive_data


def test_redact_email() -> None:
    """Tests that emails are redacted successfully."""
    text = "Please reach out to me at john.doe@gmail.com for more info."
    expected = "Please reach out to me at [REDACTED] for more info."
    assert redact_sensitive_data(text) == expected


def test_redact_phone() -> None:
    """Tests that standard phone numbers are redacted successfully."""
    text_us = "Call me at (555) 019-2834 or +1-555-019-2834."
    expected_us = "Call me at [REDACTED] or [REDACTED]."
    assert redact_sensitive_data(text_us) == expected_us


def test_redact_credit_card() -> None:
    """Tests that credit card numbers are redacted successfully."""
    text = "My visa number is 4111-2222-3333-4444."
    expected = "My visa number is [REDACTED]."
    assert redact_sensitive_data(text) == expected


def test_redact_mixed() -> None:
    """Tests redaction with multiple mixed PII categories."""
    text = "Send credentials to support@acme.com, phone 123-456-7890, card 1234 5678 1234 5678."
    expected = "Send credentials to [REDACTED], phone [REDACTED], card [REDACTED]."
    assert redact_sensitive_data(text) == expected
