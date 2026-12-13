from urllib import response
import uuid
import os
import math
from fastapi import FastAPI, HTTPException, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry import context
from langchain_core.documents import Document
from app.context.session_router import (
    router as session_router,
    get_session_from_header
)
import requests
import time

# from app import rag_prompt
from app.prompts import SYSTEM_PROMPT
from app.models.schemas import (
    AskRequest, CVPasteRequest, CVSearchRequest, JobTrackingRequest, SavedJobRequest,
    JobDiscoveryResponse,
)
from app.services import semantic_search_service
from app.services.cv_parser import parse_cv
from app.services.data_service import (
    load_jobs,
    search_jobs,
    format_jobs_context,
    search_jobs_by_filters,
    generate_insights
)
from app.services.query_parser import parse_query
from app.models.schemas import AskRequest
from app.ai.intent_detecotor import detect_intent
from app.services.router_service import route_request

from app.services.semantic_search_service import semantic_search
from app.services.rag_service import check_required_skills
from app.tools.tool_router import select_tool, execute_tool

from app.context.router import router as context_router

from app.models.schemas import ContextAgentRequest
from app.models.schemas import AskRequest
from app.models.schemas import ContextAgentRequest
from app.context.context_service import get_user_context, print_user_context,save_message
from app.ai.groq_intent_detector import detect_intent_groq,is_greeting, is_greeting
from app.context.database import initialize_database
from app.ai.groq_generation_service import generate_response
from fastapi.responses import RedirectResponse
from app.tools.job_tools import record_job_event, get_saved_jobs, track_job, save_job, unsave_job
from app.services.external_jobs import get_jobs as get_external_jobs, provider_registry
from app.providers.registry import ProviderUnavailableError
from app.services.job_relevance import filter_relevant_jobs, normalize_search_query
import json
from app.services.cv_processor import chunk_documents
from app.services.cv_embeddings import embed_documents
from app.services.cv_graph import CVAnswerGenerationError, get_cv_graph

from app.services.cv_vector_store import (
    ensure_cv_collection,
    store_cv_embeddings
)
from app.services.cv_embeddings import embed_documents
from app.services.cv_vector_store import search_cv

from app.services.cv_embeddings import embed_query
from app.services.cv_vector_store import search_cv
import time
from fastapi import HTTPException
from app.ai.groq_generation_service import generate_response

#from app.context.session_router import router as session_router

app = FastAPI(
    swagger_ui_parameters={
        "syntaxHighlight.theme": "obsidian"
    }
)

# Allow local development and the deployed Next.js frontend.
frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")

allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

if frontend_url:
    allowed_origins.append(frontend_url)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(context_router)
app.include_router(session_router)

#OLLAMA_URL = "http://localhost:11434/api/generate"


@app.get("/")
def home():
    return {
        "message": "AI Job Assistant Running!"
    }

@app.post("/ask")
def ask(request: AskRequest):
    query = request.query.lower()

    job_keywords = [
        "job",
        "salary",
        "skills",
        "developer",
        "python",
        "react",
        "backend",
        "frontend",
    ]

    if not any(word in query for word in job_keywords):
        raise HTTPException(
            status_code=400,
            detail="Only job-related queries are allowed.",
        )

    full_prompt = f"""
    {SYSTEM_PROMPT}

    User Question:
    {request.query}
    """

    print("Your Query:", request.query)

    try:
        ai_response = generate_response(full_prompt)

        print("Response received:", ai_response)

        return {"response": ai_response}

    except Exception as e:
        print("Exception occurred:", str(e))
        raise HTTPException(
            status_code=500,
            detail="Failed to generate an AI response.",
        )

@app.get("/jobs")
def get_jobs():
    #TEST API for raw data jobs

    jobs = load_jobs()

    return jobs


