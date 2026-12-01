"""  # WHY: Explain role of grounded tool-calling agent | DOES: Documents live SQL tool integration | HOW: Module docstring | NEXT: Enable postponed type annotations.
Tool-Calling Agent for Telecom NOC & Insurance Claims Adjudication.
Executes grounded SQL tool calls against PostgreSQL (via PgBouncer) before synthesizing final answers.
"""  # WHY: Close module docstring | DOES: Ends header summary | HOW: Triple quotes | NEXT: Import __future__ annotations.
from __future__ import annotations  # WHY: Defer annotation parsing | DOES: Avoids circular/forward type errors | HOW: Compiler directive | NEXT: Import typing Any, asyncpg, and GenAI types.

from typing import Any  # WHY: Annotate flexible JSON-like dict payloads | DOES: Allows heterogeneous tool outputs | HOW: Standard typing import | NEXT: Import asyncpg for live SQL tool execution.

import asyncpg  # WHY: Run read-only tool queries against Postgres | DOES: Queries subscribers, cdrs, policies, claims | HOW: Shared asyncpg.Pool | NEXT: Import Google GenAI client and schema types.
from google import genai  # WHY: Call Gemini function-calling API | DOES: Provides genai.Client type | HOW: Official SDK | NEXT: Import types for FunctionDeclaration and Schema definitions.
from google.genai import types  # WHY: Describe tool JSON schemas strictly | DOES: Builds Tool/Schema/Part objects | HOW: GenAI types submodule | NEXT: Implement live SQL tool #1 (lookup_subscriber_cdr).


async def lookup_subscriber_cdr(pool: asyncpg.Pool, subscriber_id: str) -> dict[str, Any]:  # WHY: Let AI inspect live subscriber & CDR state | DOES: Fetches subscriber row + last 5 CDRs | HOW: Parameterized asyncpg queries | NEXT: Acquire pooled Postgres connection.
    async with pool.acquire() as conn:  # WHY: Safely borrow & return socket | DOES: Guarantees connection release | HOW: Async context manager | NEXT: Query subscriber profile row using $1 bind param.
        sub = await conn.fetchrow(  # WHY: Fetch single subscriber record safely | DOES: Returns Record or None | HOW: Parameterized query ($1 prevents SQLi) | NEXT: Supply SQL SELECT query.
            """
            SELECT subscriber_id, msisdn_masked, plan_tier, home_region, roaming_enabled, monthly_quota_gb
            FROM telecom_subscribers WHERE subscriber_id = $1
            """,  # WHY: Query canonical telecom_subscribers table masked fields only | DOES: Avoids fetching raw unmasked PII | HOW: Explicit column projection matching DDL | NEXT: Pass subscriber_id as $1 parameter.
            subscriber_id,  # WHY: Bind $1 safely | DOES: Filters by requested subscriber ID | HOW: Positional parameter | NEXT: Fetch recent CDR telemetry for that subscriber.
        )  # WHY: End subscriber fetchrow | DOES: Stores sub Record | HOW: Awaited query | NEXT: Query last 5 CDR events ordered newest-first.
        cdrs = await conn.fetch(  # WHY: Inspect recent usage & anomalies | DOES: Fetches up to 5 CDR rows | HOW: Parameterized asyncpg fetch | NEXT: Write CDR SELECT query joining telecom_cell_towers.
            """
            SELECT c.event_id, c.tower_id AS cell_tower_id, t.region_code, c.bytes_transferred, c.slice_type, c.is_roaming, c.anomaly_flag, c.recorded_at
            FROM telecom_cdr_events c
            JOIN telecom_cell_towers t ON t.tower_id = c.tower_id
            WHERE c.subscriber_id = $1
            ORDER BY c.recorded_at DESC LIMIT 5
            """,  # WHY: Join partitioned telecom_cdr_events with telecom_cell_towers so region_code stays accurate and normalized | DOES: Limits result to 5 rows keeping LLM tokens bounded | HOW: Parameterized SQL | NEXT: Bind subscriber_id as $1.
            subscriber_id,  # WHY: Bind $1 safely | DOES: Matches subscriber CDRs | HOW: Positional argument | NEXT: Return combined dict to tool-response wrapper.
        )  # WHY: End CDR fetch | DOES: Stores list of Records | HOW: Awaited call | NEXT: Serialize asyncpg Records to plain Python dicts.
    return {  # WHY: Gemini function_response expects JSON-serializable dict | DOES: Packages subscriber + recent CDRs | HOW: Dict literal | NEXT: Convert sub Record or return None.
        "subscriber": dict(sub) if sub else None,  # WHY: Convert asyncpg.Record to dict | DOES: Handles missing subscriber cleanly | HOW: Conditional dict() cast | NEXT: Convert CDR rows list.
        "recent_cdrs": [dict(r) for r in cdrs],  # WHY: Convert all CDR Records to dicts | DOES: Builds JSON-ready list | HOW: List comprehension | NEXT: Implement live SQL tool #2 (evaluate_policy_coverage).
    }  # WHY: Close return dict | DOES: Finishes lookup_subscriber_cdr | HOW: Closing brace | NEXT: Define evaluate_policy_coverage tool.


