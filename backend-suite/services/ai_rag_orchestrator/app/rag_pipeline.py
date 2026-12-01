"""  # WHY: Document hybrid vector + keyword retrieval architecture | DOES: Explains HNSW cosine + BM25 RRF | HOW: Module docstring | NEXT: Enable postponed annotations.
Hybrid Vector + Lexical RAG Pipeline using pgvector HNSW (cosine distance) + Reciprocal Rank Fusion.
Indexes Telecom 5G SLA manuals, roaming tariff tables, and Insurance underwriting guidelines.
"""  # WHY: Close module docstring | DOES: Ends file header | HOW: Triple quotes | NEXT: Import __future__ annotations.
from __future__ import annotations  # WHY: Postpone type evaluation | DOES: Improves type checking performance | HOW: Compiler directive | NEXT: Import os, dataclass, asyncpg, and genai.

import os  # WHY: Read GEMINI_API_KEY from environment | DOES: Authenticates embedding requests | HOW: os.environ access | NEXT: Import dataclass for typed search results.
from dataclasses import dataclass  # WHY: Represent retrieved KB chunks cleanly | DOES: Creates RetrievedChunk value object | HOW: Decorator | NEXT: Import asyncpg and Google GenAI client.

import asyncpg  # WHY: Query PostgreSQL + pgvector asynchronously | DOES: Executes HNSW cosine & GIN FTS SQL | HOW: asyncpg Pool type | NEXT: Import Google GenAI SDK for query embeddings.
from google import genai  # WHY: Embed queries into 768-dim vectors | DOES: Calls gemini-embedding-2 | HOW: Google GenAI client | NEXT: Define RetrievedChunk dataclass.


@dataclass  # WHY: Give RAG hits strong attributes instead of tuple indices | DOES: Defines chunk schema | HOW: dataclass decorator | NEXT: Declare chunk fields.
class RetrievedChunk:  # WHY: Return structured citations to callers | DOES: Holds ID, domain, title, content, RRF score | HOW: Class definition | NEXT: Declare chunk_id.
    chunk_id: str  # WHY: Uniquely identify KB document chunk | DOES: Enables citation deduplication | HOW: String field | NEXT: Declare domain.
    domain: str  # WHY: Categorize telecom vs insurance vs architecture | DOES: Stores domain tag | HOW: String field | NEXT: Declare title.
    title: str  # WHY: Show human-readable policy manual title | DOES: Populates UI source cards | HOW: String field | NEXT: Declare content.
    content: str  # WHY: Supply raw policy text to LLM prompt | DOES: Grounds LLM answers | HOW: String field | NEXT: Declare fused RRF score.
    score: float  # WHY: Rank relevance across vector + lexical matches | DOES: Holds RRF score | HOW: Float field | NEXT: Implement HybridRAGRetriever class.