@app.get(
    "/jobs/discovery",
    response_model=JobDiscoveryResponse,
    summary="Discover jobs across registered providers",
)
def discover_jobs(
    search: str | None = None,
    session: dict = Depends(get_session_from_header),
):
    """Return normalized, deduplicated jobs and provider health details."""
    cleaned_search = normalize_search_query(search)
    try:
        result = provider_registry.fetch_jobs_with_status(search=cleaned_search)
    except ProviderUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "All job providers are currently unavailable",
                "failed_providers": exc.failed_providers,
            },
        ) from exc
    jobs = filter_relevant_jobs(result.jobs, cleaned_search)
    return {
        "jobs": jobs,
        "total": len(jobs),
        "successful_providers": result.successful_providers,
        "failed_providers": result.failed_providers,
    }

@app.get("/jobs/{job_id}/apply")
def apply_to_job(
    job_id: str,
    session: dict = Depends(get_session_from_header),
):

    jobs = get_external_jobs()
    tracking_id = _coerce_job_id(job_id)

    job = next(
        (job for job in jobs if str(job.get("id")) == str(tracking_id)),
        None
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found"
        )

    record_job_event(
        session["user_id"],
        tracking_id,
        "apply_clicked"
    )

    return RedirectResponse(
        url=job["job_url"]
    )


@app.get("/jobs/saved")
def read_saved_jobs(session: dict = Depends(get_session_from_header)):
    return get_saved_jobs(session["user_id"])


@app.post("/jobs/saved", status_code=201)
def create_saved_job(
    request: SavedJobRequest,
    session: dict = Depends(get_session_from_header),
):
    return save_job(session["user_id"], request.model_dump())


@app.delete("/jobs/saved/{job_id}")
def delete_saved_job(
    job_id: str,
    session: dict = Depends(get_session_from_header),
):
    normalized_id = _coerce_job_id(job_id)
    if not unsave_job(session["user_id"], normalized_id):
        raise HTTPException(status_code=404, detail="Saved job not found")
    return {"success": True, "action": "unsave_job", "job_id": normalized_id}


@app.put("/jobs/{job_id}/tracking")
def update_job_tracking(
    job_id: str,
    request: JobTrackingRequest,
    session: dict = Depends(get_session_from_header),
):
    return track_job(session["user_id"], _coerce_job_id(job_id), request.status)


def _coerce_job_id(job_id: str) -> int | str:
    """Retain Remotive's numeric ID behavior and preserve namespaced IDs."""
    return int(job_id) if job_id.isdecimal() else job_id


#straight map form external API
@app.get("/search")
def search(skill: str):

    results = search_jobs(skill)

    return {
        "results": results
    }

#external ai job listing based on that AI responses with resources used
# @app.post("/search-ai")
# def search_ai(request: AskRequest):

#     query = request.query

#     filters = parse_query(query)

#     print("Parsed Filters:")
#     print("filters:::::::::::::",filters)

#     matched_jobs = search_jobs_by_filters(filters)

#     context = format_jobs_context(matched_jobs)

#     print("Formatted Context::::::")
#     print(context)

#     full_prompt = f"""
#     {SYSTEM_PROMPT}

#     Relevant Job Data:
#     {context}

#     User Question:
#     {query}
#     """
#     print("Full Prompt Sent to AI::::::",full_prompt)
#     try:

#         response = requests.post(
#             OLLAMA_URL,
#             json={
#                 "model": "phi",
#                 "prompt": full_prompt,
#                 "stream": False
#             }
#         )

#         data = response.json()
#         print("AI Response::::::::::::::", data["response"])
#         return {
#             "filters": filters,
#             "matched_jobs": matched_jobs,
#             "ai_response": data["response"]
#         }

#     except Exception as e:

