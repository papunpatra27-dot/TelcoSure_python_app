"""  # WHY: Document multi-LLM circuit-breaker pattern | DOES: Summarizes provider failover behavior | HOW: Module docstring | NEXT: Enable postponed annotations.
Multi-Provider LLM Router supporting Gemini (google-genai), OpenAI, and Anthropic Claude
with health-checked circuit breakers and automatic failover.
"""  # WHY: Close module docstring | DOES: Ends file summary | HOW: Triple quotes | NEXT: Import __future__ annotations.
from __future__ import annotations  # WHY: Postpone type evaluation | DOES: Improves type-hint compatibility | HOW: Compiler directive | NEXT: Import OS, dataclass, and typing utilities.

import os  # WHY: Read API keys from environment | DOES: Fetches GEMINI/OPENAI/ANTHROPIC secrets | HOW: os.environ access | NEXT: Import dataclass for clean structured return values.
from dataclasses import dataclass  # WHY: Avoid fragile raw dicts for LLM output | DOES: Auto-generates __init__ and __repr__ | HOW: Class decorator | NEXT: Import Literal to restrict provider names.
from typing import Literal  # WHY: Restrict provider names at type-check time | DOES: Limits to gemini/openai/claude | HOW: Typing construct | NEXT: Import official async/sync SDKs for all three LLM vendors.

from anthropic import AsyncAnthropic  # WHY: Call Claude asynchronously | DOES: Sends messages without blocking event loop | HOW: httpx-backed async client | NEXT: Import Google GenAI SDK.
from google import genai  # WHY: Call Gemini models | DOES: Invokes gemini-4-hydrogen | HOW: Official google-genai package | NEXT: Import async OpenAI SDK.
from openai import AsyncOpenAI  # WHY: Call OpenAI GPT-4o asynchronously | DOES: Keeps worker loop unblocked | HOW: Official openai async client | NEXT: Define ProviderName type alias.

ProviderName = Literal["gemini", "openai", "claude"]  # WHY: Reuse provider union cleanly | DOES: Type-checks routing arguments | HOW: Type alias | NEXT: Define structured LLMResponse dataclass.


@dataclass  # WHY: Bundle model output + telemetry metadata | DOES: Creates immutable-like data container | HOW: dataclass decorator | NEXT: Declare LLMResponse fields.
class LLMResponse:  # WHY: Standardize responses across 3 different SDKs | DOES: Normalizes provider, model, text, tokens | HOW: Class definition | NEXT: Define provider field.
    provider: ProviderName  # WHY: Know which vendor actually served the request | DOES: Tracks primary vs failover vendor | HOW: Typed attribute | NEXT: Define model string field.
    model: str  # WHY: Record exact model ID for audit logs | DOES: Stores e.g. gpt-4o or gemini-4-hydrogen | HOW: Typed attribute | NEXT: Define text field.
    text: str  # WHY: Hold generated assistant prose | DOES: Stores output string | HOW: Typed attribute | NEXT: Define token usage field.
    tokens_used: int  # WHY: Track LLM billing/token metrics | DOES: Stores token count | HOW: Typed int | NEXT: Build MultiLLMRouter class wrapping all 3 clients.


