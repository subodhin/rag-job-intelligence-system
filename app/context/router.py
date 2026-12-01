from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.context.session_router import get_session_from_header
from app.context.context_service import (
    save_profile,
    get_profile,
    save_preferences,
    get_preferences,
    save_message,
    get_conversation,
    get_user_context,
    delete_profile,
    delete_preferences,
    delete_conversation,
    delete_user_context,
)

router = APIRouter(
    prefix="/context",
    tags=["Context"],
)


class ProfileRequest(BaseModel):
    target_role: str | None = None
    experience_level: str | None = None
    skills: str | None = None


class PreferencesRequest(BaseModel):
    remote_only: bool = False
    preferred_locations: str | None = None
    preferred_skills: str | None = None


class MessageRequest(BaseModel):
    role: str
    content: str


def get_current_user_id(session: dict = Depends(get_session_from_header)):
    return session["user_id"]


@router.get("/me")
def read_my_context(user_id: str = Depends(get_current_user_id)):
    context = get_user_context(user_id)

    if context is None:
        raise HTTPException(
            status_code=404,
            detail="User context not found",
        )

    return context


@router.put("/me/profile")
def update_my_profile(
    request: ProfileRequest,
    user_id: str = Depends(get_current_user_id),
):
    save_profile(
        user_id=user_id,
        target_role=request.target_role,
        experience_level=request.experience_level,
        skills=request.skills,
    )

    return get_profile(user_id)


@router.get("/me/profile")
def read_my_profile(user_id: str = Depends(get_current_user_id)):
    profile = get_profile(user_id)

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Profile not found",
        )

    return profile


@router.put("/me/preferences")
def update_my_preferences(
    request: PreferencesRequest,
    user_id: str = Depends(get_current_user_id),
):
    save_preferences(
        user_id=user_id,
        remote_only=request.remote_only,
        preferred_locations=request.preferred_locations,
        preferred_skills=request.preferred_skills,
    )

    return get_preferences(user_id)


@router.get("/me/preferences")
def read_my_preferences(user_id: str = Depends(get_current_user_id)):
    preferences = get_preferences(user_id)

    if preferences is None:
        raise HTTPException(
            status_code=404,
            detail="Preferences not found",
        )

    return preferences


@router.post("/me/messages")
def add_my_message(
    request: MessageRequest,
    user_id: str = Depends(get_current_user_id),
):
    # A guest may submit only their own user messages.
    # Assistant messages must be saved by trusted backend logic.
    if request.role != "user":
        raise HTTPException(
            status_code=400,
            detail="Only user messages can be submitted",
        )

    save_message(
        user_id=user_id,
        role="user",
        content=request.content,
    )

    return {"message": "Message saved"}


@router.get("/me/messages")
def read_my_messages(user_id: str = Depends(get_current_user_id)):
    return get_conversation(user_id)


@router.delete("/me/profile")
def remove_my_profile(user_id: str = Depends(get_current_user_id)):
    delete_profile(user_id)
    return {"message": "Profile deleted"}


@router.delete("/me/preferences")
def remove_my_preferences(user_id: str = Depends(get_current_user_id)):
    delete_preferences(user_id)
    return {"message": "Preferences deleted"}


@router.delete("/me/messages")
def remove_my_messages(user_id: str = Depends(get_current_user_id)):
    delete_conversation(user_id)
    return {"message": "Conversation deleted"}


@router.delete("/me")
def remove_my_context(user_id: str = Depends(get_current_user_id)):
    delete_user_context(user_id)
    return {"message": "User context deleted"}