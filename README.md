# AI Career Intelligence Platform

An AI-powered career intelligence platform that combines agentic workflows, job discovery, CV intelligence and Retrieval-Augmented Generation (RAG) to help users make more informed career decisions.

The platform uses specialized AI agents to interpret user intent, route requests to appropriate tools and support career-related workflows. Its CV intelligence module ingests documents, generates embeddings, retrieves relevant information from a vector database and produces context-grounded responses.

## Table of Contents

- [Overview](#overview)
- [Try the Application](#try-the-application)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Core Features](#core-features)
- [System Workflows](#system-workflows)
- [CV Intelligence and RAG](#cv-intelligence-and-rag)
- [RAG Evaluation](#rag-evaluation)
- [API Capabilities](#api-capabilities)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Configuration](#configuration)
- [Testing](#testing)
- [Deployment](#deployment)
- [Security and Data Handling](#security-and-data-handling)
- [Known Limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Repositories](#repositories)
- [Author](#author)

---

## Overview

The AI Career Intelligence Platform explores how LLMs, RAG and agentic architectures can be applied to practical career-related problems.

Rather than relying on a single conversational prompt, the backend uses intent detection and specialized agents to determine which workflow should handle a request.

### Key capabilities

- **Agentic job intelligence:** Detect user intent and route requests to specialized agents.
- **Job discovery:** Search external job sources using relevant filters.
- **Career insights:** Support career-related analysis and recommendations.
- **CV intelligence:** Ingest CV documents and retrieve relevant information through semantic search.
- **Context-grounded Q&A:** Generate responses using retrieved CV content.
- **RAG evaluation:** Measure retrieval performance using established information retrieval metrics.

### Engineering objectives

The project focuses on practical AI engineering concerns:

- LLM integration and orchestration.
- Tool routing and structured workflows.
- Document ingestion and preprocessing.
- Embedding generation and vector search.
- Retrieval quality and answer grounding.
- API design, validation and error handling.
- Testing and evaluation of AI components.

---

## Try the Application

| Component | Link |
|---|---|
| Backend API documentation | [Live Swagger UI](https://ai-job-assistant-api-0u33.onrender.com/docs) |
| Backend source code | [GitHub Repository](https://github.com/subodhin/rag-job-intelligence-system) |

**Frontend:** Run the Next.js application locally using the instructions in [Getting Started](#getting-started).

A public frontend application link can be added here after deployment.

---

## Architecture

The platform separates the frontend, backend orchestration layer, AI services, external integrations and persistence components.

![AI Career Intelligence Platform Architecture](architecture_mvp4.png)

### Main components

| Component | Responsibility |
|---|---|
| Next.js frontend | User interface and interaction with backend APIs |
| FastAPI backend | API layer, validation and request handling |
| Intent detection | Identifies the user's request category |
| Agent orchestration | Routes requests to specialized workflows |
| Groq | LLM-based intent detection and response generation |
| Gemini Embeddings | Converts CV content and queries into vector representations |
| Qdrant | Stores and retrieves vector embeddings |
| PostgreSQL / Neon | Relational data persistence |
| External job APIs | Provide job listing data |
| MCP integration | Supports tool-oriented integration workflows |

---

## Technology Stack

| Category | Technologies |
|---|---|
| Backend | Python, FastAPI |
| AI orchestration | LangChain, LangGraph |
| LLM integration | Groq |
| Embeddings | Google Gemini `gemini-embedding-001` |
| Vector database | Qdrant |
| Relational database | PostgreSQL, Neon |
| Frontend | Next.js, React, TypeScript |
| UI components | Ant Design |
| Integration | External Job APIs, MCP |
| Containerization | Docker |
| Backend deployment | Render |
| Frontend deployment target | Vercel |

---

## Core Features

### 1. Agentic Job Intelligence

The platform uses LLM-based intent detection to identify the type of request and route it to an appropriate workflow.

Implemented capabilities include:

- Intent classification using Groq.
- Specialized agent routing.
- Bounded retries for intent detection.
- Fallback handling for unknown intents.
- General conversational intent handling.
- Input validation and predictable response structures.

The intent detection process uses a maximum of three attempts before falling back to an unknown intent.

### Specialized agents

| Agent | Responsibility |
|---|---|
| Job Search Agent | Handles job discovery requests |
| Skill Gap Agent | Supports skill-gap analysis |
| Action Agent | Handles job-related actions |
| Insights Agent | Supports career intelligence workflows |

### 2. Job Discovery

The platform integrates two external job APIs to retrieve job opportunities.

Implemented functionality includes:

- Job listing retrieval.
- Location filtering.
- Employment type filtering.
- Language filtering.
- Job discovery through the conversational interface.

### 3. AI Chat Assistant

The conversational interface provides a unified entry point for career-related requests.

The backend interprets the user's intent and directs the request to the appropriate workflow rather than treating every request as a generic LLM conversation.

### 4. CV Ingestion

The CV intelligence module supports:

- PDF upload.
- Pasted CV text ingestion.
- PDF text extraction.
- Text preprocessing.
- Document chunking.
- Embedding generation.
- Vector storage in Qdrant.

Extracted document content is associated with metadata to support retrieval and source identification.

### 5. Semantic Search

CV content is converted into embeddings and stored in Qdrant.

Semantic search retrieves relevant passages based on the meaning of a query rather than relying exclusively on keyword matching.

The retrieval process supports filtering using CV and user identifiers supplied by the application.

### 6. Context-Grounded CV Question Answering

The CV question-answering workflow uses LangGraph to coordinate retrieval and response generation.

The workflow:

1. Receives a user question.
2. Generates a query embedding.
3. Retrieves relevant CV passages from Qdrant.
4. Constructs context from retrieved passages.
5. Sends the question and context to Groq.
6. Validates the generated response structure.
7. Returns the answer with source references.

If relevant context is not retrieved, the workflow can skip the LLM generation step.

Source references are assembled from retrieved document metadata rather than generated independently by the LLM.

---

## System Workflows

### Agentic Request Processing

```text
User Request
     |
     v
FastAPI Backend
     |
     v
Intent Detection (Groq)
     |
     v
Intent Classification
     |
     v
Agent / Tool Routing
     |
     +--------------------+
     |          |         |
     v          v         v
 Job Search  Skill Gap  Action / Insights
     |          |         |
     +--------------------+
                |
                v
        Structured Response
                |
                v
             Frontend
```

### CV Ingestion and Retrieval

```text
CV Upload / Pasted Text
          |
          v
    Document Extraction
          |
          v
     Text Processing
          |
          v
       Chunking
          |
          v
   Gemini Embeddings
          |
          v
       Qdrant
          |
          v
       Retrieval
          |
          v
   Context Construction
          |
          v
     Groq Generation
          |
          v
   Answer + Source References
```

---

## CV Intelligence and RAG

The CV intelligence module implements a document-based RAG workflow.

### Ingestion pipeline

The ingestion pipeline performs the following operations:

1. Accepts a PDF document or pasted CV text.
2. Extracts available text.
3. Processes the extracted content.
4. Splits the content into chunks.
5. Generates embeddings using Gemini.
6. Stores vectors and associated metadata in Qdrant.

### Vector configuration

| Setting | Value |
|---|---|
| Vector database | Qdrant |
| Collection | `cv_documents` |
| Embedding model | `gemini-embedding-001` |
| Vector dimensions | 768 |
| Distance metric | Cosine similarity |

### Stored metadata

The Qdrant payload includes fields such as:

| Field | Purpose |
|---|---|
| `cv_id` | Identifies the CV |
| `user_id` | Associates the document with an application user |
| `text` | Stores the retrieved text chunk |
| `page` | Tracks the source page |
| `chunk_index` | Identifies the chunk |
| `source_type` | Identifies the ingestion source |

### Retrieval workflow

When a user submits a question:

- The query is embedded using the configured Gemini embedding model.
- Qdrant performs semantic similarity search.
- Retrieval is filtered using the CV and user identifiers supplied by the application.
- Relevant passages are assembled into context.
- Groq generates a response using the retrieved context.
- Source references are returned with the answer.

### Grounding and hallucination control

The workflow includes several safeguards:

- Retrieved CV passages are treated as untrusted context.
- The generation prompt instructs the model to answer using the supplied context.
- Missing information should not be invented.
- Source references are constructed from retrieved metadata.
- The generation step can be skipped when no relevant context is available.

**Example validation scenario**

Question: What is the candidate's current salary?

Expected behaviour: If the uploaded CV does not contain salary information, the system should communicate that the available document does not provide sufficient information instead of inventing a salary.

---

## RAG Evaluation

A separate evaluation module measures retrieval performance using a labelled CV question dataset.

### Evaluation components

| Metric | Purpose |
|---|---|
| Recall@K | Measures how many relevant chunks are retrieved within the top K results |
| Precision@K | Measures the proportion of retrieved chunks that are relevant |
| Mean Reciprocal Rank (MRR) | Measures the ranking position of the first relevant result |
| Hit Rate@K | Measures whether at least one relevant chunk appears in the top K results |

### Evaluation structure

```text
evaluation/
├── datasets/
│   └── cv_rag_eval.json
├── metrics.py
├── evaluate_retrieval.py
├── README.md
```

### Run the evaluation

From the backend project directory:

```bash
python -m evaluation.evaluate_retrieval \
  --cv-id <CV_ID> \
  --user-id <USER_ID>
```

The evaluation runner:

1. Loads the labelled evaluation dataset.
2. Generates query embeddings.
3. Executes semantic retrieval against Qdrant.
4. Applies CV and user filters.
5. Calculates retrieval metrics.
6. Produces evaluation output.
7. Supports verbose retrieval diagnostics.

### Evaluation considerations

Retrieval metrics depend on the quality of the evaluation dataset and its relevance labels.

Expected chunk identifiers must correspond to the actual indexed document chunks. Changes to document chunking can invalidate existing labels.

The evaluation framework also includes basic answer checks for:

- Non-empty generated answers.
- Expected-fact substring coverage.
- Citation references corresponding to retrieved chunk identifiers.

These answer checks are heuristic validation methods, not a complete semantic grounding evaluation.

---

## API Capabilities

The backend exposes REST APIs through FastAPI.

The following table describes the main application capabilities. Refer to the live Swagger documentation for the current endpoint paths, request schemas and response models.

| Capability | Description |
|---|---|
| Chat | Handles conversational career-related requests |
| Intent Detection | Identifies the user's request category |
| Job Search | Retrieves job opportunities |
| Skill Gap Analysis | Supports skill-gap analysis |
| Job Actions | Handles job-related actions |
| Career Insights | Provides career-related insights |
| CV Upload | Accepts CV documents |
| CV Paste | Accepts pasted CV content |
| CV Search | Retrieves relevant CV passages |
| CV Ask | Answers questions using retrieved CV context |

### CV API endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/cv/upload` | POST | Uploads and processes a CV PDF |
| `/cv/paste` | POST | Processes pasted CV text |
| `/cv/search` | POST | Performs semantic retrieval |
| `/cv/ask` | POST | Executes the CV question-answering workflow |

**API documentation:** [Open Swagger UI](https://ai-job-assistant-api-0u33.onrender.com/docs)

---

## Project Structure

The following illustrates the main backend and frontend project organization.

```text
ai-career-intelligence-platform/
│
├── backend/
│   ├── app/
│   │   ├── agents/
│   │   ├── ai/
│   │   ├── services/
│   │   └── main.py
│   │
│   ├── evaluation/
│   │   ├── datasets/
│   │   ├── metrics.py
│   │   ├── evaluate_retrieval.py
│   │   └── README.md
│   │
│   ├── tests/
│   ├