async def evaluate_policy_coverage(pool: asyncpg.Pool, policy_id: str) -> dict[str, Any]:  # WHY: Ground insurance claim decisions in real policy limits | DOES: Fetches policy coverage + prior claims | HOW: Async SQL queries | NEXT: Acquire pooled Postgres connection.
    async with pool.acquire() as conn:  # WHY: Borrow connection from pool | DOES: Auto-releases on block exit | HOW: Async context manager | NEXT: Fetch policy row by primary key.
        pol = await conn.fetchrow(  # WHY: Retrieve deductible, limit, and active flag | DOES: Returns policy Record or None | HOW: Parameterized $1 lookup | NEXT: Write SELECT statement on insurance_policies.
            """
            SELECT policy_id, subscriber_id, product_line, coverage_limit_usd, deductible_usd, active
            FROM insurance_policies WHERE policy_id = $1
            """,  # WHY: Project essential underwriting columns | DOES: Reads limits & active state | HOW: SQL string | NEXT: Bind policy_id.
            policy_id,  # WHY: Safely bind $1 | DOES: Filters exact policy | HOW: Positional arg | NEXT: Query recent claims under this policy.
        )  # WHY: End policy lookup | DOES: Stores pol Record | HOW: Awaited call | NEXT: Fetch up to 5 prior claims to detect repeat claims.
        claims = await conn.fetch(  # WHY: Check prior claim history & fraud scores | DOES: Returns up to 5 claims | HOW: Parameterized fetch | NEXT: Write SELECT query on insurance_claims.
            """
            SELECT claim_id, claim_type, claimed_amount_usd, fraud_risk_score, status, temporal_workflow_id
            FROM insurance_claims WHERE policy_id = $1
            ORDER BY created_at DESC LIMIT 5
            """,  # WHY: Sort newest-first & limit to 5 | DOES: Bounds prompt size | HOW: ORDER BY + LIMIT 5 | NEXT: Bind policy_id.
            policy_id,  # WHY: Safely bind $1 | DOES: Filters claims for policy_id | HOW: Positional arg | NEXT: Return policy + prior_claims dict.
        )  # WHY: End claims fetch | DOES: Stores claim Records | HOW: Awaited call | NEXT: Convert Records to dicts.
    return {  # WHY: Return structured data to Gemini | DOES: Packages policy and history | HOW: Dict literal | NEXT: Serialize policy.
        "policy": dict(pol) if pol else None,  # WHY: Convert Record to JSON dict | DOES: Handles unknown policy gracefully | HOW: Conditional cast | NEXT: Serialize claims list.
        "prior_claims": [dict(c) for c in claims],  # WHY: Convert all claim Records | DOES: Produces JSON array | HOW: List comprehension | NEXT: Implement multi-turn agent loop run_agent_turn.
    }  # WHY: Close return dict | DOES: Completes evaluate_policy_coverage | HOW: Closing brace | NEXT: Define run_agent_turn orchestrator.


