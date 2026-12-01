from pydantic import BaseModel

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


class JobTrackingRequest(BaseModel):
    status: str