#         raise HTTPException(
#             status_code=500,
#             detail=str(e)
#         )
@app.post("/search-ai")
def search_ai(request: AskRequest):
    query = request.query

    filters = parse_query(query)

    print("Parsed Filters:")
    print("Filters:", filters)

    matched_jobs = search_jobs_by_filters(filters)
    context = format_jobs_context(matched_jobs)

    print("Formatted Context:")
    print(context)

    full_prompt = f"""
    {SYSTEM_PROMPT}

    Relevant Job Data:
    {context}

    User Question:
    {query}
    """

    print("Full Prompt Sent to AI:", full_prompt)

    try:
        ai_response = generate_response(full_prompt)

        print("AI Response:", ai_response)

        return {
            "filters": filters,
            "matched_jobs": matched_jobs,
            "ai_response": ai_response,
        }

    except Exception as e:
        print("AI generation failed:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Failed to generate an AI response.",
        )

@app.get("/parse-query")
def parse(query: str):

    print("Parsing Query:::::", query)

    filters = parse_query(query)
    print  ("Parsed Filters:::::", filters)

    return filters
#current market(average salary insights)
@app.get("/insights")
def insights():

    data = generate_insights()

    return data

@app.post("/intent")
async def classify_intent(query: AskRequest):

    print("Classifying Intent for Query:::::", query.query)

    #phi SLM model for intent detection
    #result = detect_intent(query.query)

    #used for deplyment with groq model for intent detection
    result = detect_intent_groq(query.query)

    print("Detected Intent:::::", result)

    return result


# choose agent flows based on intent
@app.post("/ai-agent")
async def ai_agent(request: AskRequest):

    print(":::::::::::::::::::/ai-agent:::::::::::::::::")
    print("User input ::::", request)
    print("test:::::::>>")

    #intent_result = detect_intent(request.query)
    intent_result = detect_intent_groq(request.query)


    print("::::::::::::::::::::::intent:::::::::::::::::::",intent_result)

    response = route_request(
        intent_result["intent"],
        request.query
    )
    # response = route_request(
#     intent_result["intent"],
#     request.query,
#     user_context
# )

    print("API ::::::::::::::::::::::response:::::::::::::::::::",response)

    return response

@app.post("/semantic-search")
def semantic_search(request: AskRequest):
    print("Semantic Search Query:::::", request.query)
    #results = semantic_search_service.semantic_search(query=request.query,top_k=request.top_k)
    results = semantic_search_service.semantic_search(
    query=request.query,
    top_k=3
)
    return {"results": results}

@app.post("/rag-v2")
def rag_v2(request: AskRequest):

    query = request.query

    # --------------------------------------------------
    # 1. Parse user query
    # --------------------------------------------------
    filters = parse_query(query)

    print("Parsed Filters:")
    print(filters)

    # --------------------------------------------------
    # 2. Semantic retrieval using Gemini embeddings + Qdrant
    # --------------------------------------------------
    retrieved_results = semantic_search_service.semantic_search(
        query=query,
        top_k=3
    )

    print("Retrieved Results:")
    print(retrieved_results)

    # --------------------------------------------------
    # 3. Extract jobs from semantic search results
    # --------------------------------------------------
    retrieved_jobs = [
        result["job"]
        for result in retrieved_results
    ]

    # --------------------------------------------------
    # 4. Get required skills dynamically
    # --------------------------------------------------
    required_skills = filters.get("skills") or []

    # Support parser returning a single "skill" field
    if not required_skills and filters.get("skill"):
        required_skills = [filters["skill"]]

    print("Required Skills:")
    print(required_skills)

    # --------------------------------------------------
    # 5. Validate retrieved jobs using Python
    # --------------------------------------------------
    validated_jobs = check_required_skills(
        retrieved_jobs,
        required_skills
    )

    print("Validated Jobs:")
    print(validated_jobs)

    # --------------------------------------------------
    # 6. Add validation information to context
    # --------------------------------------------------
    context_jobs = []

    for item in validated_jobs:
        job = item["job"]

        context_jobs.append({
            **job,
            "matched_skills": item["matched_skills"],
            "missing_skills": item["missing_skills"]
        })

    # --------------------------------------------------
    # 7. Format context for the AI model
    # --------------------------------------------------
    context = format_jobs_context(context_jobs)

    print("RAG Context:")
    print(context)

    # --------------------------------------------------
    # 8. Build grounded prompt
    # --------------------------------------------------
    rag_prompt = f"""
You are a job search assistant.

Use ONLY the information inside JOB DATA.

JOB DATA:
{context}

QUESTION:
{query}

Rules:
- Do not use outside knowledge.
- Do not invent information.
- Do not rename job titles.
- Do not change salary or location.
- Do not claim a skill unless it appears in JOB DATA.
- If a requested skill is missing, say that it is not specified.
- If no job clearly matches, say so.

Answer the question using only the JOB DATA.
"""

    print("Prompt sent to Groq:")
    print(rag_prompt)

    # --------------------------------------------------
    # 9. Generate response using Groq + measure latency
    # --------------------------------------------------
    try:
        start_time = time.perf_counter()

        ai_response = generate_response(rag_prompt)

        llm_response_time = time.perf_counter() - start_time

        print("Groq Response:")
        print(ai_response)

        print(
            f"Groq response time: "
            f"{llm_response_time:.2f} seconds"
        )

        # --------------------------------------------------
        # 10. Return final RAG response
        # --------------------------------------------------
        return {
            "query": query,
            "filters": filters,
            "retrieved_jobs": retrieved_results,
            "validated_jobs": validated_jobs,
            "ai_response": ai_response,
            "llm_response_time_seconds": round(
                llm_response_time, 2
            )
        }

    except Exception as e:
        print("RAG-v2 generation failed:", str(e))

        raise HTTPException(
            status_code=500,
            detail="Failed to generate an AI response."
        )