class HybridRAGRetriever:  # WHY: Encapsulate embedding + SQL RRF retrieval | DOES: Searches rag_knowledge_chunks table | HOW: Uses injected asyncpg pool | NEXT: Define __init__ storing pool and GenAI client.
    def __init__(self, pg_pool: asyncpg.Pool) -> None:  # WHY: Accept shared DB pool via dependency injection | DOES: Avoids opening new DB connections | HOW: Constructor | NEXT: Store pool attribute.
        self.pg_pool = pg_pool  # WHY: Retain pool for async queries | DOES: Saves reference on instance | HOW: Attribute assignment | NEXT: Initialize GenAI client for embeddings.
        self.gemini = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))  # WHY: Reuse HTTP session for embeddings | DOES: Creates GenAI client from env secret | HOW: Safe .get() lookup | NEXT: Write embed_query helper.

    def embed_query(self, query: str) -> list[float]:  # WHY: Convert text query into semantic vector | DOES: Returns 768 floats for pgvector | HOW: Calls gemini-embedding-2 | NEXT: Call models.embed_content.
        result = self.gemini.models.embed_content(  # WHY: Request dense vector representation | DOES: Embeds query text | HOW: GenAI embedding API | NEXT: Select embedding model.
            model="gemini-embedding-2",  # WHY: Match 768-dim vector column in Postgres | DOES: Uses consistent embedding space | HOW: Model name | NEXT: Pass query text.
            contents=query,  # WHY: Text to embed | DOES: Sends operator query string | HOW: SDK parameter | NEXT: Close embed_content call.
        )  # WHY: End embedding request | DOES: Returns EmbedContentResponse | HOW: Synchronous SDK call | NEXT: Extract float list from first embedding.
        return list(result.embeddings[0].values)  # WHY: Convert SDK sequence to plain Python list | DOES: Returns vector floats | HOW: list() conversion | NEXT: Write async search() combining pgvector + FTS.

    async def search(self, query: str, domain: str | None = None, top_k: int = 4) -> list[RetrievedChunk]:  # WHY: Perform hybrid semantic + keyword search | DOES: Queries HNSW cosine + GIN FTS with RRF | HOW: Async method returning top_k chunks | NEXT: Embed the incoming query string.
        vector = self.embed_query(query)  # WHY: Compute query vector for semantic similarity | DOES: Gets 768-dim embedding | HOW: Calls self.embed_query | NEXT: Format vector as pgvector literal string '[0.123,...]'.
        vector_literal = "[" + ",".join(f"{x:.6f}" for x in vector) + "]"  # WHY: pgvector $1::vector accepts bracketed float string | DOES: Serializes floats to Postgres vector syntax | HOW: 6-decimal formatting + join | NEXT: Define SQL CTE query performing HNSW + FTS + Reciprocal Rank Fusion.

        # Guide to the SQL CTEs below:
        # 1) vector_hits: uses pgvector <=> cosine distance on HNSW index for top 12 semantic matches + ROW_NUMBER() rank.
        # 2) lexical_hits: uses PostgreSQL GIN tsvector/plainto_tsquery for top 12 exact keyword matches + ROW_NUMBER() rank.
        # 3) Final SELECT: fuses ranks with Reciprocal Rank Fusion: 1/(60 + vec_rank) + 1/(60 + lex_rank) and returns top $4.
        sql = """
        WITH vector_hits AS (
            SELECT chunk_id, domain, title, content,
                   1 - (embedding <=> $1::vector) AS vec_score,
                   ROW_NUMBER() OVER (ORDER BY embedding <=> $1::vector) AS vec_rank
            FROM rag_knowledge_chunks
            WHERE ($2::text IS NULL OR domain = $2)
            ORDER BY embedding <=> $1::vector
            LIMIT 12
        ),
        lexical_hits AS (
            SELECT chunk_id,
                   ts_rank_cd(to_tsvector('english', content), plainto_tsquery('english', $3)) AS lex_score,
                   ROW_NUMBER() OVER (
                       ORDER BY ts_rank_cd(to_tsvector('english', content), plainto_tsquery('english', $3)) DESC
                   ) AS lex_rank
            FROM rag_knowledge_chunks
            WHERE ($2::text IS NULL OR domain = $2)
              AND to_tsvector('english', content) @@ plainto_tsquery('english', $3)
            LIMIT 12
        )
        SELECT v.chunk_id, v.domain, v.title, v.content,
               (1.0 / (60 + v.vec_rank)) + COALESCE(1.0 / (60 + l.lex_rank), 0.0) AS rrf_score
        FROM vector_hits v
        LEFT JOIN lexical_hits l ON v.chunk_id = l.chunk_id
        ORDER BY rrf_score DESC
        LIMIT $4;
        """  # WHY: Close parameterized SQL string | DOES: Safely uses $1..$4 bind params against SQLi | HOW: Multi-line string | NEXT: Acquire a pooled Postgres connection and execute SQL.
        async with self.pg_pool.acquire() as conn:  # WHY: Borrow a connection safely | DOES: Releases socket back to pool automatically | HOW: Async context manager | NEXT: Fetch rows using parameterized arguments.
            rows = await conn.fetch(sql, vector_literal, domain, query, top_k)  # WHY: Execute query with bind parameters | DOES: Prevents SQL injection and returns asyncpg Records | HOW: Positional $1-$4 args | NEXT: Map raw DB rows to RetrievedChunk objects.

        return [  # WHY: Return clean typed dataclasses to API layer | DOES: Converts asyncpg Records into RetrievedChunk list | HOW: List comprehension | NEXT: Construct each RetrievedChunk.
            RetrievedChunk(  # WHY: Create typed result item | DOES: Populates chunk fields | HOW: Dataclass constructor | NEXT: Map chunk_id column.
                chunk_id=r["chunk_id"],  # WHY: Copy unique chunk key | DOES: Sets chunk_id | HOW: Dict-style Record lookup | NEXT: Map domain column.
                domain=r["domain"],  # WHY: Copy domain tag | DOES: Sets domain | HOW: Record lookup | NEXT: Map title column.
                title=r["title"],  # WHY: Copy manual title | DOES: Sets title | HOW: Record lookup | NEXT: Map content column.
                content=r["content"],  # WHY: Copy policy text | DOES: Sets content | HOW: Record lookup | NEXT: Convert RRF numeric to Python float.
                score=float(r["rrf_score"]),  # WHY: Ensure JSON-serializable float | DOES: Casts Postgres Decimal/float to float | HOW: float() cast | NEXT: Close RetrievedChunk call.
            )  # WHY: Finish item mapping | DOES: Appends to list | HOW: Comprehension element | NEXT: Iterate over remaining rows.
            for r in rows  # WHY: Transform all top_k records | DOES: Loops over DB result set | HOW: Comprehension iterator | NEXT: Close list and end search().
        ]  # WHY: End search method | DOES: Returns ranked RAG chunks | HOW: Closing bracket | NEXT: End of rag_pipeline.py.
