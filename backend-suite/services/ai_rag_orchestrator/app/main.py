"""  # WHY: Module docstring opens API documentation | DOES: Describes this microservice | HOW: Python stores this in __doc__ | NEXT: Enable modern type hints with __future__.
AI RAG & Multi-LLM Orchestrator Service (deployed on EKS NVIDIA A10G GPU nodes).
Exposes hybrid pgvector + BM25 RRF retrieval and tool-calling agent endpoints.
"""  # WHY: Closes module docstring | DOES: Ends file summary | HOW: Triple-quote delimiter | NEXT: Import future annotations before any other imports.
from __future__ import annotations  # WHY: Enable postponed type evaluation | DOES: Treats annotations as strings at runtime | HOW: Compiler directive (must precede normal imports) | NEXT: Import standard-library OS, lifespan, and typing helpers.

import os  # WHY: Read environment variables | DOES: Accesses POSTGRES_DSN and API keys | HOW: Interfaces with OS env dict | NEXT: Import asynccontextmanager for app startup/shutdown hooks.
from contextlib import asynccontextmanager  # WHY: Manage async startup & teardown cleanly | DOES: Wraps FastAPI lifespan generator | HOW: Runs code before and after yield | NEXT: Import Literal to restrict allowed string enum values.
from typing import Literal  # WHY: Constrain string choices at type/validation time | DOES: Restricts domain & provider fields | HOW: Pydantic reads Literal options | NEXT: Import third-party DB, FastAPI, Pydantic, and GenAI SDKs.

import asyncpg  # WHY: High-speed async PostgreSQL driver | DOES: Pools DB connections for pgvector queries | HOW: Uses Cython binary protocol | NEXT: Import FastAPI web framework and HTTPException error type.
from fastapi import FastAPI, HTTPException  # WHY: Build async REST microservice | DOES: Routes requests and returns 503 errors | HOW: ASGI app + Starlette routing | NEXT: Import Pydantic BaseModel and Field for input validation.
from pydantic import BaseModel, Field  # WHY: Enforce strict request schemas | DOES: Validates JSON body before handler runs | HOW: Type-checked model parsing | NEXT: Import Google GenAI SDK and internal app modules.

from google import genai  # WHY: Official Google Gemini SDK | DOES: Instantiates client for tool-calling agent | HOW: Calls Gemini REST/gRPC API | NEXT: Import local agent, RAG retriever, and multi-LLM router modules.

from .agents import run_agent_turn  # WHY: Reuse grounded SQL tool-calling loop | DOES: Executes multi-turn tool calls | HOW: Relative import from same package | NEXT: Import HybridRAGRetriever for pgvector + FTS search.
from .rag_pipeline import HybridRAGRetriever  # WHY: Encapsulate vector + BM25 search | DOES: Queries PostgreSQL pgvector HNSW index | HOW: Relative package import | NEXT: Import MultiLLMRouter for failover text generation.
from .router import MultiLLMRouter  # WHY: Prevent single-LLM vendor outage | DOES: Fails over across Gemini/OpenAI/Claude | HOW: Relative package import | NEXT: Declare module-level shared state singletons.

pool: asyncpg.Pool | None = None  # WHY: Hold shared DB pool across requests | DOES: Initializes as None until startup | HOW: Avoids creating connections per HTTP call | NEXT: Declare retriever singleton initialized from pool.
retriever: HybridRAGRetriever | None = None  # WHY: Hold shared RAG search object | DOES: Stores pgvector query helper | HOW: Bound during FastAPI lifespan startup | NEXT: Instantiate stateless multi-provider LLM router.
llm_router = MultiLLMRouter()  # WHY: Share API clients & failover order | DOES: Initializes Gemini/OpenAI/Claude clients | HOW: Reads keys from env vars | NEXT: Declare Gemini client singleton for tool-calling endpoint.
gemini_agent_client: genai.Client | None = None  # WHY: Hold dedicated GenAI client for agents | DOES: Set during lifespan startup | HOW: Reads GEMINI_API_KEY once | NEXT: Define lifespan function to initialize and close resources.