@app.post("/agent")
def agent(request: AskRequest):

    print("Agent Query:::::", request.query)

    query = request.query

    # 1. Detect intent
   # intent = detect_intent(query)

    intent = detect_intent_groq(query)


    print("User Query:", query)
    print("Detected Intent::::::::::::::::::::::::::::::::::::::::::::::::::::", intent)

    # 2. Select tool
    tool_name = select_tool(
        intent,
        query
    )

    print("Selected Tool::::::::::::::::::::::::::::::::::::::::::", tool_name)

    # 3. Execute tool
    if tool_name:

        tool_result = execute_tool(
            tool_name,
            query
        )

    else:

        tool_result = {
            "message": "No suitable tool found."
        }

    print("Tool Result::::::::::::::::::::::::::::::::::::::::::::::::::::", tool_result)

    # 4. Return orchestration result
    return {
        "query": query,
        "intent": intent,
        "tool": tool_name,
        "tool_result": tool_result
    }

@app.post("/ai-agent-context")
async def ai_agent_context(
    request: ContextAgentRequest,
    session: dict = Depends(get_session_from_header)
  ):
    print(":::::::::::::::::::/ai-agent-context:::::::::::::::::")

    # 1. Get authenticated user identity
    user_id = session["user_id"]

    print("Authenticated User ID:", user_id)

    # 2. Load authenticated user's context
    user_context = get_user_context(user_id)

    if user_context is None:
        raise HTTPException(
            status_code=404,
            detail="User context not found"
        )

    query = request.query.strip()

    # 3. Detect greeting before calling the LLM
    if is_greeting(query):

        intent_result = {
            "intent": "greeting"
        }

        response = {
            "intent": "greeting",
            "agent": "greeting_agent",
            "message": (
                "Hello! I'm your AI Job Assistant. "
                "I can help you find jobs, analyse skill gaps, "
                "explore job market insights, and manage saved jobs."
            )
        }

        print("Detected Intent: greeting")

    else:

        # 4. Detect intent using Groq
        intent_result = detect_intent_groq(query)

        print("Detected Intent:", intent_result)

        # 5. Route request to appropriate agent
        response = route_request(
            intent_result["intent"],
            query,
            user_context
        )

    # 6. Save user message
    save_message(
        user_id=user_id,
        role="user",
        content=query
    )

    # 7. Save assistant response
    save_message(
        user_id=user_id,
        role="assistant",
        content=json.dumps(response)
    )

    # 8. Return response
    return {
        "user_id": user_id,
        "context": user_context,
        "intent": intent_result,
        "response": response
    }
   

