"""Huddle community posts — list, create, and delete."""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth_tokens import get_current_user
from app.database import get_db
from app.household_access import InventoryScope, get_inventory_scope, utc_now
from app.models import DBHuddlePost, DBUser
from app.schemas_huddle import HuddlePostCreate, HuddlePostResponse

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/huddle", tags=["Huddle"])


def _post_response(post: DBHuddlePost, author_email: str) -> HuddlePostResponse:
    return HuddlePostResponse(
        post_id=post.post_id,
        user_id=post.user_id,
        author_email=author_email,
        household_id=post.household_id,
        body=post.body,
        created_at=post.created_at,
    )


@router.get(
    "/posts",
    response_model=list[HuddlePostResponse],
    status_code=status.HTTP_200_OK,
    summary="List recent Huddle posts",
)
def list_huddle_posts(
    current_user: DBUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[HuddlePostResponse]:
    logger.info("Huddle post list requested — user_id=%s", current_user.user_id)
    rows = (
        db.query(DBHuddlePost, DBUser)
        .join(DBUser, DBUser.user_id == DBHuddlePost.user_id)
        .order_by(DBHuddlePost.created_at.desc(), DBHuddlePost.post_id.desc())
        .limit(100)
        .all()
    )
    return [_post_response(post, author.email) for post, author in rows]


@router.post(
    "/posts",
    response_model=HuddlePostResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a Huddle post",
)
def create_huddle_post(
    payload: HuddlePostCreate,
    current_user: DBUser = Depends(get_current_user),
    scope: InventoryScope = Depends(get_inventory_scope),
    db: Session = Depends(get_db),
) -> HuddlePostResponse:
    post = DBHuddlePost(
        user_id=current_user.user_id,
        household_id=scope.household_id,
        body=payload.body.strip(),
        created_at=utc_now(),
    )
    try:
        db.add(post)
        db.commit()
        db.refresh(post)
    except Exception as exc:
        db.rollback()
        logger.error("Huddle post insert failed — user_id=%s error=%s", current_user.user_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create Huddle post. Transaction rolled back.",
        )
    logger.info(
        "Huddle post created — post_id=%s user_id=%s",
        post.post_id,
        current_user.user_id,
    )
    return _post_response(post, current_user.email)


@router.delete(
    "/posts/{post_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a Huddle post owned by the caller",
)
def delete_huddle_post(
    post_id: int,
    current_user: DBUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    post = db.query(DBHuddlePost).filter(DBHuddlePost.post_id == post_id).first()
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Huddle post not found.")
    if post.user_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own Huddle posts.",
        )
    try:
        db.delete(post)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.error("Huddle post delete failed — post_id=%s error=%s", post_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete Huddle post. Transaction rolled back.",
        )
