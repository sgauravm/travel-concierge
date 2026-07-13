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

"""Custom Mock Tools and Pydantic Schemas for Booking & Budget Assistant.

This module provides strict validation schemas and mocked tools for flights,
hotels, budgeting, and booking drafts, with comprehensive docstrings and
guided error handling to prevent agent failure.

Includes Structured JSON Logging (Intent vs. Outcome) and PII Redaction for Phase 2.
"""

import datetime
import re
from typing import Any

from google.adk.agents import Context as ToolContext
from pydantic import BaseModel, Field, field_validator

from app.app_utils.logging_utils import get_json_logger
from app.app_utils.redact import redact_sensitive_data

# Set up structured JSON logger
logger = get_json_logger(__name__)

# =====================================================================
# 1. Flight Search Tool & Validation Schemas
# =====================================================================


class FlightSearchSchema(BaseModel):
    """Pydantic schema to strictly validate inputs for flight searches."""

    origin: str = Field(
        ..., description="3-letter IATA airport code of origin (e.g., SFO, LAX)."
    )
    destination: str = Field(
        ..., description="3-letter IATA airport code of destination (e.g., JFK, NRT)."
    )
    travel_date: str = Field(..., description="Travel date in YYYY-MM-DD format.")

    @field_validator("origin", "destination")
    @classmethod
    def validate_iata(cls, v: str) -> str:
        """Validates that airport codes are strictly 3 alphabetic letters."""
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z]{3}$", cleaned):
            raise ValueError("Airport code must be exactly 3 alphabetic letters.")
        return cleaned

    @field_validator("travel_date")
    @classmethod
    def validate_date(cls, v: str) -> str:
        """Validates that dates are in YYYY-MM-DD format and correspond to actual calendar dates."""
        cleaned = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", cleaned):
            raise ValueError("Travel date must be in YYYY-MM-DD format.")
        try:
            parts = [int(p) for p in cleaned.split("-")]
            datetime.date(parts[0], parts[1], parts[2])
        except ValueError as exc:
            raise ValueError("Invalid calendar date.") from exc
        return cleaned


class FlightOption(BaseModel):
    """Schema for a single flight option."""

    flight_id: str = Field(..., description="Unique flight identifier.")
    airline: str = Field(..., description="Name of the airline operating the flight.")
    departure: str = Field(..., description="Departure time.")
    arrival: str = Field(..., description="Arrival time.")
    price: float = Field(..., description="Cost of the flight in USD.")


class FlightSearchResponse(BaseModel):
    """Strict Pydantic schema for flight search tool output."""

    status: str = Field(
        "success", description="Status of the operation ('success' or 'error')."
    )
    origin: str = Field(..., description="Origin airport code.")
    destination: str = Field(..., description="Destination airport code.")
    travel_date: str = Field(..., description="Travel date.")
    flights: list[FlightOption] = Field(
        ..., description="List of matched mock flight options."
    )