@app.post("/cv/upload")
async def upload_cv(
    file: UploadFile = File(...),
    session: dict = Depends(get_session_from_header),
):

    if file.content_type != "application/pdf":
        return {
            "error": "Only PDF files are supported"
        }

    cv_id = f"cv_{uuid.uuid4().hex[:8]}"

    upload_dir = "data/cv_uploads"
    os.makedirs(upload_dir, exist_ok=True)

    file_path = os.path.join(
        upload_dir,
        f"{cv_id}.pdf"
    )

    try:
        content = await file.read()
    except Exception:
        raise HTTPException(status_code=400, detail="Uploaded PDF could not be read.")
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded PDF is empty.")

    try:
        with open(file_path, "wb") as f:
            f.write(content)
    except OSError:
        raise HTTPException(status_code=500, detail="CV upload could not be saved.")

    try:
        documents = parse_cv(file_path)
        if not isinstance(documents, list) or not documents:
            raise ValueError("No PDF pages were extracted")
    except Exception:
        try:
            os.remove(file_path)
        except OSError:
            pass
        raise HTTPException(status_code=422, detail="Uploaded file is not a readable PDF.")

    try:
        chunks = chunk_documents(documents)
        if not isinstance(chunks, list) or not chunks:
            raise ValueError("PDF contains no extractable text")
    except Exception:
        try:
            os.remove(file_path)
        except OSError:
            pass
        raise HTTPException(status_code=422, detail="PDF contains no extractable text.")

    try:
        embedded_chunks = embed_documents(chunks)
        if not isinstance(embedded_chunks, list) or not embedded_chunks:
            raise ValueError("No embeddings were generated")
        if any(
            not isinstance(item, dict)
            or not isinstance(item.get("vector"), list)
            or not item["vector"]
            for item in embedded_chunks
        ):
            raise ValueError("Embedding result is invalid")

        ensure_cv_collection()
        stored = store_cv_embeddings(
            cv_id,
            session["user_id"],
            embedded_chunks,
        )
    except Exception:
        try:
            os.remove(file_path)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail="CV processing failed.")

    return {
    "cv_id": cv_id,
    "filename": file.filename,
    "pages": len(documents),
    "chunks": len(chunks),
    "embeddings": len(embedded_chunks),
    "vector_size": len(embedded_chunks[0]["vector"]),
    "stored": stored,
    "status": "stored"
}


