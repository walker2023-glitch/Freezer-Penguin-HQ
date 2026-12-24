"""Meal and grocery calendar request and response contracts."""

from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


EntryKind = Literal["meal", "grocery"]
MealSlot = Literal["breakfast", "lunch", "dinner", "snack"]
CalendarSource = Literal["manual", "ai"]
CalendarProvider = Literal["google", "apple"]


class CalendarEntryBase(BaseModel):
    entry_kind: EntryKind = Field(
        ...,
        description="meal for a planned dish, grocery for a shopping trip or list",
        json_schema_extra={"example": "meal"},
    )
    title: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Display title for the planned meal or grocery trip",
        json_schema_extra={"example": "Salmon rice bowls"},
    )
    notes: Optional[str] = Field(
        None,
        description="Optional planning notes",
        json_schema_extra={"example": "Use the salmon that expires Friday"},
    )
    planned_date: date = Field(
        ...,
        description="Calendar date for the meal or grocery trip",
        json_schema_extra={"example": "2026-12-26"},
    )
    meal_slot: Optional[MealSlot] = Field(
        None,
        description="Meal time of day when entry_kind is meal",
        json_schema_extra={"example": "dinner"},
    )
    grocery_items: Optional[str] = Field(
        None,
        description="Optional grocery list text for shopping trips",
        json_schema_extra={"example": "Milk\nSpinach\nRice"},
    )


class CalendarEntryCreate(CalendarEntryBase):
    source: CalendarSource = Field(
        default="manual",
        description="manual for user-created plans; ai reserved for future planners",
    )
    suggestion_id: Optional[str] = Field(
        None,
        description="Future AI planner suggestion identifier",
    )
    calendar_provider: Optional[CalendarProvider] = Field(
        None,
        description="Future Google or Apple Calendar sync provider",
    )
    external_event_id: Optional[str] = Field(
        None,
        description="Future external calendar event identifier",
    )


class CalendarEntryUpdate(BaseModel):
    entry_kind: Optional[EntryKind] = None
    title: Optional[str] = Field(None, min_length=1, max_length=255)
    notes: Optional[str] = None
    planned_date: Optional[date] = None
    meal_slot: Optional[MealSlot] = None
    grocery_items: Optional[str] = None
    source: Optional[CalendarSource] = None
    suggestion_id: Optional[str] = None
    calendar_provider: Optional[CalendarProvider] = None
    external_event_id: Optional[str] = None


class CalendarEntryResponse(CalendarEntryBase):
    entry_id: int = Field(..., description="Auto-increment calendar entry primary key")
    user_id: int = Field(..., description="Creator user_id")
    household_id: Optional[int] = Field(
        None,
        description="Household that shares this plan, if any",
    )
    source: str = Field(..., description="manual or ai")
    suggestion_id: Optional[str] = Field(None, description="Future AI suggestion identifier")
    calendar_provider: Optional[str] = Field(None, description="google or apple when synced")
    external_event_id: Optional[str] = Field(None, description="External calendar event id")
    created_at: datetime = Field(..., description="Server-generated creation timestamp")
    updated_at: datetime = Field(..., description="Server-generated last update timestamp")

    class Config:
        from_attributes = True