def search_mock_flights(
    origin: str, destination: str, travel_date: str
) -> dict[str, Any]:
    """Searches for mock flight options between the specified origin and destination.

    This mock tool uses strict Pydantic models to validate the inputs at runtime.
    If the validation fails (e.g., bad IATA codes or malformed date), it returns
    a guided error dictionary rather than throwing an unhandled exception, giving
    the model clear instruction on how to resolve the problem.

    Args:
        origin: 3-letter IATA airport code of the origin (e.g., SFO, LAX).
        destination: 3-letter IATA airport code of the destination (e.g., JFK, HND).
        travel_date: Desired travel date in YYYY-MM-DD format.

    Returns:
        A dictionary with a 'status' key. On success, includes a list of flight
        options matching FlightSearchResponse. On failure, includes an error
        message and guided instruction for the LLM to prompt the user.
    """
    # Scrub basic PII from string inputs
    origin = redact_sensitive_data(origin)
    destination = redact_sensitive_data(destination)
    travel_date = redact_sensitive_data(travel_date)

    # 1. Intent Log (Structured JSON)
    logger.info(
        {
            "event": "tool_execution_start",
            "tool_name": "search_mock_flights",
            "params": {
                "origin": origin,
                "destination": destination,
                "travel_date": travel_date,
            },
        }
    )

    try:
        # Validate inputs using Pydantic
        validated_input = FlightSearchSchema(
            origin=origin, destination=destination, travel_date=travel_date
        )
    except ValueError as e:
        # 2. Outcome Log (ValidationError Case)
        logger.error(
            {
                "event": "tool_execution_error",
                "tool_name": "search_mock_flights",
                "error_type": "ValidationError",
                "error": str(e),
            }
        )
        return {
            "status": "error",
            "error_type": "ValidationError",
            "message": str(e),
            "instruction": (
                "Please politely ask the user to correct their input. "
                "Ensure that both the origin and destination are valid 3-letter IATA airport codes (e.g., SFO, JFK) "
                "and that the date is a valid calendar date in YYYY-MM-DD format."
            ),
        }

    # Simulate inventory based on validated inputs
    mock_flights_data = [
        {
            "flight_id": f"AA-{validated_input.origin}-{validated_input.destination}-202",
            "airline": "American Airlines",
            "departure": "08:15 AM",
            "arrival": "11:45 AM",
            "price": 320.0,
        },
        {
            "flight_id": f"UA-{validated_input.origin}-{validated_input.destination}-504",
            "airline": "United Airlines",
            "departure": "01:30 PM",
            "arrival": "05:00 PM",
            "price": 410.0,
        },
        {
            "flight_id": f"DL-{validated_input.origin}-{validated_input.destination}-789",
            "airline": "Delta Air Lines",
            "departure": "06:45 PM",
            "arrival": "10:15 PM",
            "price": 395.0,
        },
    ]

    # Validate the final output using Pydantic model
    validated_output = FlightSearchResponse(
        status="success",
        origin=validated_input.origin,
        destination=validated_input.destination,
        travel_date=validated_input.travel_date,
        flights=mock_flights_data,
    )

    # 3. Outcome Log (Success Case)
    logger.info(
        {
            "event": "tool_execution_success",
            "tool_name": "search_mock_flights",
            "result_count": len(mock_flights_data),
        }
    )

    return validated_output.model_dump()


# =====================================================================
# 2. Hotel Search Tool & Validation Schemas
# =====================================================================


class HotelSearchSchema(BaseModel):
    """Pydantic schema to strictly validate inputs for hotel searches."""

    location: str = Field(
        ...,
        description="The city or region where the hotel is located (e.g., Paris, Tokyo).",
    )
    check_in: str = Field(..., description="Check-in date in YYYY-MM-DD format.")
    nights: int = Field(
        ..., description="Number of nights for the stay. Must be a positive integer."
    )

    @field_validator("location")
    @classmethod
    def validate_location(cls, v: str) -> str:
        """Validates that location is a non-empty string."""
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Location name cannot be empty.")
        return cleaned

    @field_validator("check_in")
    @classmethod
    def validate_date(cls, v: str) -> str:
        """Validates that dates are in YYYY-MM-DD format and represent actual calendar dates."""
        cleaned = v.strip()
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", cleaned):
            raise ValueError("Check-in date must be in YYYY-MM-DD format.")
        try:
            parts = [int(p) for p in cleaned.split("-")]
            datetime.date(parts[0], parts[1], parts[2])
        except ValueError as exc:
            raise ValueError("Invalid calendar date.") from exc
        return cleaned

    @field_validator("nights")
    @classmethod
    def validate_nights(cls, v: int) -> int:
        """Validates that number of nights is strictly positive."""
        if v <= 0:
            raise ValueError("Number of nights must be at least 1.")
        return v


class HotelOption(BaseModel):
    """Schema for a single hotel option."""

    hotel_id: str = Field(..., description="Unique hotel identifier.")
    name: str = Field(..., description="Name of the hotel.")
    star_rating: int = Field(..., description="Hotel star rating (1-5).")
    price_per_night: float = Field(..., description="Nightly rate in USD.")
    total_cost: float = Field(..., description="Total cost of hotel stay.")


class HotelSearchResponse(BaseModel):
    """Strict Pydantic schema for hotel search tool output."""

    status: str = Field(
        "success", description="Status of the operation ('success' or 'error')."
    )
    location: str = Field(..., description="Requested location.")
    check_in: str = Field(..., description="Check-in date.")
    nights: int = Field(..., description="Number of nights.")
    hotels: list[HotelOption] = Field(
        ..., description="List of matched mock hotel accommodations."
    )