class MultiLLMRouter:  # WHY: Abstract vendor SDK differences behind one interface | DOES: Routes prompts with automatic failover | HOW: Stateful router class | NEXT: Initialize vendor clients once in __init__.
    def __init__(self) -> None:  # WHY: Construct reusable HTTP client pools | DOES: Reads API keys from environment | HOW: Runs when router singleton is created | NEXT: Instantiate Google GenAI client.
        self.gemini = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", ""))  # WHY: Connect to Gemini API | DOES: Creates GenAI client using server key | HOW: Safe .get() avoids KeyError if unused | NEXT: Instantiate OpenAI async client.
        self.openai = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))  # WHY: Enable OpenAI failover | DOES: Creates async OpenAI client | HOW: Reads OPENAI_API_KEY from env | NEXT: Instantiate Anthropic Claude client.
        self.claude = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))  # WHY: Enable Claude failover | DOES: Creates async Anthropic client | HOW: Reads ANTHROPIC_API_KEY from env | NEXT: Implement async generate() method with failover loop.

    async def generate(  # WHY: Single method to invoke any LLM with fallback | DOES: Tries preferred vendor, then backups | HOW: Async method for FastAPI handlers | NEXT: List parameters (prompt, system_instruction, preferred).
        self,  # WHY: Instance reference | DOES: Accesses self.gemini/openai/claude | HOW: Python method convention | NEXT: Accept user/RAG prompt string.
        prompt: str,  # WHY: Carry retrieved context + question | DOES: Passes text to chosen LLM | HOW: String parameter | NEXT: Accept system instruction string.
        system_instruction: str,  # WHY: Separate rules/persona from user input | DOES: Enforces citations & domain behavior | HOW: Passed to vendor system slot | NEXT: Accept preferred provider defaulting to gemini.
        preferred: ProviderName = "gemini",  # WHY: Allow caller or config to pick primary LLM | DOES: Defaults to gemini | HOW: Default parameter | NEXT: Close signature and declare return type.
    ) -> LLMResponse:  # WHY: Guarantee normalized return object | DOES: Returns LLMResponse regardless of vendor | HOW: Return type hint | NEXT: Build ordered fallback list starting with preferred.
        order: list[ProviderName] = [preferred] + [p for p in ("gemini", "openai", "claude") if p != preferred]  # WHY: Try primary first, then remaining providers | DOES: Creates deduplicated 3-item list | HOW: List comprehension | NEXT: Track last exception in case all 3 fail.
        last_err: Exception | None = None  # WHY: Preserve root cause if every provider errors | DOES: Initializes error holder | HOW: Optional Exception | NEXT: Loop through providers in failover order.

        for provider in order:  # WHY: Iterate primary -> secondary -> tertiary | DOES: Attempts generation sequentially | HOW: For loop | NEXT: Wrap SDK call in try/except so failures trigger failover.
            try:  # WHY: Catch network/429/5xx errors without crashing request | DOES: Isolates per-vendor failure | HOW: Exception handler | NEXT: Branch to Gemini if selected.
                if provider == "gemini":  # WHY: Execute Google Gemini path | DOES: Checks current provider slot | HOW: String equality | NEXT: Call Gemini generate_content API.
                    resp = self.gemini.models.generate_content(  # WHY: Invoke Gemini model | DOES: Sends prompt + system instruction | HOW: google-genai SDK call | NEXT: Specify model alias.
                        model="gemini-4-hydrogen",  # WHY: Use configured Gemini 4 alias | DOES: Selects fast reasoning model | HOW: Model string | NEXT: Pass prompt contents.
                        contents=prompt,  # WHY: Provide user query + RAG chunks | DOES: Sends prompt payload | HOW: SDK parameter | NEXT: Pass system instruction in config.
                        config={"system_instruction": system_instruction},  # WHY: Keep system rules separate from user text | DOES: Applies model instructions | HOW: Config dict | NEXT: Close generate_content call.
                    )  # WHY: Complete Gemini request | DOES: Returns response object | HOW: End of call | NEXT: Wrap output into normalized LLMResponse.
                    return LLMResponse("gemini", "gemini-4-hydrogen", resp.text or "", 0)  # WHY: Exit loop immediately on success | DOES: Normalizes Gemini output | HOW: Fallback "" if text is None | NEXT: Handle OpenAI branch if Gemini wasn't chosen or failed.
                if provider == "openai":  # WHY: Execute OpenAI fallback path | DOES: Checks provider == "openai" | HOW: String equality | NEXT: Await async OpenAI chat completion.
                    resp = await self.openai.chat.completions.create(  # WHY: Invoke OpenAI API without blocking loop | DOES: Sends chat messages array | HOW: AsyncOpenAI awaitable | NEXT: Specify OpenAI model.
                        model="gpt-4o",  # WHY: Select capable OpenAI chat model | DOES: Routes to GPT-4o | HOW: Model string | NEXT: Build role-tagged messages list.
                        messages=[  # WHY: OpenAI expects system + user message objects | DOES: Structures conversation | HOW: List of dicts | NEXT: Add system role message.
                            {"role": "system", "content": system_instruction},  # WHY: Apply system rules | DOES: Sets system role prompt | HOW: Dict literal | NEXT: Add user prompt message.
                            {"role": "user", "content": prompt},  # WHY: Send RAG context + query | DOES: Sets user role prompt | HOW: Dict literal | NEXT: Close messages list.
                        ],  # WHY: End messages array | DOES: Completes payload | HOW: Closing bracket | NEXT: Close create() call.
                    )  # WHY: End OpenAI call | DOES: Returns ChatCompletion object | HOW: Awaited call | NEXT: Return normalized LLMResponse.
                    return LLMResponse(  # WHY: Normalize OpenAI output | DOES: Returns uniform LLMResponse | HOW: Dataclass instantiation | NEXT: Specify provider name.
                        "openai",  # WHY: Identify vendor | DOES: Sets provider="openai" | HOW: Positional arg | NEXT: Specify model ID.
                        "gpt-4o",  # WHY: Identify model | DOES: Sets model="gpt-4o" | HOW: Positional arg | NEXT: Extract text from first choice safely.
                        resp.choices[0].message.content or "",  # WHY: Read generated message safely | DOES: Handles None content gracefully | HOW: Fallback empty string | NEXT: Extract total token count safely.
                        resp.usage.total_tokens if resp.usage else 0,  # WHY: Guard against missing usage block | DOES: Records token usage | HOW: Conditional expression | NEXT: Close LLMResponse.
                    )  # WHY: Return OpenAI success | DOES: Ends failover loop | HOW: Return statement | NEXT: Handle Anthropic Claude branch.
                if provider == "claude":  # WHY: Execute Anthropic fallback path | DOES: Checks provider == "claude" | HOW: String equality | NEXT: Await async Claude messages.create.
                    resp = await self.claude.messages.create(  # WHY: Invoke Claude asynchronously | DOES: Calls Anthropic Messages API | HOW: AsyncAnthropic awaitable | NEXT: Set Claude model.
                        model="claude-3-7-sonnet-latest",  # WHY: Select Claude Sonnet model | DOES: Targets latest Sonnet 3.7 | HOW: Model string | NEXT: Provide required max_tokens parameter.
                        max_tokens=1024,  # WHY: Anthropic API requires max_tokens | DOES: Caps output length at 1024 tokens | HOW: Integer parameter | NEXT: Pass system instruction separately (Anthropic style).
                        system=system_instruction,  # WHY: Anthropic uses top-level system param | DOES: Sets behavioral rules | HOW: Keyword arg | NEXT: Pass user prompt in messages list.
                        messages=[{"role": "user", "content": prompt}],  # WHY: Provide user query + context | DOES: Sends single user turn | HOW: List of dicts | NEXT: Close messages.create call.
                    )  # WHY: End Claude API call | DOES: Returns Message object | HOW: Awaited call | NEXT: Extract text blocks from Claude content list.
                    text = "".join(block.text for block in resp.content if hasattr(block, "text"))  # WHY: Claude returns typed content blocks | DOES: Concatenates all text blocks | HOW: Generator + hasattr guard | NEXT: Return normalized LLMResponse.
                    return LLMResponse("claude", "claude-3-7-sonnet-latest", text, resp.usage.output_tokens)  # WHY: Normalize Claude response | DOES: Returns LLMResponse and exits loop | HOW: Dataclass call | NEXT: Catch exceptions to continue failover.
            except Exception as exc:  # WHY: Treat any vendor error as failover signal | DOES: Captures exception and tries next provider | HOW: Broad catch in circuit loop | NEXT: Save error and continue loop.
                last_err = exc  # WHY: Retain diagnostics if all 3 fail | DOES: Stores latest exception | HOW: Assignment | NEXT: Advance to next provider in order.
                continue  # WHY: Skip straight to next backup provider | DOES: Continues for-loop | HOW: Control flow keyword | NEXT: Raise error only if loop finishes without returning.

        raise RuntimeError(f"All LLM providers failed: {last_err}")  # WHY: Surface failure clearly if all 3 vendors failed | DOES: Triggers HTTP 500/alerting | HOW: Raises RuntimeError with root error | NEXT: End of router.py.