@app.post("/cv/paste")
async def paste_cv(
    request: CVPasteRequest,
    session: dict = Depends(get_session_from_header),
):
    text = request.text.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Pasted CV text cannot be empty.")
    if len(text) > 50000:
        raise HTTPException(status_code=422, detail="Pasted CV text exceeds the 50000 character limit.")
    if not isinstance(session, dict) or not isinstance(session.get("user_id"), str) or not session["user_id"].strip():
        raise HTTPException(status_code=401, detail="Session user is unavailable.")

    cv_id = f"cv_{uuid.uuid4().hex[:8]}"
    document = Document(
        page_content=text,
        metadata={"page": None, "source_type": "pasted_text"},
    )

    try:
        chunks = chunk_documents([document])
        if not isinstance(chunks, list) or not chunks:
            raise ValueError("Pasted CV text produced no searchable chunks")
    except Exception:
        raise HTTPException(status_code=422, detail="Pasted CV text could not be prepared for search.")

    try:
        embedded_chunks = embed_documents(chunks)
        if not isinstance(embedded_chunks, list) or len(embedded_chunks) != len(chunks):
            raise ValueError("CV embedding result is incomplete")
        ensure_cv_collection()
        stored = store_cv_embeddings(
            cv_id,
            session["user_id"],
            embedded_chunks,
            source_type="pasted_text",
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Pasted CV processing is temporarily unavailable.")

    return {
        "cv_id": cv_id,
        "filename": "Pasted CV text",
        "pages": 0,
        "chunks": len(chunks),
        "embeddings": len(embedded_chunks),
        "vector_size": len(embedded_chunks[0]["vector"]),
        "stored": stored,
        "status": "stored",
        "source_type": "pasted_text",
    }

@app.post("/cv/search")
async def cv_search(
    request: CVSearchRequest,
    session: dict = Depends(get_session_from_header),
):
    if not request.cv_id.strip() or not request.query.strip():
        raise HTTPException(status_code=422, detail="CV ID and search query are required.")
    if not isinstance(session, dict) or not isinstance(session.get("user_id"), str) or not session["user_id"].strip():
        raise HTTPException(status_code=401, detail="Session user is unavailable.")

    try:
        query_vector = embed_query(request.query)
        results = search_cv(
            request.cv_id,
            session["user_id"],
            query_vector,
            top_k=3
        )
        if not isinstance(results, list):
            raise ValueError("CV search returned invalid results")
        formatted_results = []
        for result in results:
            payload = getattr(result, "payload", None)
            score = getattr(result, "score", None)
            if not isinstance(payload, dict) or not {"text", "page", "chunk_index"}.issubset(payload):
                raise ValueError("CV search returned invalid result metadata")
            if not isinstance(payload["text"], str) or not isinstance(payload["chunk_index"], int):
                raise ValueError("CV search returned invalid result metadata")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score):
                raise ValueError("CV search returned an invalid score")
            formatted_results.append({
                "text": payload["text"],
                "page": payload["page"],
                "chunk_index": payload["chunk_index"],
                "score": score,
                "source_type": payload.get("source_type", "uploaded_pdf"),
            })
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=503, detail="CV search is temporarily unavailable.")

    return {
        "cv_id": request.cv_id,
        "query": request.query,
        "results": formatted_results,
    }


@app.post(
    "/cv/ask",
    description=(
        "Answer a question from a user's CV with page and passage citations. "
        "CV_RELEVANCE_THRESHOLD optionally sets a minimum Qdrant cosine score; "
        "when unset, no score cutoff is applied because a production cutoff "
        "has not been calibrated for this corpus."
    ),
)
async def cv_ask(
    request: CVSearchRequest,
    session: dict = Depends(get_session_from_header),
):
    if not isinstance(request.cv_id, str) or not request.cv_id.strip():
        raise HTTPException(status_code=422, detail="CV ID is required.")
    if not isinstance(request.query, str) or not request.query.strip():
        raise HTTPException(status_code=422, detail="A question is required.")
    if not isinstance(session, dict) or not isinstance(session.get("user_id"), str) or not session["user_id"].strip():
        raise HTTPException(status_code=401, detail="Session user is unavailable.")

    try:
        result = get_cv_graph().invoke({
            "cv_id": request.cv_id,
            "user_id": session["user_id"],
            "query": request.query.strip(),
        })
    except CVAnswerGenerationError:
        raise HTTPException(status_code=502, detail="CV answer generation returned an invalid response.")
    except Exception:
        raise HTTPException(status_code=503, detail="CV answering is temporarily unavailable.")

    if not isinstance(result, dict):
        raise HTTPException(status_code=503, detail="CV answering is temporarily unavailable.")

    answer = result.get("answer")
    has_relevant_context = result.get("has_relevant_context")
    citations = result.get("citations")
    if (
        not isinstance(answer, str)
        or not answer.strip()
        or not isinstance(has_relevant_context, bool)
        or not isinstance(citations, list)
        or (has_relevant_context and not citations)
        or (not has_relevant_context and citations)
    ):
        raise HTTPException(status_code=502, detail="CV answer generation returned an invalid response.")

    return {
        "cv_id": request.cv_id,
        "question": request.query.strip(),
        "answer": answer,
        "has_relevant_context": has_relevant_context,
        "citations": citations,
    }