@asynccontextmanager  # WHY: Convert async generator into context manager | DOES: Hooks into FastAPI startup/shutdown | HOW: Decorator wraps lifespan(_) | NEXT: Write async lifespan function taking the FastAPI app.
async def lifespan(_: FastAPI):  # WHY: Manage DB pool lifecycle safely | DOES: Opens pool on boot, closes on exit | HOW: FastAPI runs up to yield, then resumes on shutdown | NEXT: Reference module globals we will populate.
    global pool, retriever, gemini_agent_client  # WHY: Reassign module-level variables | DOES: Avoids creating shadowed local vars | HOW: Python global declaration | NEXT: Create asyncpg connection pool to PgBouncer/Postgres.
    pool = await asyncpg.create_pool(  # WHY: Pool Postgres connections for concurrency | DOES: Pre-warms 4-20 reusable sockets | HOW: Awaits asyncpg TCP + auth handshake | NEXT: Pass DSN and min/max pool limits.
        dsn=os.getenv("POSTGRES_DSN", "postgresql://telcosure_app:secret@pgbouncer:6432/telcosure"),  # WHY: Read DB URL from env with compose default | DOES: Targets PgBouncer port 6432 | HOW: os.getenv lookup | NEXT: Set minimum warm connection count.
        min_size=4,  # WHY: Eliminate cold-start query latency | DOES: Keeps 4 sockets open constantly | HOW: asyncpg pool parameter | NEXT: Cap max connections to protect Postgres.
        max_size=20,  # WHY: Prevent exhausting Postgres connection slots | DOES: Caps concurrent DB connections at 20 | HOW: asyncpg pool parameter | NEXT: Close create_pool call.
    )  # WHY: Finish pool creation | DOES: Assigns live Pool object | HOW: End of awaited call | NEXT: Wire HybridRAGRetriever with the live pool.
    retriever = HybridRAGRetriever(pool)  # WHY: Inject DB dependency into retriever | DOES: Enables pgvector + FTS queries | HOW: Constructor stores pool reference | NEXT: Create Gemini SDK client from server env secret.
    gemini_agent_client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))  # WHY: Initialize GenAI client once | DOES: Reads GEMINI_API_KEY safely | HOW: Avoids re-creating HTTP pools per call | NEXT: Yield control so FastAPI starts serving HTTP requests.
    yield  # WHY: Hand execution to FastAPI request loop | DOES: Keeps server running until SIGTERM | HOW: Context manager suspension point | NEXT: Clean up DB pool after server stops.
    if pool:  # WHY: Guard against startup failure where pool is None | DOES: Checks pool exists before closing | HOW: Truthiness check | NEXT: Gracefully close all pooled Postgres sockets.
        await pool.close()  # WHY: Prevent leaked DB connections on shutdown | DOES: Drains and closes asyncpg sockets | HOW: Awaits pool teardown | NEXT: Instantiate the FastAPI app with lifespan attached.


app = FastAPI(title="TelcoSure AI RAG Orchestrator", version="2.4.0", lifespan=lifespan)  # WHY: Create ASGI HTTP service | DOES: Registers OpenAPI metadata and lifespan | HOW: FastAPI constructor | NEXT: Define request body schema for RAG and agent endpoints.


