"""
Automated Unit Tests for AI RAG Orchestrator (`router.py`, `rag_pipeline.py`, `agents.py`).
Loads `services/ai_rag_orchestrator/app/*` via an isolated package alias so `app.*` never collides with `fastapi_gateway/app` during test discovery!
Run: python3 -m unittest discover -s backend-suite/tests -p "test_*.py" -v
"""  # WHY: Tests MultiLLMRouter multi-provider failover, pgvector RRF SQL retrieval, and Gemini multi-turn SQL tool dispatch! | DOES: Validates AI RAG & Agent modules cleanly without live Gemini/OpenAI/Anthropic keys. | HOW: Loads modules under isolated `ai_rag_app` namespace + `test_support` shims. | NEXT: Enable postponed annotations and import `importlib`, `sys`, `types`, and `unittest`.
from __future__ import annotations  # WHY: Keep annotations lazy. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import `importlib.util`, `pathlib`, `sys`, `types`, `unittest`, and mocks.

import importlib.util  # WHY: Loads `ai_rag_orchestrator/app` under an isolated package name avoiding `sys.modules["app"]` conflict with FastAPI! | DOES: Imports `importlib.util`. | HOW: Uses `spec_from_file_location`. | NEXT: Import `pathlib`, `sys`, `types`, `unittest`, and `AsyncMock`/`MagicMock`.
import pathlib  # WHY: Builds absolute module paths reliably from `ROOT`. | DOES: Imports `pathlib`. | HOW: Path join. | NEXT: Import `sys` and `types`.
import sys  # WHY: Registers the isolated `ai_rag_app` namespace cleanly. | DOES: Imports `sys`. | HOW: Registers modules. | NEXT: Import `types` and `unittest`.
import types  # WHY: Creates parent namespace module and tool-call response fakes. | DOES: Imports `types`. | HOW: Uses `ModuleType` and `SimpleNamespace`. | NEXT: Import `unittest` and `unittest.mock`.
import unittest  # WHY: Standard Python test framework. | DOES: Imports `unittest`. | HOW: `IsolatedAsyncioTestCase`. | NEXT: Import `AsyncMock` and `MagicMock`.
from unittest.mock import AsyncMock, MagicMock  # WHY: Simulates LLM SDKs and `asyncpg` pools cleanly. | DOES: Imports mock classes. | HOW: `unittest.mock`. | NEXT: Install shims via `test_support`.

from test_support import DummyAsyncPool, DummyPGConnection, ROOT, install_missing_shims  # WHY: Installs missing `google.genai`, `openai`, `anthropic`, and `asyncpg` shims. | DOES: Imports harness helpers. | HOW: Import from `test_support`. | NEXT: Call `install_missing_shims()`.

install_missing_shims()  # WHY: Ensures AI SDKs and `asyncpg` resolve cleanly locally. | DOES: Installs missing third-party shims. | HOW: Function call. | NEXT: Load `router`, `rag_pipeline`, and `agents` cleanly from `services/ai_rag_orchestrator/app/`.


def _load_ai_module(mod_name: str):  # WHY: Loads exact `ai_rag_orchestrator/app/{mod_name}.py` cleanly even if `fastapi_gateway`'s `app` is already in `sys.modules`! | DOES: Loads and returns module `ai_rag_app.{mod_name}`. | HOW: `importlib.util.spec_from_file_location`. | NEXT: Target file path under `ai_rag_orchestrator/app`.
    file_path = ROOT / "services" / "ai_rag_orchestrator" / "app" / f"{mod_name}.py"  # WHY: Resolves source `.py` path. | DOES: Computes path. | HOW: `pathlib.Path` join. | NEXT: Create module spec and execute cleanly.
    full_name = f"ai_rag_app_{mod_name}"  # WHY: Unique `sys.modules` name isolates package state. | DOES: Builds module name. | HOW: f-string. | NEXT: Load spec and exec module.
    if full_name in sys.modules:  # WHY: Returns cached module on repeated imports. | DOES: Avoids re-executing module file. | HOW: Cache hit. | NEXT: Return cached module.
        return sys.modules[full_name]  # WHY: Fast return. | DOES: Returns loaded module. | HOW: Dict lookup. | NEXT: Spec and load module.
    spec = importlib.util.spec_from_file_location(full_name, file_path)  # WHY: Builds import spec directly from file path. | DOES: Creates `ModuleSpec`. | HOW: `spec_from_file_location`. | NEXT: Assert spec + loader non-null and exec module.
    assert spec and spec.loader  # WHY: Guarantees path resolved cleanly. | DOES: Narrows Optional types. | HOW: `assert`. | NEXT: Instantiate and execute module.
    mod = importlib.util.module_from_spec(spec)  # WHY: Creates module object. | DOES: Allocates module. | HOW: `module_from_spec`. | NEXT: Register before executing.
    sys.modules[full_name] = mod  # WHY: Registers module cleanly. | DOES: Stores in `sys.modules`. | HOW: Dict assignment. | NEXT: Execute module bytecode.
    spec.loader.exec_module(mod)  # WHY: Evaluates module classes & functions. | DOES: Loads module attributes. | HOW: `exec_module`. | NEXT: Return loaded module.
    return mod  # WHY: Returns ready module handle. | DOES: Returns `mod`. | HOW: Return statement. | NEXT: Load `router`, `rag_pipeline`, and `agents`.