async def run_agent_turn(  # WHY: Run multi-turn Gemini tool-calling loop | DOES: Sends prompt + tools, runs SQL calls, generates final answer | HOW: Async orchestrator | NEXT: Declare parameters (client, pool, user_query, rag_context).
    client: genai.Client,  # WHY: Reuse FastAPI GenAI client | DOES: Calls Gemini models | HOW: Injected dependency | NEXT: Accept asyncpg pool for tools.
    pool: asyncpg.Pool,  # WHY: Let tool functions query Postgres | DOES: Passes DB pool to SQL helpers | HOW: Injected dependency | NEXT: Accept operator question.
    user_query: str,  # WHY: Carry operator prompt | DOES: Defines question to adjudicate | HOW: String parameter | NEXT: Accept RAG chunks text.
    rag_context: str,  # WHY: Inject policy manual chunks retrieved by RAG | DOES: Combines KB rules with live SQL tools | HOW: String parameter | NEXT: Declare return type.
) -> dict[str, Any]:  # WHY: Return final answer + audit trace of tool calls | DOES: Returns {"answer": ..., "tool_calls": ...} | HOW: Dict return type | NEXT: Build Gemini Tool declaration schema.
    declarations = types.Tool(  # WHY: Tell Gemini which SQL tools exist and their JSON arguments | DOES: Wraps FunctionDeclarations | HOW: google.genai.types.Tool | NEXT: Populate function_declarations list.
        function_declarations=[  # WHY: Register both domain tools | DOES: Declares subscriber and policy tools | HOW: List of FunctionDeclaration | NEXT: Declare lookup_subscriber_cdr schema.
            types.FunctionDeclaration(  # WHY: Describe tool #1 to Gemini | DOES: Teaches model when/how to call lookup_subscriber_cdr | HOW: Schema builder | NEXT: Set tool name.
                name="lookup_subscriber_cdr",  # WHY: Must match dispatch branch below | DOES: Identifies tool call name | HOW: String identifier | NEXT: Set clear description for LLM planner.
                description="Query live Telecom subscriber record and recent 5G CDR telemetry from PostgreSQL.",  # WHY: Guide LLM on when to invoke tool | DOES: Describes Telecom DB lookup | HOW: Plain English | NEXT: Define parameter JSON Schema.
                parameters=types.Schema(  # WHY: Enforce typed argument object | DOES: Validates subscriber_id argument | HOW: OpenAPI-style Schema | NEXT: Specify OBJECT type.
                    type=types.Type.OBJECT,  # WHY: Tool arguments are JSON objects | DOES: Sets schema type=OBJECT | HOW: Enum constant | NEXT: Define subscriber_id property.
                    properties={"subscriber_id": types.Schema(type=types.Type.STRING)},  # WHY: Require string ID e.g. SUB-884210 | DOES: Declares subscriber_id field | HOW: Property dict | NEXT: Mark subscriber_id required.
                    required=["subscriber_id"],  # WHY: Prevent model calling tool with empty args | DOES: Marks subscriber_id mandatory | HOW: Required list | NEXT: Close tool #1 declaration.
                ),  # WHY: End tool #1 parameters | DOES: Completes Schema | HOW: Closing paren | NEXT: Declare tool #2 (evaluate_policy_coverage).
            ),  # WHY: End lookup_subscriber_cdr declaration | DOES: Finishes first tool | HOW: Closing paren | NEXT: Add evaluate_policy_coverage.
            types.FunctionDeclaration(  # WHY: Describe tool #2 to Gemini | DOES: Exposes insurance policy lookup | HOW: FunctionDeclaration | NEXT: Set tool name.
                name="evaluate_policy_coverage",  # WHY: Match dispatch name below | DOES: Identifies policy tool | HOW: String name | NEXT: Describe purpose for LLM.
                description="Query Insurance policy coverage limits, deductibles, and claims history from PostgreSQL.",  # WHY: Teach LLM when to fetch policy limits | DOES: Guides model tool selection | HOW: Description string | NEXT: Define parameter schema.
                parameters=types.Schema(  # WHY: Structure policy_id argument | DOES: Defines JSON object schema | HOW: types.Schema | NEXT: Set OBJECT type.
                    type=types.Type.OBJECT,  # WHY: JSON object wrapper | DOES: Sets type=OBJECT | HOW: Enum constant | NEXT: Define policy_id property.
                    properties={"policy_id": types.Schema(type=types.Type.STRING)},  # WHY: Require string policy ID e.g. POL-TELE90412 | DOES: Declares policy_id field | HOW: Dict | NEXT: Mark policy_id required.
                    required=["policy_id"],  # WHY: Ensure policy_id is always supplied | DOES: Requires policy_id | HOW: Required list | NEXT: Close schema.
                ),  # WHY: End tool #2 parameters | DOES: Finishes Schema | HOW: Closing paren | NEXT: Close FunctionDeclaration.
            ),  # WHY: End evaluate_policy_coverage declaration | DOES: Finishes second tool | HOW: Closing paren | NEXT: Close function_declarations list.
        ]  # WHY: End declarations list | DOES: Completes list | HOW: Closing bracket | NEXT: Close types.Tool.
    )  # WHY: End Tool definition | DOES: Stores declarations object | HOW: Closing paren | NEXT: Build GenerateContentConfig with tools & system prompt.

    config = types.GenerateContentConfig(  # WHY: Reuse identical config on initial & follow-up turns | DOES: Attaches tools and system instructions | HOW: GenAI config dataclass | NEXT: Pass tool list.
        tools=[declarations],  # WHY: Enable function calling | DOES: Supplies declared tools | HOW: List of Tool | NEXT: Set adjudicator system instruction.
        system_instruction="You are a Telecom & Insurance AI adjudicator. Cite retrieved policy clauses and invoke tools for live subscriber/policy checks.",  # WHY: Instruct model to ground claims in tools + KB | DOES: Controls reasoning behavior | HOW: System prompt | NEXT: Close config.
    )  # WHY: End config creation | DOES: Ready for generate_content | HOW: Closing paren | NEXT: Build conversation history list.
    contents: list[Any] = [f"Context:\n{rag_context}\n\nQuestion:\n{user_query}"]  # WHY: Seed turn 1 with RAG context + question | DOES: Starts multi-turn message list | HOW: List literal | NEXT: Call Gemini turn 1.
    response = client.models.generate_content(  # WHY: Ask model either to answer or request SQL tool calls | DOES: Runs Gemini inference | HOW: SDK generate_content | NEXT: Choose Gemini 4 model alias.
        model="gemini-4-hydrogen",  # WHY: Fast reasoning model supporting tool calls | DOES: Invokes gemini-4-hydrogen | HOW: Model name | NEXT: Pass initial user message.
        contents=contents,  # WHY: Supply prompt context | DOES: Passes turn-1 history | HOW: SDK argument | NEXT: Pass tools + system config.
        config=config,  # WHY: Expose tools to model | DOES: Attaches config | HOW: SDK argument | NEXT: Close generate_content call.
    )  # WHY: End turn 1 | DOES: Receives response (may contain function_calls) | HOW: Assignment | NEXT: Initialize audit trace list for executed tools.

    tool_trace: list[dict[str, Any]] = []  # WHY: Record every SQL call for audit & UI display | DOES: Initializes empty trace list | HOW: Typed list | NEXT: Check if model requested any tool calls.
    if response.function_calls and response.candidates and response.candidates[0].content:  # WHY: Detect whether model asked to run tools | DOES: Verifies function_calls and candidate content exist | HOW: Guard condition | NEXT: Prepare function_response parts list for turn 2.
        tool_parts: list[types.Part] = []  # WHY: Collect results of all requested tool calls | DOES: Holds Part.from_function_response items | HOW: Typed list | NEXT: Iterate each function call emitted by Gemini.
        for fc in response.function_calls:  # WHY: Model may invoke multiple tools in parallel | DOES: Loops over requested calls | HOW: For loop | NEXT: Normalize tool arguments to plain dict.
            args = dict(fc.args or {})  # WHY: Safely handle missing/None args | DOES: Copies args into dict | HOW: Conditional fallback | NEXT: Dispatch to matching async SQL helper.
            if fc.name == "lookup_subscriber_cdr":  # WHY: Route Telecom tool call | DOES: Checks tool name | HOW: Equality check | NEXT: Execute Postgres subscriber + CDR lookup.
                res = await lookup_subscriber_cdr(pool, str(args.get("subscriber_id", "")))  # WHY: Fetch live subscriber data | DOES: Awaits SQL query | HOW: Passes pool & subscriber_id | NEXT: Handle Insurance tool branch.
            elif fc.name == "evaluate_policy_coverage":  # WHY: Route Insurance tool call | DOES: Checks tool name | HOW: Equality check | NEXT: Execute Postgres policy + claims lookup.
                res = await evaluate_policy_coverage(pool, str(args.get("policy_id", "")))  # WHY: Fetch live policy data | DOES: Awaits SQL query | HOW: Passes pool & policy_id | NEXT: Handle unknown tool defensively.
            else:  # WHY: Reject unrecognized tool names gracefully | DOES: Prevents crash on unexpected model output | HOW: Fallback branch | NEXT: Return error object to model.
                res = {"error": f"Unknown tool {fc.name}"}  # WHY: Let model see error instead of raising 500 | DOES: Builds error dict | HOW: f-string | NEXT: Record executed tool & output into audit trace.
            tool_trace.append({"tool": fc.name, "args": args, "result": res})  # WHY: Provide full transparency of DB queries run | DOES: Logs tool name, args, and result | HOW: List append | NEXT: Wrap result as Gemini function_response Part.
            tool_parts.append(types.Part.from_function_response(name=fc.name or "", response=res))  # WHY: Format SQL result per Gemini protocol | DOES: Appends function_response Part | HOW: SDK factory helper | NEXT: Append model turn and tool responses to history.

        contents.append(response.candidates[0].content)  # WHY: Preserve model's tool-call turn in history | DOES: Appends assistant Content | HOW: List append | NEXT: Append user turn carrying tool_parts.
        contents.append(types.Content(role="user", parts=tool_parts))  # WHY: Supply tool outputs back to model | DOES: Appends function responses | HOW: types.Content wrapper | NEXT: Call Gemini turn 2 to synthesize final answer.
        follow_up = client.models.generate_content(  # WHY: Let model synthesize grounded answer from SQL data | DOES: Runs second inference turn | HOW: SDK call | NEXT: Specify model alias.
            model="gemini-4-hydrogen",  # WHY: Keep same model across turns | DOES: Selects gemini-4-hydrogen | HOW: Model name | NEXT: Pass updated multi-turn contents.
            contents=contents,  # WHY: Include prompt + tool calls + SQL outputs | DOES: Sends full conversation | HOW: SDK parameter | NEXT: Pass same config.
            config=config,  # WHY: Maintain system instructions | DOES: Attaches config | HOW: SDK parameter | NEXT: Close turn-2 call.
        )  # WHY: End turn 2 | DOES: Receives final synthesized prose | HOW: Assignment | NEXT: Return final answer and tool_trace.
        return {"answer": follow_up.text, "tool_calls": tool_trace}  # WHY: Complete adjudicated response | DOES: Returns grounded answer + tool audit | HOW: Dict literal | NEXT: Fallback return when no tool calls were needed.

    return {"answer": response.text, "tool_calls": tool_trace}  # WHY: Return direct answer when RAG alone sufficed | DOES: Returns turn-1 text and empty trace | HOW: Dict literal | NEXT: End of agents.py.