def search_mock_hotels(location: str, check_in: str, nights: int) -> dict[str, Any]:
    """Searches for mock hotel accommodations at a given location.

    This mock tool uses strict Pydantic schemas to validate hotel search inputs.
    On validation failure, it guides the calling agent with actionable instructions
    to ask the user for correct inputs.

    Args:
        location: The destination city or region name (e.g., Paris, San Francisco).
        check_in: Check-in date in YYYY-MM-DD format.
        nights: Number of nights for the hotel stay.

    Returns:
        A dictionary containing a status and a list of hotels on success, or
        guided error instructions on failure.
    """
    # Scrub basic PII from string inputs
    location = redact_sensitive_data(location)
    check_in = redact_sensitive_data(check_in)

    # 1. Intent Log (Structured JSON)
    logger.info(
        {
            "event": "tool_execution_start",
            "tool_name": "search_mock_hotels",
            "params": {
                "location": location,
                "check_in": check_in,
                "nights": nights,
            },
        }
    )

    try:
        validated_input = HotelSearchSchema(
            location=location, check_in=check_in, nights=nights
        )
    except ValueError as e:
        # 2. Outcome Log (ValidationError Case)
        logger.error(
            {
                "event": "tool_execution_error",
                "tool_name": "search_mock_hotels",
                "error_type": "ValidationError",
                "error": str(e),
            }
        )
        return {
            "status": "error",
            "error_type": "ValidationError",
            "message": str(e),
            "instruction": (
                "Please politely ask the user to correct their input. "
                "Ensure that 'location' is a valid, non-empty city name, 'check_in' is in YYYY-MM-DD format, "
                "and 'nights' is a positive integer greater than 0."
            ),
        }

    # Simulate hotel options
    loc_slug = validated_input.location.replace(" ", "_").upper()
    mock_hotels_data = [
        {
            "hotel_id": f"HTL-{loc_slug}-PREMIUM",
            "name": f"The Royal Grand Pavilion {validated_input.location}",
            "star_rating": 5,
            "price_per_night": 280.0,
            "total_cost": 280.0 * validated_input.nights,
        },
        {
            "hotel_id": f"HTL-{loc_slug}-BOUTIQUE",
            "name": f"The Artisan Boutique Inn {validated_input.location}",
            "star_rating": 4,
            "price_per_night": 160.0,
            "total_cost": 160.0 * validated_input.nights,
        },
        {
            "hotel_id": f"HTL-{loc_slug}-BUDGET",
            "name": f"Comfort Cozy Bed & Breakfast {validated_input.location}",
            "star_rating": 3,
            "price_per_night": 95.0,
            "total_cost": 95.0 * validated_input.nights,
        },
    ]

    validated_output = HotelSearchResponse(
        status="success",
        location=validated_input.location,
        check_in=validated_input.check_in,
        nights=validated_input.nights,
        hotels=mock_hotels_data,
    )

    # 3. Outcome Log (Success Case)
    logger.info(
        {
            "event": "tool_execution_success",
            "tool_name": "search_mock_hotels",
            "result_count": len(mock_hotels_data),
        }
    )

    return validated_output.model_dump()


# =====================================================================
# 3. Budget Calculation Tool & Validation Schemas
# =====================================================================


class TripTotalSchema(BaseModel):
    """Pydantic schema to strictly validate inputs for budget calculation."""

    flight_cost: float = Field(..., description="Cost of the selected flight in USD.")
    hotel_rate: float = Field(
        ..., description="Nightly rate of the selected hotel in USD."
    )
    nights: int = Field(..., description="Number of nights for the stay.")
    daily_budget: float = Field(
        ...,
        description="Estimated daily allowance for food, local transit, and events.",
    )

    @field_validator("flight_cost", "hotel_rate", "daily_budget")
    @classmethod
    def validate_non_negative(cls, v: float) -> float:
        """Validates that costs and rates are non-negative floats."""
        if v < 0:
            raise ValueError("Monetary values cannot be negative.")
        return v

    @field_validator("nights")
    @classmethod
    def validate_nights(cls, v: int) -> int:
        """Validates that number of nights is strictly positive."""
        if v <= 0:
            raise ValueError("Number of nights must be at least 1.")
        return v


