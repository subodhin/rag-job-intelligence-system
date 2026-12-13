from typing import Literal
from pydantic import BaseModel, Field

class AskRequest(BaseModel):
    query: str


# class ContextAgentRequest(BaseModel):

#     user_id: str
#     query: str

class ContextAgentRequest(BaseModel):
    query: str


class CVSearchRequest(BaseModel):
    cv_id: str
    query: str


class CVPasteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


class JobTrackingRequest(BaseModel):
    status: Literal["saved", "applied", "interview", "rejected", "offer"]


class SavedJobRequest(BaseModel):
    id: int | str
    title: str = Field(min_length=1)
    job_url: str = Field(min_length=1)


class JobDiscoveryResponse(BaseModel):
    jobs: list[dict]
    total: int
    successful_providers: list[str]
    failed_providers: dict[str, str]
