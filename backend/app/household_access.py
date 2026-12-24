"""Household membership, solo inventory scope, and authorization helpers."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.auth_tokens import get_current_user
from app.database import get_db
from app.models import (
    DBCalendarEntry,
    DBHousehold,
    DBHouseholdMember,
    DBInventoryItem,
    DBUser,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_invite_code(code: str) -> str:
    import hashlib

    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def require_own_user_id(requested_user_id: int, current_user: DBUser) -> None:
    """Reject a caller who asks for another account's analytics or recipes."""
    if requested_user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another user's data.",
        )


def require_active_membership(
    household_id: int,
    user_id: int,
    db: Session,
) -> DBHouseholdMember:
    membership = (
        db.query(DBHouseholdMember)
        .filter(
            DBHouseholdMember.household_id == household_id,
            DBHouseholdMember.user_id == user_id,
            DBHouseholdMember.revoked_at.is_(None),
        )
        .first()
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not an active member of this household.",
        )
    return membership


@dataclass(frozen=True)
class InventoryScope:
    """Active inventory / calendar boundary for the signed-in user.

    Solo users have household_id=None and see only their personal rows.
    Household members share one household_id.
    """

    user_id: int
    household_id: Optional[int]


def list_active_households(db: Session, user_id: int) -> list[DBHousehold]:
    rows = (
        db.query(DBHousehold)
        .join(
            DBHouseholdMember,
            DBHouseholdMember.household_id == DBHousehold.household_id,
        )
        .filter(
            DBHouseholdMember.user_id == user_id,
            DBHouseholdMember.revoked_at.is_(None),
        )
        .order_by(DBHousehold.household_id)
        .all()
    )
    return rows


def get_inventory_scope(
    current_user: DBUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InventoryScope:
    households = list_active_households(db, current_user.user_id)
    if len(households) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple households are available; household selection is not yet enabled.",
        )
    household_id = households[0].household_id if households else None
    return InventoryScope(user_id=current_user.user_id, household_id=household_id)


def get_current_household(
    current_user: DBUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DBHousehold:
    """Require an active household. Inventory routes use get_inventory_scope instead."""
    households = list_active_households(db, current_user.user_id)
    if not households:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Create or join a household before using this household-only action.",
        )
    if len(households) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Multiple households are available; household selection is not yet enabled.",
        )
    return households[0]


def inventory_scope_clause(scope: InventoryScope):
    """SQLAlchemy filter for rows visible in the caller's inventory scope."""
    if scope.household_id is not None:
        return DBInventoryItem.household_id == scope.household_id
    return and_(
        DBInventoryItem.user_id == scope.user_id,
        DBInventoryItem.household_id.is_(None),
    )


def attach_personal_inventory_to_household(
    db: Session,
    user_id: int,
    household_id: int,
) -> None:
    """Move a solo user's personal inventory into a newly created or joined household."""
    db.query(DBInventoryItem).filter(
        DBInventoryItem.user_id == user_id,
        DBInventoryItem.household_id.is_(None),
    ).update(
        {DBInventoryItem.household_id: household_id},
        synchronize_session=False,
    )
    db.query(DBCalendarEntry).filter(
        DBCalendarEntry.user_id == user_id,
        DBCalendarEntry.household_id.is_(None),
    ).update(
        {DBCalendarEntry.household_id: household_id},
        synchronize_session=False,
    )