class TripTotalResponse(BaseModel):
    """Strict Pydantic schema for trip total math output."""

    status: str = Field("success", description="Status of the calculation.")
    flight_cost: float = Field(..., description="Flight cost.")
    hotel_rate: float = Field(..., description="Hotel nightly rate.")
    nights: int = Field(..., description="Number of nights.")
    total_hotel_cost: float = Field(..., description="Sum total of hotel nights.")
    daily_budget: float = Field(..., description="Configured daily allowance rate.")
    total_allowance_cost: float = Field(
        ..., description="Sum total of daily allowance over the stay duration."
    )
    grand_total: float = Field(
        ...,
        description="Grand sum total of the entire trip (Flights + Hotels + Allowance).",
    )


def calculate_trip_total(
    flight_cost: float, hotel_rate: float, nights: int, daily_budget: float
) -> dict[str, Any]:
    """Calculates a comprehensive structured breakdown of total costs for the trip.

    This tool handles basic financial math for the travel plan, validating that
    the inputs are logical and non-negative before computing the overall sum.

    Args:
        flight_cost: Total price of the selected flight ticket.
        hotel_rate: Cost per night of the selected hotel.
        nights: Total duration of the stay in nights.
        daily_budget: Configured daily allowance for activities, food, and local transit.

    Returns:
        A dictionary containing the structured cost breakdown conforming to
        TripTotalResponse, or an error dictionary with status="error" on failure.
    """
    # 1. Intent Log (Structured JSON)
    logger.info(
        {
            "event": "tool_execution_start",
            "tool_name": "calculate_trip_total",
            "params": {
                "flight_cost": flight_cost,
                "hotel_rate": hotel_rate,
                "nights": nights,
                "daily_budget": daily_budget,
            },
        }
    )

    try:
        validated_input = TripTotalSchema(
            flight_cost=flight_cost,
            hotel_rate=hotel_rate,
            nights=nights,
            daily_budget=daily_budget,
        )
    except ValueError as e:
        # 2. Outcome Log (ValidationError Case)
        logger.error(
            {
                "event": "tool_execution_error",
                "tool_name": "calculate_trip_total",
                "error_type": "ValidationError",
                "error": str(e),
            }
        )
        return {
            "status": "error",
            "error_type": "ValidationError",
            "message": str(e),
            "instruction": (
                "Please verify values. Ensure that flight_cost, hotel_rate, and daily_budget are non-negative "
                "numbers, and that nights is a positive integer greater than 0."
            ),
        }

    total_hotel = validated_input.hotel_rate * validated_input.nights
    total_allowance = validated_input.daily_budget * validated_input.nights
    grand_total = validated_input.flight_cost + total_hotel + total_allowance

    validated_output = TripTotalResponse(
        status="success",
        flight_cost=validated_input.flight_cost,
        hotel_rate=validated_input.hotel_rate,
        nights=validated_input.nights,
        total_hotel_cost=total_hotel,
        daily_budget=validated_input.daily_budget,
        total_allowance_cost=total_allowance,
        grand_total=grand_total,
    )

    # 3. Outcome Log (Success Case)
    logger.info(
        {
            "event": "tool_execution_success",
            "tool_name": "calculate_trip_total",
            "grand_total": grand_total,
        }
    )

    return validated_output.model_dump()


# =====================================================================
# 4. Booking Draft Tool (HITL Simulation) & Validation Schemas
# =====================================================================


class BookingDraftSchema(BaseModel):
    """Pydantic schema to strictly validate inputs for booking draft creation."""

    flight_id: str = Field(..., description="The unique flight identifier.")
    hotel_id: str = Field(..., description="The unique hotel identifier.")

    @field_validator("flight_id", "hotel_id")
    @classmethod
    def validate_non_empty(cls, v: str) -> str:
        """Validates that identifiers are non-empty strings."""
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("ID cannot be empty.")
        return cleaned