class RagQueryRequest(BaseModel):  # WHY: Validate & document incoming JSON payloads | DOES: Rejects malformed queries with HTTP 422 | HOW: Subclasses Pydantic BaseModel | NEXT: Define query text constraints.
    query: str = Field(min_length=3, max_length=2000)  # WHY: Block empty or prompt-flooding strings | DOES: Enforces 3..2000 character query length | HOW: Pydantic Field validation | NEXT: Add optional domain filter field.
    domain: Literal["telecom", "insurance", "architecture"] | None = None  # WHY: Scope RAG retrieval to one domain | DOES: Allows None or 3 known domains | HOW: Union with Literal enum | NEXT: Add preferred LLM provider choice.
    preferred_provider: Literal["gemini", "openai", "claude"] = "gemini"  # WHY: Let caller hint primary model | DOES: Defaults to gemini if omitted | HOW: Literal enum default | NEXT: Add top_k chunk count limit.
    top_k: int = Field(default=4, ge=1, le=10)  # WHY: Bound context window size & DB cost | DOES: Restricts retrieved chunks to 1..10 | HOW: Field bounds ge/le | NEXT: Add Kubernetes /healthz probe route.


@app.get("/healthz")  # WHY: Expose liveness endpoint for EKS/Docker | DOES: Maps HTTP GET /healthz to handler | HOW: FastAPI route decorator | NEXT: Write async handler returning status JSON.
async def healthz() -> dict[str, str]:  # WHY: Fast non-blocking health response | DOES: Returns service identity | HOW: Async function serialized to JSON | NEXT: Return status dictionary.
    return {"status": "ok", "service": "ai-rag-orchestrator"}  # WHY: Confirm process responsiveness | DOES: Sends HTTP 200 JSON payload | HOW: FastAPI auto-serializes dict | NEXT: Implement POST /rag/query endpoint.


@app.post("/rag/query")  # WHY: Expose hybrid RAG endpoint | DOES: Maps POST /rag/query to query_rag | HOW: FastAPI POST decorator | NEXT: Define handler taking validated RagQueryRequest.
async def query_rag(req: RagQueryRequest):  # WHY: Run retrieval + LLM synthesis | DOES: Searches pgvector and generates grounded answer | HOW: FastAPI parses body into req | NEXT: Verify retriever initialized during lifespan.
    if not retriever:  # WHY: Fail safely if lifespan hasn't initialized | DOES: Checks retriever singleton | HOW: Guard clause | NEXT: Return HTTP 503 Service Unavailable.
        raise HTTPException(status_code=503, detail="RAG retriever not initialized")  # WHY: Signal Kubernetes/ALB not ready | DOES: Aborts request with 503 | HOW: FastAPI exception handler | NEXT: Run hybrid vector + lexical search.
    chunks = await retriever.search(req.query, domain=req.domain, top_k=req.top_k)  # WHY: Ground LLM in domain facts | DOES: Fetches top-K RRF-ranked chunks | HOW: Awaits asyncpg pgvector query | NEXT: Format retrieved chunks into numbered citations.
    context = "\n\n".join(f"[{i + 1}] {c.title}: {c.content}" for i, c in enumerate(chunks))  # WHY: Build prompt context with [1], [2] tags | DOES: Joins chunks with blank lines | HOW: Generator expression + enumerate | NEXT: Call MultiLLMRouter to synthesize answer.
    resp = await llm_router.generate(  # WHY: Generate answer with automatic failover | DOES: Calls Gemini/OpenAI/Claude | HOW: Awaits async router.generate | NEXT: Supply combined RAG prompt and system instruction.
        prompt=f"Context:\n{context}\n\nQuestion:\n{req.query}",  # WHY: Give model retrieved evidence + question | DOES: Prevents ungrounded answers | HOW: f-string interpolation | NEXT: Instruct model to cite sources strictly.
        system_instruction="Cite retrieved sources with [1], [2] and keep answers concise and factual.",  # WHY: Enforce citation discipline | DOES: Guides LLM response format | HOW: System prompt parameter | NEXT: Pass caller's preferred LLM provider.
        preferred=req.preferred_provider,  # WHY: Respect caller's provider preference | DOES: Sets first provider in failover chain | HOW: Keyword argument | NEXT: Close generate() call.
    )  # WHY: End LLM invocation | DOES: Receives LLMResponse dataclass | HOW: Awaits network call | NEXT: Return structured JSON with model metadata and citations.
    return {  # WHY: Expose transparent provenance to UI/clients | DOES: Builds HTTP 200 JSON response | HOW: Python dict literal | NEXT: Include provider name.
        "provider": resp.provider,  # WHY: Show which provider actually answered | DOES: Reveals failover if primary errored | HOW: Reads LLMResponse.provider | NEXT: Include exact model ID.
        "model": resp.model,  # WHY: Audit exact model version used | DOES: Records e.g. gemini-4-hydrogen | HOW: Reads LLMResponse.model | NEXT: Include synthesized answer text.
        "answer": resp.text,  # WHY: Deliver grounded response to caller | DOES: Returns generated prose | HOW: Reads LLMResponse.text | NEXT: Include ranked source metadata.
        "sources": [{"chunk_id": c.chunk_id, "title": c.title, "score": c.score} for c in chunks],  # WHY: Let clients verify RRF retrieval scores | DOES: Maps chunks to JSON list | HOW: List comprehension | NEXT: Close return dict and add tool-calling agent route.
    }  # WHY: End /rag/query response | DOES: Sends JSON to client | HOW: FastAPI serializes dict | NEXT: Define POST /agent/adjudicate endpoint.