ai_router = _load_ai_module("router")  # WHY: Loads `MultiLLMRouter` & `LLMResponse`. | DOES: Binds `ai_router`. | HOW: `_load_ai_module`. | NEXT: Load `rag_pipeline`.
ai_rag = _load_ai_module("rag_pipeline")  # WHY: Loads `HybridRAGRetriever` & `RetrievedChunk`. | DOES: Binds `ai_rag`. | HOW: `_load_ai_module`. | NEXT: Load `agents`.
ai_agents = _load_ai_module("agents")  # WHY: Loads `lookup_subscriber_cdr`, `evaluate_policy_coverage`, and `run_agent_turn`. | DOES: Binds `ai_agents`. | HOW: `_load_ai_module`. | NEXT: Write `TestAIRAGAndRouter`.


class TestAIRAGAndRouter(unittest.IsolatedAsyncioTestCase):  # WHY: Tests LLM circuit-breaker failover, pgvector RRF SQL queries, and multi-turn SQL agent tool calling! | DOES: Verifies AI orchestrator reliability invariants. | HOW: Subclasses `IsolatedAsyncioTestCase`. | NEXT: Test `MultiLLMRouter` failover across Gemini -> OpenAI -> Claude -> RuntimeError.

    async def test_multi_llm_router_failover_chain(self) -> None:  # WHY: Guarantees vendor outages (429/5xx) automatically fail over cleanly in priority order! | DOES: Verifies Gemini -> OpenAI failover, OpenAI -> Claude failover, and RuntimeError when all 3 fail. | HOW: Attaches mock SDK response objects cleanly onto `router.gemini`, `router.openai`, and `router.claude`. | NEXT: Instantiate `MultiLLMRouter`.
        router = ai_router.MultiLLMRouter()  # WHY: Builds real `MultiLLMRouter` instance. | DOES: Initializes provider slots. | HOW: Constructor call. | NEXT: Fail Gemini (`429`), succeed OpenAI -> assert `provider == "openai"`.
        router.gemini = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=MagicMock(side_effect=RuntimeError("Gemini 429"))))  # WHY: Simulates primary Gemini quota error. | DOES: Fails Gemini call. | HOW: `side_effect`. | NEXT: Mock OpenAI success response.
        oa_resp = types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content="OpenAI fallback ok"))], usage=types.SimpleNamespace(total_tokens=42))  # WHY: Matches OpenAI `ChatCompletion` shape. | DOES: Builds mock reply. | HOW: Nested `SimpleNamespace`. | NEXT: Attach OpenAI mock.
        router.openai = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=AsyncMock(return_value=oa_resp))))  # WHY: Serves OpenAI fallback. | DOES: Attaches async mock. | HOW: `SimpleNamespace`. | NEXT: Invoke `router.generate(..., preferred="gemini")`.

        res1 = await router.generate("Explain 5G SLA", "Cite policy", preferred="gemini")  # WHY: Tests primary -> secondary failover. | DOES: Falls over from Gemini to OpenAI. | HOW: Awaited call. | NEXT: Assert OpenAI served request with 42 tokens.
        self.assertEqual(res1.provider, "openai")  # WHY: Confirms failover vendor tag. | DOES: Asserts `"openai"`. | HOW: `assertEqual`. | NEXT: Assert token count `42`.
        self.assertEqual(res1.tokens_used, 42)  # WHY: Confirms normalized telemetry. | DOES: Asserts `42`. | HOW: `assertEqual`. | NEXT: Fail OpenAI too -> verify automatic failover to Anthropic Claude!

        router.openai.chat.completions.create = AsyncMock(side_effect=RuntimeError("OpenAI 503"))  # WHY: Simulates cascading dual outage. | DOES: Breaks OpenAI slot. | HOW: `side_effect`. | NEXT: Mock Claude `messages.create` returning typed content blocks.
        cl_resp = types.SimpleNamespace(content=[types.SimpleNamespace(text="Claude"), types.SimpleNamespace(text=" final")], usage=types.SimpleNamespace(output_tokens=19))  # WHY: Tests Claude multi-block concatenation! | DOES: Builds Claude reply. | HOW: `SimpleNamespace`. | NEXT: Attach Claude mock.
        router.claude = types.SimpleNamespace(messages=types.SimpleNamespace(create=AsyncMock(return_value=cl_resp)))  # WHY: Serves tertiary failover. | DOES: Attaches async mock. | HOW: `SimpleNamespace`. | NEXT: Invoke `router.generate`.

        res2 = await router.generate("Explain SLA", "Cite policy")  # WHY: Falls back Gemini -> OpenAI -> Claude. | DOES: Gets Claude reply. | HOW: Awaited call. | NEXT: Assert `"Claude final"` & `provider == "claude"`.
        self.assertEqual(res2.provider, "claude")  # WHY: Confirms Claude failover. | DOES: Asserts `"claude"`. | HOW: `assertEqual`. | NEXT: Assert multi-block text joined cleanly.
        self.assertEqual(res2.text, "Claude final")  # WHY: Verifies content block join. | DOES: Asserts `"Claude final"`. | HOW: `assertEqual`. | NEXT: Verify `RuntimeError` raised when ALL 3 vendors fail!

        router.claude.messages.create = AsyncMock(side_effect=RuntimeError("Claude timeout"))  # WHY: All 3 providers degraded. | DOES: Breaks Claude slot. | HOW: `side_effect`. | NEXT: Expect `RuntimeError("All LLM providers failed...")`.
        with self.assertRaises(RuntimeError) as err:  # WHY: Ensures loud failure instead of empty silent reply. | DOES: Expects `RuntimeError`. | HOW: `assertRaises`. | NEXT: Invoke `router.generate`.
            await router.generate("Explain SLA", "Cite policy")  # WHY: Exhausts all 3 providers. | DOES: Raises `RuntimeError`. | HOW: Awaited call. | NEXT: Confirm diagnostic error message.
        self.assertIn("All LLM providers failed", str(err.exception))  # WHY: Surfaces explicit operational cause. | DOES: Asserts error text. | HOW: `assertIn`. | NEXT: Test `HybridRAGRetriever` HNSW + FTS Reciprocal Rank Fusion SQL!

    async def test_hybrid_rag_retriever_rrf_sql_and_results(self) -> None:  # WHY: Verifies vector literal formatting, HNSW <=> cosine SQL + GIN FTS query, and `RetrievedChunk` mapping! | DOES: Runs `HybridRAGRetriever.search(...)` against `DummyAsyncPool`. | HOW: Mocks `embed_query` to return a 4-float unit vector cleanly. | NEXT: Configure mock DB records returned by RRF SQL query.
        rows = [{"chunk_id": "chk-1", "domain": "insurance", "title": "CYBER_TELECOM Spec", "content": "Unpatched >90d excluded", "rrf_score": 0.03278}]  # WHY: Simulates fused HNSW + FTS score row. | DOES: Supplies DB fixture row. | HOW: List of dicts. | NEXT: Build pool & retriever.
        conn = DummyPGConnection(fetch_fn=lambda sql, *a: rows)  # WHY: Records parameterized `$1..$4` RRF query. | DOES: Configures `DummyPGConnection`. | HOW: Constructor. | NEXT: Instantiate `HybridRAGRetriever`.
        retriever = ai_rag.HybridRAGRetriever(DummyAsyncPool(conn))  # WHY: Attaches fake pool to real retriever. | DOES: Creates `HybridRAGRetriever`. | HOW: Constructor call. | NEXT: Mock `embed_query` returning deterministic floats.
        retriever.embed_query = lambda q: [0.1, 0.2, 0.3, 0.4]  # type: ignore[method-assign]  # WHY: Avoids external embedding API while testing real `[...]` literal formatting & SQL execution! | DOES: Overrides `embed_query`. | HOW: Lambda assignment. | NEXT: Execute `await retriever.search(...)`.

        hits = await retriever.search("unpatched firmware", domain="insurance", top_k=3)  # WHY: Runs real `HybridRAGRetriever.search`. | DOES: Queries HNSW + GIN RRF SQL. | HOW: Awaited call. | NEXT: Assert `RetrievedChunk` fields and exact parameterized `$1` vector literal!
        self.assertEqual(len(hits), 1)  # WHY: Maps 1 DB row to 1 `RetrievedChunk`. | DOES: Asserts 1 hit. | HOW: `assertEqual`. | NEXT: Check `chunk_id` and `score`.
        self.assertEqual(hits[0].chunk_id, "chk-1")  # WHY: Preserves chunk PK. | DOES: Asserts `"chk-1"`. | HOW: `assertEqual`. | NEXT: Verify float conversion of RRF score.
        self.assertAlmostEqual(hits[0].score, 0.03278, places=5)  # WHY: Verifies float score preserved. | DOES: Asserts `0.03278`. | HOW: `assertAlmostEqual`. | NEXT: Inspect recorded SQL & bind parameters.
        sql, args = conn.queries[0]  # WHY: Verifies query structure and pgvector formatting. | DOES: Unpacks recorded SQL call. | HOW: Tuple unpack. | NEXT: Assert HNSW `<=>` cosine distance & RRF formula appear cleanly.
        self.assertIn("embedding <=> $1::vector", sql)  # WHY: Ensures HNSW cosine index query stays intact. | DOES: Asserts cosine operator. | HOW: `assertIn`. | NEXT: Assert `args[0]` formats floats to `[0.100000,0.200000,...]`.
        self.assertEqual(args[0], "[0.100000,0.200000,0.300000,0.400000]")  # WHY: Exact pgvector literal formatting verified. | DOES: Asserts vector literal string. | HOW: `assertEqual`. | NEXT: Assert domain + query + top_k bind params.
        self.assertEqual(args[1:], ("insurance", "unpatched firmware", 3))  # WHY: Confirms safe parameterized binding. | DOES: Asserts bind args. | HOW: `assertEqual`. | NEXT: Test `agents.py` canonical Postgres SQL tables & multi-turn Gemini tool loop!

    async def test_agent_sql_tools_and_multi_turn_dispatch(self) -> None:  # WHY: Verifies `agents.py` uses canonical `telecom_subscribers`/`telecom_cdr_events` DDL tables and loops cleanly through Gemini tool calls! | DOES: Runs `run_agent_turn` triggering both `lookup_subscriber_cdr` and `evaluate_policy_coverage` before synthesizing final prose. | HOW: Mocks two Gemini turns (`function_calls` then final text) against `DummyAsyncPool`. | NEXT: Configure `DummyPGConnection` returning canned subscriber/CDR/policy/claim records.
        conn = DummyPGConnection(  # WHY: Serves realistic rows matching canonical DDL table queries. | DOES: Configures `fetchrow_fn` & `fetch_fn`. | HOW: Lambdas inspecting SQL table names. | NEXT: Return subscriber or policy row.
            fetchrow_fn=lambda sql, *a: (  # WHY: Verifies `FROM telecom_subscribers` & `FROM insurance_policies`! | DOES: Returns matching DB fixture. | HOW: Conditional expression. | NEXT: Match canonical table names.
                {"subscriber_id": a[0], "plan_tier": "5G_ENTERPRISE_UNLIMITED"} if "telecom_subscribers" in sql  # WHY: Asserts fixed `telecom_subscribers` table name! | DOES: Returns subscriber row. | HOW: Conditional dict. | NEXT: Return policy row.
                else {"policy_id": a[0], "coverage_limit_usd": 250000.0, "active": True} if "insurance_policies" in sql  # WHY: Checks `insurance_policies`. | DOES: Returns policy row. | HOW: Conditional dict. | NEXT: Return `None` otherwise.
                else None  # WHY: Fallback. | DOES: Returns `None`. | HOW: Else branch. | NEXT: Configure `fetch_fn` for CDRs & prior claims.
            ),  # WHY: Closes `fetchrow_fn`. | DOES: Finishes single-row mock. | HOW: Ends paren. | NEXT: Define `fetch_fn`.
            fetch_fn=lambda sql, *a: (  # WHY: Verifies `FROM telecom_cdr_events` join! | DOES: Returns CDRs or prior claims list. | HOW: Conditional expression. | NEXT: Match `telecom_cdr_events` vs `insurance_claims`.
                [{"event_id": "cdr-9", "cell_tower_id": "TWR-1", "anomaly_flag": True}] if "telecom_cdr_events" in sql  # WHY: Asserts fixed `telecom_cdr_events` table name! | DOES: Returns CDR list. | HOW: List literal. | NEXT: Return claims list.
                else [{"claim_id": "CLM-1", "status": "SETTLED"}] if "insurance_claims" in sql  # WHY: Matches `insurance_claims`. | DOES: Returns prior claims. | HOW: List literal. | NEXT: Fallback empty list.
                else []  # WHY: Fallback. | DOES: Empty list. | HOW: Literal. | NEXT: Close `DummyPGConnection`.
            ),  # WHY: Closes `fetch_fn`. | DOES: Finishes list-row mock. | HOW: Ends paren. | NEXT: Wrap connection in `DummyAsyncPool`.
        )  # WHY: Closes `DummyPGConnection(...)`. | DOES: Ready DB double. | HOW: Ends constructor. | NEXT: Build two-turn mock Gemini client.

        turn1 = types.SimpleNamespace(  # WHY: Turn 1 requests BOTH SQL tools (`lookup_subscriber_cdr` & `evaluate_policy_coverage`). | DOES: Simulates Gemini `function_calls` output. | HOW: `SimpleNamespace`. | NEXT: Add `function_calls` + `candidates`.
            function_calls=[  # WHY: Tests multi-tool parallel loop cleanly. | DOES: Lists two tool invocations. | HOW: List literal. | NEXT: Specify tool names & args.
                types.SimpleNamespace(name="lookup_subscriber_cdr", args={"subscriber_id": "SUB-884210"}),  # WHY: Tool 1 call. | DOES: Invokes subscriber lookup. | HOW: `SimpleNamespace`. | NEXT: Specify tool 2.
                types.SimpleNamespace(name="evaluate_policy_coverage", args={"policy_id": "POL-TELE90412"}),  # WHY: Tool 2 call. | DOES: Invokes policy lookup. | HOW: `SimpleNamespace`. | NEXT: Close `function_calls`.
            ],  # WHY: Closes `function_calls`. | DOES: Ends tool list. | HOW: Bracket. | NEXT: Attach minimal assistant `candidates` turn.
            candidates=[types.SimpleNamespace(content=types.SimpleNamespace(role="model", parts=[]))],  # WHY: Preserved in conversation history cleanly. | DOES: Supplies candidate turn. | HOW: List literal. | NEXT: Build turn 2 final answer.
        )  # WHY: Closes `turn1`. | DOES: Finishes turn 1 response. | HOW: Ends constructor. | NEXT: Define `turn2` synthesized text.
        turn2 = types.SimpleNamespace(function_calls=[], text="Coverage active; escalate due to anomaly.")  # WHY: Turn 2 emits final grounded prose after reading SQL outputs! | DOES: Simulates synthesized answer. | HOW: `SimpleNamespace`. | NEXT: Create mock `genai.Client` returning `turn1`, then `turn2`.
        fake_genai = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=MagicMock(side_effect=[turn1, turn2])))  # WHY: Drives full 2-turn agent loop cleanly. | DOES: Returns `turn1` then `turn2`. | HOW: `side_effect` list. | NEXT: Execute `run_agent_turn`.

        result = await ai_agents.run_agent_turn(fake_genai, DummyAsyncPool(conn), "Should we approve?", "Policy clauses")  # WHY: Runs real multi-turn agent orchestration loop! | DOES: Executes SQL tools and returns `{answer, tool_calls}`. | HOW: Awaited call. | NEXT: Assert synthesized prose + both tool traces + fixed SQL tables!
        self.assertEqual(result["answer"], "Coverage active; escalate due to anomaly.")  # WHY: Confirms turn 2 response returned. | DOES: Asserts answer. | HOW: `assertEqual`. | NEXT: Assert 2 tool traces recorded cleanly.
        self.assertEqual([t["tool"] for t in result["tool_calls"]], ["lookup_subscriber_cdr", "evaluate_policy_coverage"])  # WHY: Verifies audit trace completeness. | DOES: Asserts both tool names recorded. | HOW: `assertEqual`. | NEXT: Verify DB queries targeted `telecom_subscribers` & `telecom_cdr_events`.
        joined_sql = "\n".join(sql for sql, _ in conn.queries)  # WHY: Inspects exact SQL tables queried across all 4 DB calls. | DOES: Joins SQL strings. | HOW: String `.join`. | NEXT: Assert canonical table names present.
        self.assertIn("telecom_subscribers", joined_sql)  # WHY: Prevents regression back to old `subscribers` name! | DOES: Asserts `telecom_subscribers`. | HOW: `assertIn`. | NEXT: Assert `telecom_cdr_events`.
        self.assertIn("telecom_cdr_events", joined_sql)  # WHY: Prevents regression back to old `cdr_records` name! | DOES: Asserts `telecom_cdr_events`. | HOW: `assertIn`. | NEXT: Add `__main__` runner.


if __name__ == "__main__":  # WHY: Supports running directly via `python3`. | DOES: Runs `TestAIRAGAndRouter`. | HOW: Entrypoint guard. | NEXT: Execute tests.
    unittest.main()  # WHY: Starts unittest runner. | DOES: Runs tests. | HOW: Function call. | NEXT: Create `test_django_and_etl.py`.
