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

"""Lightweight helper module for PII redaction using regular expressions.

Scrubs sensitive user information such as email addresses, phone numbers,
and simulated credit card numbers from texts before logging or database insertion.
"""

import re

# Regex patterns for basic PII data
_EMAIL_REGEX = re.compile(
    r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
    re.IGNORECASE,
)

# Standard international or local 10+ digit phone patterns with optional separators
_PHONE_REGEX = re.compile(
    r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
)

# 13 to 19 digit credit card numbers with space/hyphen separators
_CREDIT_CARD_REGEX = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def redact_sensitive_data(text: str) -> str:
    """Scrubs basic PII from text, replacing sensitive info with '[REDACTED]'.

    Args:
        text: Input string that may contain sensitive data.

    Returns:
        The redacted string with email, phone, and CC patterns masked.
    """
    if not isinstance(text, str) or not text:
        return text

    # Redact Emails
    redacted = _EMAIL_REGEX.sub("[REDACTED]", text)

    # Redact Credit Cards
    redacted = _CREDIT_CARD_REGEX.sub("[REDACTED]", redacted)

    # Redact Phone Numbers
    redacted = _PHONE_REGEX.sub("[REDACTED]", redacted)

    return redacted
