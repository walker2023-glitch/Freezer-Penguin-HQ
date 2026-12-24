"""Huddle post request and response contracts."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class HuddlePostCreate(BaseModel):
    body: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="Post text shared with the Huddle community",
        json_schema_extra={"example": "Used the leftover salmon for rice bowls tonight."},
    )


class HuddlePostResponse(BaseModel):
    post_id: int = Field(..., description="Auto-increment Huddle post primary key")
    user_id: int = Field(..., description="Author user_id")
    author_email: str = Field(..., description="Author account email")
    household_id: Optional[int] = Field(
        None,
        description="Household attached to the post when the author belongs to one",
    )
    body: str = Field(..., description="Post text")
    created_at: datetime = Field(..., description="Server-generated creation timestamp")

    class Config:
        from_attributes = True