class BookingDraftResponse(BaseModel):
    """Strict Pydantic schema for booking draft tool output."""

    status: str = Field(
        ...,
        description="The status of the booking draft (pending, confirmed, rejected).",
    )
    flight_id: str | None = Field(
        None, description="Flight ID associated with the booking."
    )
    hotel_id: str | None = Field(
        None, description="Hotel ID associated with the booking."
    )
    message: str = Field(
        ..., description="Message indicating the status or result of the booking."
    )


def generate_booking_draft(
    flight_id: str, hotel_id: str, tool_context: ToolContext
) -> dict[str, Any]:
    """Generates and finalizes a travel booking for the selected flight and hotel.

    This tool utilizes actual ADK 2.0 Human-in-the-Loop (HITL) confirmation.
    By using tool_context.request_confirmation, this tool pauses execution
    on the first run to request user approval. When resumed, it checks
    if the user confirmed the action or rejected it.

    Args:
        flight_id: The unique identifier of the selected flight (e.g., AA-SFO-JFK-202).
        hotel_id: The unique identifier of the selected hotel (e.g., HTL-PARIS-PREMIUM).
        tool_context: The tool's execution context used for pausing/resuming.

    Returns:
        A dictionary with status="pending" on the first run, status="confirmed" if approved,
        or status="rejected" if rejected, conforming to BookingDraftResponse.
    """
    # Scrub basic PII from string inputs
    flight_id = redact_sensitive_data(flight_id)
    hotel_id = redact_sensitive_data(hotel_id)

    # 1. Intent Log (Structured JSON)
    logger.info(
        {
            "event": "tool_execution_start",
            "tool_name": "generate_booking_draft",
            "params": {
                "flight_id": flight_id,
                "hotel_id": hotel_id,
            },
        }
    )

    try:
        validated_input = BookingDraftSchema(flight_id=flight_id, hotel_id=hotel_id)
    except ValueError as e:
        # 2. Outcome Log (ValidationError Case)
        logger.error(
            {
                "event": "tool_execution_error",
                "tool_name": "generate_booking_draft",
                "error_type": "ValidationError",
                "error": str(e),
            }
        )
        return {
            "status": "error",
            "error_type": "ValidationError",
            "message": str(e),
            "instruction": "Please ask the coordinator or the user to provide valid, non-empty identifiers for both the flight and hotel.",
        }

    # SCENARIO 1: First time tool is called. Need human approval - PAUSE here.
    if not tool_context.tool_confirmation:
        tool_context.request_confirmation(
            hint=f"⚠️ Native Confirmation Required: Do you want to approve the booking of Flight '{validated_input.flight_id}' and Hotel '{validated_input.hotel_id}'?",
            payload={
                "flight_id": validated_input.flight_id,
                "hotel_id": validated_input.hotel_id,
            },
        )
        validated_output = BookingDraftResponse(
            status="pending",
            flight_id=validated_input.flight_id,
            hotel_id=validated_input.hotel_id,
            message=f"Booking for Flight '{validated_input.flight_id}' and Hotel '{validated_input.hotel_id}' requires native user confirmation.",
        )

        # 3. Outcome Log (Pending Case)
        logger.info(
            {
                "event": "tool_execution_success",
                "tool_name": "generate_booking_draft",
                "status": "pending",
            }
        )
        return validated_output.model_dump()

    # SCENARIO 2: Resuming execution. Handle user's approval response - RESUME here.
    if tool_context.tool_confirmation.confirmed:
        validated_output = BookingDraftResponse(
            status="confirmed",
            flight_id=validated_input.flight_id,
            hotel_id=validated_input.hotel_id,
            message=f"Booking for Flight '{validated_input.flight_id}' and Hotel '{validated_input.hotel_id}' has been officially confirmed and finalized!",
        )
    else:
        validated_output = BookingDraftResponse(
            status="rejected",
            flight_id=validated_input.flight_id,
            hotel_id=validated_input.hotel_id,
            message=f"Booking for Flight '{validated_input.flight_id}' and Hotel '{validated_input.hotel_id}' was rejected by the user.",
        )

    # 3. Outcome Log (Final Case)
    logger.info(
        {
            "event": "tool_execution_success",
            "tool_name": "generate_booking_draft",
            "status": validated_output.status,
        }
    )

    return validated_output.model_dump()
