"""Meal and grocery planning calendar routes."""

import logging
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.auth_tokens import get_current_user
from app.database import get_db
from app.household_access import InventoryScope, get_inventory_scope, utc_now
from app.models import DBCalendarEntry, DBUser
from app.schemas_calendar import (
    CalendarEntryCreate,
    CalendarEntryResponse,
    CalendarEntryUpdate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/calendar", tags=["Calendar"])


def _scope_clause(scope: InventoryScope):
    if scope.household_id is not None:
        return DBCalendarEntry.household_id == scope.household_id
    return and_(
        DBCalendarEntry.user_id == scope.user_id,
        DBCalendarEntry.household_id.is_(None),
    )


def _entry_response(entry: DBCalendarEntry) -> CalendarEntryResponse:
    return CalendarEntryResponse.model_validate(entry)


def _get_scoped_entry(db: Session, scope: InventoryScope, entry_id: int) -> DBCalendarEntry:
    entry = (
        db.query(DBCalendarEntry)
        .filter(DBCalendarEntry.entry_id == entry_id, _scope_clause(scope))
        .first()
    )
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Calendar entry not found.",
        )
    return entry


def _ics_escape(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


@router.get(
    "/",
    response_model=list[CalendarEntryResponse],
    status_code=status.HTTP_200_OK,
    summary="List meal and grocery plans in a date range",
)
def list_calendar_entries(
    start: Optional[date] = Query(None, description="Inclusive start date"),
    end: Optional[date] = Query(None, description="Inclusive end date"),
    current_user: DBUser = Depends(get_current_user),
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> list[CalendarEntryResponse]:
    query = db.query(DBCalendarEntry).filter(_scope_clause(scope))
    if start is not None:
        query = query.filter(DBCalendarEntry.planned_date >= start)
    if end is not None:
        query = query.filter(DBCalendarEntry.planned_date <= end)
    rows = query.order_by(
        DBCalendarEntry.planned_date.asc(),
        DBCalendarEntry.entry_id.asc(),
    ).all()
    logger.info(
        "Calendar list — user_id=%s household_id=%s rows=%s",
        current_user.user_id,
        scope.household_id,
        len(rows),
    )
    return [_entry_response(row) for row in rows]


@router.get(
    "/export.ics",
    status_code=status.HTTP_200_OK,
    summary="Export meal and grocery plans as an iCalendar file",
)
def export_calendar_ics(
    start: Optional[date] = Query(None),
    end: Optional[date] = Query(None),
    current_user: DBUser = Depends(get_current_user),
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> Response:
    query = db.query(DBCalendarEntry).filter(_scope_clause(scope))
    if start is not None:
        query = query.filter(DBCalendarEntry.planned_date >= start)
    if end is not None:
        query = query.filter(DBCalendarEntry.planned_date <= end)
    rows = query.order_by(DBCalendarEntry.planned_date.asc()).all()

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Freezer Penguin//Meal Planner//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    for row in rows:
        day = row.planned_date.strftime("%Y%m%d")
        next_day = (row.planned_date + timedelta(days=1)).strftime("%Y%m%d")
        summary = row.title
        if row.entry_kind == "meal" and row.meal_slot:
            summary = f"{row.meal_slot.title()}: {row.title}"
        elif row.entry_kind == "grocery":
            summary = f"Groceries: {row.title}"
        description_parts = [part for part in [row.notes, row.grocery_items] if part]
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:fp-calendar-{row.entry_id}@freezerpenguin",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{day}",
                f"DTEND;VALUE=DATE:{next_day}",
                f"SUMMARY:{_ics_escape(summary)}",
            ]
        )
        if description_parts:
            lines.append(f"DESCRIPTION:{_ics_escape(' | '.join(description_parts))}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    body = "\r\n".join(lines) + "\r\n"
    logger.info(
        "Calendar ICS export — user_id=%s events=%s",
        current_user.user_id,
        len(rows),
    )
    return Response(
        content=body,
        media_type="text/calendar",
        headers={"Content-Disposition": 'attachment; filename="freezer-penguin-plan.ics"'},
    )


@router.post(
    "/",
    response_model=CalendarEntryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a meal or grocery calendar entry",
)
def create_calendar_entry(
    payload: CalendarEntryCreate,
    current_user: DBUser = Depends(get_current_user),
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> CalendarEntryResponse:
    now = utc_now()
    entry = DBCalendarEntry(
        user_id=current_user.user_id,
        household_id=scope.household_id,
        entry_kind=payload.entry_kind,
        title=payload.title.strip(),
        notes=payload.notes,
        planned_date=payload.planned_date,
        meal_slot=payload.meal_slot,
        grocery_items=payload.grocery_items,
        source=payload.source,
        suggestion_id=payload.suggestion_id,
        calendar_provider=payload.calendar_provider,
        external_event_id=payload.external_event_id,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(entry)
        db.commit()
        db.refresh(entry)
    except Exception as exc:
        db.rollback()
        logger.error("Calendar insert failed — user_id=%s error=%s", current_user.user_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create calendar entry. Transaction rolled back.",
        )
    logger.info(
        "Calendar entry created — entry_id=%s user_id=%s kind=%s",
        entry.entry_id,
        current_user.user_id,
        entry.entry_kind,
    )
    return _entry_response(entry)


@router.patch(
    "/{entry_id}",
    response_model=CalendarEntryResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a meal or grocery calendar entry",
)
def update_calendar_entry(
    entry_id: int,
    payload: CalendarEntryUpdate,
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> CalendarEntryResponse:
    entry = _get_scoped_entry(db, scope, entry_id)
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(entry, field, value)
    entry.updated_at = utc_now()
    try:
        db.commit()
        db.refresh(entry)
    except Exception as exc:
        db.rollback()
        logger.error("Calendar update failed — entry_id=%s error=%s", entry_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not update calendar entry. Transaction rolled back.",
        )
    return _entry_response(entry)


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a meal or grocery calendar entry",
)
def delete_calendar_entry(
    entry_id: int,
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> None:
    entry = _get_scoped_entry(db, scope, entry_id)
    try:
        db.delete(entry)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Calendar delete failed — entry_id=%s error=%s", entry_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete calendar entry. Transaction rolled back.",
        )