@app.post("/agent/adjudicate")  # WHY: Expose multi-turn SQL tool-calling agent | DOES: Maps POST /agent/adjudicate | HOW: FastAPI POST decorator | NEXT: Define handler sharing RagQueryRequest schema.
async def run_adjudication_agent(req: RagQueryRequest):  # WHY: Combine RAG context with live DB lookups | DOES: Runs Gemini tool loop against Postgres | HOW: Async FastAPI route | NEXT: Check all three singletons are initialized.
    if not retriever or not pool or not gemini_agent_client:  # WHY: Prevent NullPointer/AttributeError crashes | DOES: Verifies retriever, pool, and client | HOW: Boolean guard | NEXT: Return 503 if service is warming up or shutting down.
        raise HTTPException(status_code=503, detail="AI orchestrator not initialized")  # WHY: Trigger ALB/K8s retry on unready pod | DOES: Raises HTTP 503 | HOW: FastAPI HTTPException | NEXT: Retrieve RAG policy chunks first.
    chunks = await retriever.search(req.query, domain=req.domain, top_k=req.top_k)  # WHY: Supply domain rules alongside SQL tools | DOES: Fetches relevant policy manuals | HOW: Awaits HybridRAGRetriever.search | NEXT: Format retrieved chunks as numbered context.
    context = "\n\n".join(f"[{i + 1}] {c.title}: {c.content}" for i, c in enumerate(chunks))  # WHY: Ground tool decisions in SLA/SIU rubrics | DOES: Formats context string | HOW: f-string + join | NEXT: Execute Gemini function-calling turn.
    result = await run_agent_turn(gemini_agent_client, pool, req.query, context)  # WHY: Let model query live CDR/policy rows | DOES: Runs SQL tools and synthesizes answer | HOW: Awaits agents.run_agent_turn | NEXT: Return answer, tool trace, and RAG sources.
    return {  # WHY: Merge agent output with source citations | DOES: Builds JSON payload | HOW: Dict unpacking | NEXT: Spread result keys (answer, tool_calls).
        **result,  # WHY: Preserve answer and tool_calls trace | DOES: Copies keys from run_agent_turn | HOW: Python dict unpack operator | NEXT: Append retrieved KB sources.
        "sources": [{"chunk_id": c.chunk_id, "title": c.title, "score": c.score} for c in chunks],  # WHY: Provide full auditability for decisions | DOES: Attaches source chunk IDs & scores | HOW: List comprehension | NEXT: End handler.
    }  # WHY: Close return dictionary | DOES: Completes HTTP 200 response | HOW: End of function | NEXT: No more endpoints in main.py.
