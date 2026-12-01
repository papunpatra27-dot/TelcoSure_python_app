"""
Zero-dependency test runtime support helpers.
Installs minimal standard-library shims ONLY for third-party driver/framework modules that are
not installed in lightweight sandbox runners, while deferring cleanly to real libraries in Docker/CI.
"""  # WHY: Enables all Python service modules to import and run real business logic tests even in stdlib-only containers. | DOES: Provides `install_missing_shims()` and test factory helpers (`DummyAsyncPool`, `DummyPGConnection`). | HOW: Inspects `importlib.util.find_spec` and populates missing `sys.modules` entries safely. | NEXT: Enable postponed annotations and import stdlib modules.
from __future__ import annotations  # WHY: Keeps type annotations lazy across test helpers. | DOES: Defers annotation evaluation. | HOW: PEP 563 directive. | NEXT: Import `importlib.util`, `pathlib`, `sys`, `types`, and `unittest.mock`.

import importlib.util  # WHY: Checks whether a real third-party library exists before injecting any fallback shim! | DOES: Imports `importlib.util`. | HOW: Calls `find_spec`. | NEXT: Import `pathlib`, `sys`, `types`, and `Any`.
import pathlib  # WHY: Resolves `backend-suite/` root independently of current working directory. | DOES: Imports `pathlib`. | HOW: Computes `ROOT`. | NEXT: Import `sys` and `types`.
import sys  # WHY: Registers service paths and optional missing-driver shims in `sys.modules`. | DOES: Imports `sys`. | HOW: Mutates `sys.path` and `sys.modules`. | NEXT: Import `types`.
import types  # WHY: Builds synthetic `ModuleType` and `SimpleNamespace` placeholders cleanly in stdlib. | DOES: Imports `types`. | HOW: Uses `ModuleType`. | NEXT: Import `Any`.
from typing import Any  # WHY: Clean return/argument annotations on reusable test helpers. | DOES: Imports `Any`. | HOW: Standard typing helper. | NEXT: Resolve `ROOT` and `SERVICES_DIR`.

ROOT = pathlib.Path(__file__).resolve().parents[1]  # WHY: Locates `backend-suite/` consistently from `tests/test_support.py`. | DOES: Stores repository backend root `Path`. | HOW: `Path(__file__).resolve().parents[1]`. | NEXT: Define `SERVICE_DIRS` to prepend on `sys.path`.

SERVICE_DIRS = [  # WHY: Allows tests to import modules from FastAPI, Django, Streaming/Temporal, and Spark paths cleanly. | DOES: Lists directories added to `sys.path`. | HOW: List of `Path` objects relative to `ROOT`. | NEXT: List streaming, gateway, and django directories (`ai_rag_orchestrator` is imported cleanly by path or namespace).
    ROOT / "services" / "streaming_workflows",  # WHY: Exposes `kafka_pipeline`, `temporal_workflows`, `worker`, `etl_spark_job`. | DOES: Adds streaming dir. | HOW: Path join. | NEXT: Add `fastapi_gateway`.
    ROOT / "services" / "fastapi_gateway",  # WHY: Exposes `app.main`, `app.security`, `app.grpc_server`. | DOES: Adds gateway dir. | HOW: Path join. | NEXT: Add `django_core`.
    ROOT / "services" / "django_core",  # WHY: Exposes `config.*` and `apps.*`. | DOES: Adds django dir. | HOW: Path join. | NEXT: Add `ai_rag_orchestrator`.
    ROOT / "services" / "ai_rag_orchestrator",  # WHY: Exposes AI RAG `app.*` modules (`router`, `rag_pipeline`, `agents`). | DOES: Adds AI orchestrator dir. | HOW: Path join. | NEXT: Define `_needs_shim` helper.
]  # WHY: Closes `SERVICE_DIRS`. | DOES: Completes path list. | HOW: Ends list literal. | NEXT: Define `_needs_shim`.


def _needs_shim(module_name: str) -> bool:  # WHY: Never shadow a real installed package (like `fastapi` or `django` in Docker CI) with a stub! | DOES: Returns `True` iff the top-level package has no real import spec (or already holds a `__spec__ = None` shim). | HOW: Checks `sys.modules` first so `find_spec` never raises `ValueError: <pkg>.__spec__ is None`! | NEXT: Extract top-level package name and inspect `sys.modules` / `find_spec`.
    top_pkg = module_name.split(".")[0]  # WHY: Checking subpackage specs fails if parent isn't installed; check root package first. | DOES: Extracts top-level package identifier. | HOW: String `.split(".")[0]`. | NEXT: Check `sys.modules` cleanly before calling `find_spec`.
    if top_pkg in sys.modules:  # WHY: Calling `importlib.util.find_spec()` raises `ValueError` when a stub module with `__spec__=None` is already in `sys.modules`! | DOES: Detects whether loaded module is a stub (`__spec__ is None`) vs real module. | HOW: Membership + `getattr(..., "__spec__", None)`. | NEXT: Return `True` if it's a stub needing enrichment, else `False`.
        return getattr(sys.modules[top_pkg], "__spec__", None) is None  # WHY: Real packages always carry a non-None `ModuleSpec`; stubs carry `None`. | DOES: Allows enriching prior minimal stubs while protecting real packages. | HOW: Identity check against `None`. | NEXT: Probe filesystem safely with `find_spec` when not yet loaded.
    return importlib.util.find_spec(top_pkg) is None  # WHY: Safe non-executing check whether real dependency exists on disk. | DOES: Returns `True` when package is missing locally. | HOW: `find_spec` lookup. | NEXT: Define `_ensure_module` utility to attach/enrich `sys.modules` entries safely.


def _ensure_module(name: str, is_pkg: bool = False) -> types.ModuleType:  # WHY: Safely creates or reuses a `ModuleType` in `sys.modules` even if an earlier test installed a partial stub! | DOES: Returns `sys.modules[name]`, creating it with `__path__ = []` if `is_pkg=True`. | HOW: Checks `sys.modules.get(name)` cleanly. | NEXT: Reuse existing module object or create a new one.
    mod = sys.modules.get(name)  # WHY: Preserves references already imported by earlier tests (e.g., `test_distributed_invariants.py`). | DOES: Looks up existing module entry. | HOW: Dict `.get()`. | NEXT: Allocate if missing and mark package `__path__` when needed.
    if mod is None:  # WHY: Only allocate when module isn't registered yet. | DOES: Creates new `ModuleType`. | HOW: `types.ModuleType(name)`. | NEXT: Store in `sys.modules`.
        mod = types.ModuleType(name)  # WHY: Instantiates Python module object. | DOES: Creates stub module. | HOW: Stdlib `ModuleType`. | NEXT: Register in `sys.modules`.
        sys.modules[name] = mod  # WHY: Registers module immediately for recursive imports. | DOES: Inserts into `sys.modules`. | HOW: Dict assignment. | NEXT: Set `__path__` if package.
    if is_pkg and not hasattr(mod, "__path__"):  # WHY: Dotted imports (`from a.b import c`) require parent `a` to have a `__path__` attribute. | DOES: Marks module as package cleanly. | HOW: `setattr(mod, "__path__", [])`. | NEXT: Assign empty path list.
        mod.__path__ = []  # type: ignore[attr-defined]  # WHY: Empty `__path__` marks synthetic namespace package cleanly. | DOES: Sets `__path__`. | HOW: Attribute write. | NEXT: Return module object.
    return mod  # WHY: Returns initialized module object to shim installer. | DOES: Returns `mod`. | HOW: Return statement. | NEXT: Define `_IdentityDecorator` & lightweight Pydantic/FastAPI/Temporal/Django shims.


def _identity_decorator(*args: Any, **kwargs: Any):  # WHY: Supports both `@decorator` and `@decorator(...)` syntax cleanly in lightweight shims! | DOES: Returns decorated callable untouched when real decorator framework isn't installed. | HOW: Inspects single callable positional arg vs factory invocation. | NEXT: Return function directly or closure returning function.
    if len(args) == 1 and callable(args[0]) and not kwargs:  # WHY: Handles bare `@activity.defn` or `@workflow.defn` usage cleanly. | DOES: Returns wrapped callable immediately. | HOW: Callable check. | NEXT: Return `args[0]`.
        return args[0]  # WHY: Preserves original function reference untouched. | DOES: Returns target function. | HOW: Return statement. | NEXT: Otherwise return closure accepting the decorated target function.
    return lambda fn: fn  # WHY: Handles parameterized `@shared_task(bind=True)` or `@app.get("/path")` cleanly. | DOES: Returns identity wrapper lambda. | HOW: Closure returning `fn`. | NEXT: Implement `install_missing_shims()`.


def install_missing_shims() -> None:  # WHY: Idempotently wires missing third-party libraries so every microservice file imports cleanly in offline unit-test runners. | DOES: Prepends `SERVICE_DIRS` to `sys.path` and injects minimal stdlib shims for uninstalled dependencies. | HOW: Calls `_needs_shim` per library group before populating `sys.modules`. | NEXT: Add `SERVICE_DIRS` to `sys.path` without duplicates.
    for path in reversed(SERVICE_DIRS):  # WHY: Reverse insertion preserves preferred priority at `sys.path[0]`. | DOES: Adds service directory to `sys.path` if not already present. | HOW: String membership check before `insert(0, ...)`. | NEXT: Ensure path string is on `sys.path`.
        s = str(path)  # WHY: `sys.path` stores strings. | DOES: Converts `Path` to `str`. | HOW: `str(...)`. | NEXT: Insert at index 0 if missing.
        if s not in sys.path:  # WHY: Prevents duplicate path entries across multiple test imports. | DOES: Inserts unique path. | HOW: `insert(0, s)`. | NEXT: Insert `s` at `sys.path[0]`.
            sys.path.insert(0, s)  # WHY: Prepends service directory cleanly without duplicates. | DOES: Updates Python import search path. | HOW: List `.insert(0, ...)`. | NEXT: Install `aiokafka`, `grpc`, `asyncpg`, `redis`, `jwt`, `pydantic`, `fastapi`, `opentelemetry`, `temporalio`, `httpx`, AI SDKs, `pyspark`, `celery`, `pymongo`, and `django` shims when missing.

    if _needs_shim("aiokafka"):  # WHY: Shim `aiokafka` (`AIOKafkaConsumer`, `AIOKafkaProducer`) when absent locally. | DOES: Populates `aiokafka` stub safely. | HOW: Sets missing attributes without clobbering existing stub attrs. | NEXT: Attach `AIOKafkaConsumer` and `AIOKafkaProducer`.
        aiok = _ensure_module("aiokafka")  # WHY: Ensures module exists. | DOES: Gets/creates `aiokafka`. | HOW: `_ensure_module`. | NEXT: Add dummy classes if missing.
        if not hasattr(aiok, "AIOKafkaConsumer"):  # WHY: Avoids overwriting an existing attribute. | DOES: Sets `AIOKafkaConsumer`. | HOW: `hasattr` check. | NEXT: Set `AIOKafkaConsumer = object`.
            aiok.AIOKafkaConsumer = object  # type: ignore[attr-defined]  # WHY: Satisfies top-level import. | DOES: Assigns placeholder class. | HOW: Attribute write. | NEXT: Check `AIOKafkaProducer`.
        if not hasattr(aiok, "AIOKafkaProducer"):  # WHY: Avoids overwriting existing attribute. | DOES: Sets `AIOKafkaProducer`. | HOW: `hasattr` check. | NEXT: Set `AIOKafkaProducer = object`.
            aiok.AIOKafkaProducer = object  # type: ignore[attr-defined]  # WHY: Satisfies top-level import. | DOES: Assigns placeholder class. | HOW: Attribute write. | NEXT: Check `grpc`.

    if _needs_shim("grpc"):  # WHY: Shim `grpc`, `grpc.aio`, and `grpc_health.v1` when absent locally. | DOES: Populates gRPC stubs cleanly. | HOW: Uses `_ensure_module`. | NEXT: Create package hierarchy.
        grpc_mod = _ensure_module("grpc", is_pkg=True)  # WHY: Parent package. | DOES: Gets/creates `grpc`. | HOW: `_ensure_module`. | NEXT: Create `grpc.aio`.
        grpc_aio = _ensure_module("grpc.aio")  # WHY: Holds `ServerInterceptor`. | DOES: Gets/creates `grpc.aio`. | HOW: `_ensure_module`. | NEXT: Attach `ServerInterceptor`.
        grpc_aio.ServerInterceptor = getattr(grpc_aio, "ServerInterceptor", object)  # type: ignore[attr-defined]  # WHY: Base class for `TracingServerInterceptor`. | DOES: Sets fallback base. | HOW: `getattr`. | NEXT: Link `grpc.aio`.
        grpc_mod.aio = grpc_aio  # type: ignore[attr-defined]  # WHY: Enables attribute traversal `grpc.aio`. | DOES: Binds `.aio`. | HOW: Attribute write. | NEXT: Stub `grpc_health.v1`.
        _ensure_module("grpc_health", is_pkg=True)  # WHY: Parent package for `grpc_health.v1`. | DOES: Registers `grpc_health`. | HOW: `_ensure_module`. | NEXT: Populate `grpc_health.v1`.
        gh_v1 = _ensure_module("grpc_health.v1")  # WHY: Imported by `grpc_server.py`. | DOES: Gets/creates `grpc_health.v1`. | HOW: `_ensure_module`. | NEXT: Set dummy health attributes cleanly.
        gh_v1.health = getattr(gh_v1, "health", types.SimpleNamespace(aio=types.SimpleNamespace(HealthServicer=object)))  # type: ignore[attr-defined]  # WHY: Preserves compatibility with `test_distributed_invariants.py`. | DOES: Sets `health` namespace. | HOW: `getattr`. | NEXT: Set `health_pb2` and `health_pb2_grpc`.
        gh_v1.health_pb2 = getattr(gh_v1, "health_pb2", object)  # type: ignore[attr-defined]  # WHY: Satisfies import. | DOES: Sets placeholder. | HOW: `getattr`. | NEXT: Set `health_pb2_grpc`.
        gh_v1.health_pb2_grpc = getattr(gh_v1, "health_pb2_grpc", object)  # type: ignore[attr-defined]  # WHY: Satisfies import. | DOES: Sets placeholder. | HOW: `getattr`. | NEXT: Check `asyncpg`.

    if _needs_shim("asyncpg"):  # WHY: Allows `import asyncpg` in `agents.py`, `rag_pipeline.py`, and `main.py` locally. | DOES: Registers stub `asyncpg` exposing `Pool` & `create_pool`. | HOW: `_ensure_module`. | NEXT: Attach `Pool` and `create_pool`.
        apg = _ensure_module("asyncpg")  # WHY: Creates stub module. | DOES: Registers `asyncpg`. | HOW: `_ensure_module`. | NEXT: Set `Pool` and `create_pool`.
        apg.Pool = object  # type: ignore[attr-defined]  # WHY: Type annotation target. | DOES: Sets `Pool`. | HOW: Attribute write. | NEXT: Set dummy async `create_pool`.
        apg.create_pool = lambda *a, **kw: None  # type: ignore[attr-defined]  # WHY: Satisfies attribute references cleanly. | DOES: Sets `create_pool`. | HOW: Lambda. | NEXT: Check `redis`.

    if _needs_shim("redis"):  # WHY: Satisfies `import redis.asyncio as aioredis` in `main.py`. | DOES: Registers `redis` + `redis.asyncio`. | HOW: `_ensure_module`. | NEXT: Expose `Redis` and `from_url`.
        r_pkg = _ensure_module("redis", is_pkg=True)  # WHY: Parent package. | DOES: Registers `redis`. | HOW: `_ensure_module`. | NEXT: Create `redis.asyncio`.
        r_aio = _ensure_module("redis.asyncio")  # WHY: Target submodule. | DOES: Registers `redis.asyncio`. | HOW: `_ensure_module`. | NEXT: Attach `Redis` and `from_url`.
        r_aio.Redis = object  # type: ignore[attr-defined]  # WHY: Type annotation target. | DOES: Sets `Redis`. | HOW: Attribute write. | NEXT: Set `from_url`.
        r_aio.from_url = lambda *a, **kw: None  # type: ignore[attr-defined]  # WHY: Satisfies module reference. | DOES: Sets `from_url`. | HOW: Lambda. | NEXT: Bind `.asyncio`.
        r_pkg.asyncio = r_aio  # type: ignore[attr-defined]  # WHY: Attribute traversal support. | DOES: Binds `redis.asyncio`. | HOW: Attribute write. | NEXT: Check `jwt`.

    if _needs_shim("jwt"):  # WHY: Allows `fastapi_gateway/app/security.py` to import cleanly without PyJWT installed. | DOES: Registers stub `PyJWTError`, `PyJWKClient`, and `decode`. | HOW: `_ensure_module`. | NEXT: Define lightweight `PyJWTError` exception class.
        jwt_mod = _ensure_module("jwt")  # WHY: Creates `jwt` stub. | DOES: Registers `jwt`. | HOW: `_ensure_module`. | NEXT: Create `PyJWTError`.
        class _PyJWTError(Exception):  # WHY: Allows `except jwt.PyJWTError as exc:` in `security.py` to work faithfully! | DOES: Subclasses `Exception`. | HOW: Empty exception subclass. | NEXT: Define dummy `PyJWKClient`.
            pass  # WHY: Minimal exception body. | DOES: Valid class body. | HOW: `pass`. | NEXT: Define dummy `PyJWKClient`.
        class _PyJWKClient:  # WHY: Supports `PyJWKClient(JWKS_URL, cache_keys=True, lifespan=3600)` instantiation at import time! | DOES: Stores URL & kwargs without making network calls at import time. | HOW: Accepts `*args, **kwargs`. | NEXT: Define `__init__` and `get_signing_key_from_jwt`.
            def __init__(self, *args: Any, **kwargs: Any) -> None:  # WHY: Accepts JWKS config kwargs cleanly. | DOES: No-op initializer. | HOW: Signature matching PyJWT. | NEXT: Add `get_signing_key_from_jwt`.
                pass  # WHY: No-op in stub mode. | DOES: Valid init body. | HOW: `pass`. | NEXT: Implement placeholder key lookup method.
            def get_signing_key_from_jwt(self, token: str) -> Any:  # WHY: Overridden/mocked in auth tests. | DOES: Raises `_PyJWTError` if unmocked. | HOW: Fails closed! | NEXT: Raise `_PyJWTError`.
                raise _PyJWTError("Stub PyJWKClient: mock signing key in unit tests")  # WHY: Never accidentally succeed without real crypto verification! | DOES: Fails closed. | HOW: Raises `_PyJWTError`. | NEXT: Bind attributes onto `jwt_mod`.
        jwt_mod.PyJWTError = _PyJWTError  # type: ignore[attr-defined]  # WHY: Used in `security.py` `except` clause. | DOES: Exposes `PyJWTError`. | HOW: Attribute write. | NEXT: Bind `PyJWKClient`.
        jwt_mod.PyJWKClient = _PyJWKClient  # type: ignore[attr-defined]  # WHY: Called at module top of `security.py`. | DOES: Exposes `PyJWKClient`. | HOW: Attribute write. | NEXT: Bind `decode`.
        jwt_mod.decode = lambda *a, **kw: {}  # type: ignore[attr-defined]  # WHY: Overridden/mocked in auth tests. | DOES: Exposes `jwt.decode`. | HOW: Lambda. | NEXT: Check `pydantic`.

    if _needs_shim("pydantic"):  # WHY: Lets `CDRIngestPayload`, `ClaimIntakePayload`, and `ClaimStatusPatchPayload` instantiate cleanly even without Pydantic v2 installed! | DOES: Provides clean `BaseModel` shim supporting field assignment, `model_dump()`, and `Field`/`ConfigDict`. | HOW: Subclasses `types.SimpleNamespace`-like lightweight class. | NEXT: Create `pydantic` module and core classes.
        pyd = _ensure_module("pydantic")  # WHY: Creates `pydantic` stub. | DOES: Registers `pydantic`. | HOW: `_ensure_module`. | NEXT: Define `_BaseModel`.
        class _BaseModel:  # WHY: Allows creating/dumping payload objects (`payload.model_dump()`) cleanly in unit tests! | DOES: Stores keyword attributes on instance and provides `.model_dump()`. | HOW: `__init__(**kwargs)` sets `self.__dict__`. | NEXT: Define `__init__` and `model_dump`.
            def __init__(self, **kwargs: Any) -> None:  # WHY: Mirrors Pydantic keyword initialization (`CDRIngestPayload(...)`). | DOES: Stores passed kwargs as instance attributes. | HOW: `self.__dict__.update(kwargs)`. | NEXT: Update instance dict.
                self.__dict__.update(kwargs)  # WHY: Exposes all passed fields directly as attributes (`payload.subscriber_id`). | DOES: Populates attributes. | HOW: `.update()`. | NEXT: Implement `.model_dump()`.
            def model_dump(self) -> dict[str, Any]:  # WHY: `main.py` unpacks `**payload.model_dump()` into Kafka dicts! | DOES: Returns shallow copy of `self.__dict__`. | HOW: `dict(self.__dict__)`. | NEXT: Return dict copy.
                return dict(self.__dict__)  # WHY: Safe shallow copy matching Pydantic v2 `.model_dump()`. | DOES: Returns field dict. | HOW: `dict(...)`. | NEXT: Bind `BaseModel`, `ConfigDict`, `Field`, and `field_validator`.
        pyd.BaseModel = _BaseModel  # type: ignore[attr-defined]  # WHY: Base class for request schemas. | DOES: Exposes `BaseModel`. | HOW: Attribute write. | NEXT: Bind `ConfigDict`.
        pyd.ConfigDict = lambda **kw: kw  # type: ignore[attr-defined]  # WHY: Returns config dict untouched. | DOES: Exposes `ConfigDict`. | HOW: Lambda. | NEXT: Bind `Field`.
        pyd.Field = lambda default=None, **kw: default  # type: ignore[attr-defined]  # WHY: Preserves defaults (`default=None`, `is_roaming=False`) when class body evaluates! | DOES: Exposes `Field`. | HOW: Lambda returning default. | NEXT: Bind `field_validator`.
        pyd.field_validator = _identity_decorator  # type: ignore[attr-defined]  # WHY: Keeps `@field_validator(...)` stacked above `@classmethod` harmless and callable! | DOES: Exposes `field_validator`. | HOW: Identity decorator. | NEXT: Check `fastapi`.

    if _needs_shim("fastapi"):  # WHY: Enables importing `fastapi_gateway.app.security` & `fastapi_gateway.app.main` in stdlib-only containers! | DOES: Registers minimal `fastapi`, `fastapi.security`, `fastapi.middleware.cors`, and `fastapi.responses` shims. | HOW: Implements real behavior for `HTTPException`, `status` codes, and `JSONResponse`! | NEXT: Build `fastapi` module tree.
        fa = _ensure_module("fastapi", is_pkg=True)  # WHY: Root FastAPI package. | DOES: Registers `fastapi`. | HOW: `_ensure_module`. | NEXT: Define real `HTTPException` subclassing `Exception` so `assertRaises(HTTPException)` verifies exact status_code & detail!
        class _HTTPException(Exception):  # WHY: Tests assert `exc.status_code == 403` / `401` / `404` / `429` directly on raised `HTTPException`! | DOES: Stores `status_code`, `detail`, and `headers`. | HOW: Subclasses `Exception`. | NEXT: Implement `__init__`.
            def __init__(self, status_code: int, detail: Any = None, headers: dict[str, str] | None = None) -> None:  # WHY: Matches FastAPI `HTTPException` constructor signature identically! | DOES: Stores status, detail, and headers. | HOW: `super().__init__(detail)`. | NEXT: Assign attributes cleanly.
                super().__init__(detail)  # WHY: Keeps `str(exc)` readable in test failure tracebacks. | DOES: Calls `Exception.__init__`. | HOW: Super call. | NEXT: Store properties.
                self.status_code = status_code  # WHY: Verified by RBAC/rate-limit assertions. | DOES: Sets `status_code`. | HOW: Assignment. | NEXT: Store `detail`.
                self.detail = detail  # WHY: Verified by error assertions. | DOES: Sets `detail`. | HOW: Assignment. | NEXT: Store `headers`.
                self.headers = headers or {}  # WHY: Preserves `Retry-After` headers for HTTP 429 checks! | DOES: Sets `headers`. | HOW: Dict fallback. | NEXT: Define `_FastAPI` stub app exposing pass-through `.get`/`.post`/`.patch` decorators.
        class _FastAPI:  # WHY: Allows `@app.get(...)`, `@app.post(...)`, `@app.patch(...)`, and `app.add_middleware(...)` without mutating/blocking handler functions! | DOES: Exposes no-op ASGI route decorators returning original async handler functions cleanly. | HOW: Decorator factory returning function directly so `await ingest_cdr(...)` stays directly callable! | NEXT: Implement `add_middleware`, `get`, `post`, and `patch`.
            def __init__(self, **kwargs: Any) -> None:  # WHY: Accepts `title`, `version`, `lifespan`, etc. cleanly. | DOES: Stores metadata kwargs. | HOW: Attribute storage. | NEXT: Store kwargs.
                self.meta = kwargs  # WHY: Inspectable if needed. | DOES: Saves kwargs. | HOW: Assignment. | NEXT: Define `add_middleware` and HTTP method decorators.
            def add_middleware(self, *args: Any, **kwargs: Any) -> None:  # WHY: Accepts `CORSMiddleware` registration cleanly. | DOES: No-op in shim. | HOW: `pass`. | NEXT: Define route decorator factory.
                pass  # WHY: No HTTP server needed during unit testing. | DOES: No-op. | HOW: `pass`. | NEXT: Add `.get`, `.post`, `.patch`.
            def get(self, *args: Any, **kwargs: Any): return _identity_decorator()  # WHY: Returns coroutine untouched so unit tests `await healthz()` directly! | DOES: Registers GET passthrough. | HOW: Identity factory. | NEXT: Add `.post`.
            def post(self, *args: Any, **kwargs: Any): return _identity_decorator()  # WHY: Returns `ingest_cdr`/`submit_claim` untouched for unit tests! | DOES: Registers POST passthrough. | HOW: Identity factory. | NEXT: Add `.patch`.
            def patch(self, *args: Any, **kwargs: Any): return _identity_decorator()  # WHY: Returns `update_claim_status` untouched for unit tests! | DOES: Registers PATCH passthrough. | HOW: Identity factory. | NEXT: Attach HTTP status constants onto `status` namespace.
        fa.FastAPI = _FastAPI  # type: ignore[attr-defined]  # WHY: Instantiated in `main.py`. | DOES: Exposes `FastAPI`. | HOW: Attribute write. | NEXT: Expose `HTTPException`.
        fa.HTTPException = _HTTPException  # type: ignore[attr-defined]  # WHY: Used in `security.py` and `main.py`. | DOES: Exposes `HTTPException`. | HOW: Attribute write. | NEXT: Expose `Depends`, `Header`, `Query`, `Request`, `Response`, and `status`.
        fa.Depends = lambda fn=None: fn  # type: ignore[attr-defined]  # WHY: Evaluates default dependency expressions cleanly. | DOES: Exposes `Depends`. | HOW: Lambda. | NEXT: Expose `Header` and `Query`.
        fa.Header = lambda default=None, **kw: default  # type: ignore[attr-defined]  # WHY: Evaluates parameter defaults cleanly. | DOES: Exposes `Header`. | HOW: Lambda. | NEXT: Expose `Query`.
        fa.Query = lambda default=None, **kw: default  # type: ignore[attr-defined]  # WHY: Preserves default values (`limit=50`, `anomaly_only=False`) on direct coroutine calls! | DOES: Exposes `Query`. | HOW: Lambda returning default! | NEXT: Expose `Request` & `Response`.
        fa.Request = type("Request", (), {})  # type: ignore[attr-defined]  # WHY: Type annotation target. | DOES: Defines dummy `Request`. | HOW: `type(...)`. | NEXT: Expose `Response`.
        fa.Response = type("Response", (), {"__init__": lambda self: setattr(self, "headers", {})})  # type: ignore[attr-defined]  # WHY: Provides real `.headers` dict when unit tests pass `Response()` into `enforce_rate_limit`! | DOES: Defines `Response` with `.headers` dict. | HOW: `type(...)`. | NEXT: Define HTTP status codes.
        fa.status = types.SimpleNamespace(  # type: ignore[attr-defined]  # WHY: `main.py` and `security.py` reference these exact status constants. | DOES: Exposes HTTP status integers. | HOW: `SimpleNamespace`. | NEXT: Populate 200, 202, 401, 403, 404, 429, 503.
            HTTP_200_OK=200, HTTP_202_ACCEPTED=202, HTTP_401_UNAUTHORIZED=401,  # WHY: Standard HTTP status integers. | DOES: Binds 200/202/401. | HOW: Kwargs. | NEXT: Add 403/404/429/503.
            HTTP_403_FORBIDDEN=403, HTTP_404_NOT_FOUND=404, HTTP_429_TOO_MANY_REQUESTS=429, HTTP_503_SERVICE_UNAVAILABLE=503,  # WHY: Matches all statuses raised/returned in gateway. | DOES: Binds 403/404/429/503. | HOW: Kwargs. | NEXT: Populate `fastapi.security`, `fastapi.middleware.cors`, and `fastapi.responses`.
        )  # WHY: Closes `status` namespace. | DOES: Finishes status constants. | HOW: Ends constructor. | NEXT: Stub `fastapi.security`.
        fa_sec = _ensure_module("fastapi.security")  # WHY: Imported by `security.py`. | DOES: Registers `fastapi.security`. | HOW: `_ensure_module`. | NEXT: Attach `HTTPBearer` and `HTTPAuthorizationCredentials`.
        fa_sec.HTTPBearer = lambda **kw: object()  # type: ignore[attr-defined]  # WHY: Instantiated at module top of `security.py`. | DOES: Exposes `HTTPBearer`. | HOW: Lambda. | NEXT: Expose `HTTPAuthorizationCredentials`.
        fa_sec.HTTPAuthorizationCredentials = types.SimpleNamespace  # type: ignore[attr-defined]  # WHY: Simple container with `.credentials` attribute! | DOES: Exposes `HTTPAuthorizationCredentials`. | HOW: Assigns `SimpleNamespace`. | NEXT: Stub `fastapi.middleware.cors`.
        _ensure_module("fastapi.middleware", is_pkg=True)  # WHY: Parent package. | DOES: Registers `fastapi.middleware`. | HOW: `_ensure_module`. | NEXT: Stub `fastapi.middleware.cors`.
        fa_cors = _ensure_module("fastapi.middleware.cors")  # WHY: Imported by `main.py`. | DOES: Registers `fastapi.middleware.cors`. | HOW: `_ensure_module`. | NEXT: Expose `CORSMiddleware`.
        fa_cors.CORSMiddleware = object  # type: ignore[attr-defined]  # WHY: Passed into `app.add_middleware`. | DOES: Exposes `CORSMiddleware`. | HOW: Attribute write. | NEXT: Stub `fastapi.responses` with testable `JSONResponse`.
        fa_resp = _ensure_module("fastapi.responses")  # WHY: `/readyz` returns `JSONResponse(status_code=..., content=...)`. | DOES: Registers `fastapi.responses`. | HOW: `_ensure_module`. | NEXT: Expose `JSONResponse` class storing `.status_code` & `.body_dict`/`content`.
        class _JSONResponse:  # WHY: Lets `/readyz` unit tests inspect `resp.status_code` and `resp.content` cleanly! | DOES: Stores `status_code` and `content`. | HOW: Lightweight class. | NEXT: Define `__init__`.
            def __init__(self, status_code: int = 200, content: Any = None) -> None:  # WHY: Matches FastAPI signature. | DOES: Stores status & JSON content. | HOW: Assignment. | NEXT: Assign attributes.
                self.status_code = status_code  # WHY: Checked by tests. | DOES: Sets status code. | HOW: Assignment. | NEXT: Assign content.
                self.content = content  # WHY: Checked by tests. | DOES: Sets content dict. | HOW: Assignment. | NEXT: Register `JSONResponse`.
        fa_resp.JSONResponse = _JSONResponse  # type: ignore[attr-defined]  # WHY: Used in `main.py` `/readyz`. | DOES: Exposes `JSONResponse`. | HOW: Attribute write. | NEXT: Check `opentelemetry`.

    if _needs_shim("opentelemetry"):  # WHY: Satisfies OpenTelemetry imports in `fastapi_gateway/app/main.py` offline. | DOES: Installs clean no-op tracing spans (`start_as_current_span` context manager). | HOW: Creates `opentelemetry.*` modules cleanly. | NEXT: Define `_Span` and `_Tracer`.
        otel = _ensure_module("opentelemetry", is_pkg=True)  # WHY: Parent package. | DOES: Registers `opentelemetry`. | HOW: `_ensure_module`. | NEXT: Build dummy span context manager.
        class _Span:  # WHY: Supports `with tracer.start_as_current_span(...) as span: span.set_attribute(...)` cleanly! | DOES: Context manager recording no-op attributes. | HOW: `__enter__`/`__exit__`. | NEXT: Implement context protocol + `set_attribute`.
            def __enter__(self): return self  # WHY: Returns `span` inside `with ... as span:`. | DOES: Enters context. | HOW: Returns `self`. | NEXT: Define `__exit__`.
            def __exit__(self, *a): return False  # WHY: Never suppresses real exceptions! | DOES: Exits context cleanly. | HOW: Returns `False`. | NEXT: Define `set_attribute`.
            def set_attribute(self, k: str, v: Any) -> None: pass  # WHY: Accepts trace attributes harmlessly. | DOES: No-op. | HOW: `pass`. | NEXT: Expose `otel.trace`.
        otel.trace = types.SimpleNamespace(  # type: ignore[attr-defined]  # WHY: Exposes `set_tracer_provider` and `get_tracer`. | DOES: Binds `trace` facade. | HOW: `SimpleNamespace`. | NEXT: Return dummy tracer with `start_as_current_span`.
            set_tracer_provider=lambda p: None,  # WHY: Called at module top of `main.py`. | DOES: No-op setter. | HOW: Lambda. | NEXT: Return tracer object.
            get_tracer=lambda name: types.SimpleNamespace(start_as_current_span=lambda *a, **kw: _Span()),  # WHY: Returns usable tracer object. | DOES: Binds `get_tracer`. | HOW: Lambda returning `SimpleNamespace`. | NEXT: Stub remaining OpenTelemetry submodules cleanly.
        )  # WHY: Closes `otel.trace`. | DOES: Completes trace shim. | HOW: Ends constructor. | NEXT: Register exporter/instrumentation/sdk submodules.
        _ensure_module("opentelemetry.exporter", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register otlp hierarchy.
        _ensure_module("opentelemetry.exporter.otlp", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register proto hierarchy.
        _ensure_module("opentelemetry.exporter.otlp.proto", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register grpc hierarchy.
        _ensure_module("opentelemetry.exporter.otlp.proto.grpc", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register `trace_exporter`.
        otel_exp = _ensure_module("opentelemetry.exporter.otlp.proto.grpc.trace_exporter")  # WHY: Imported in `main.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Add `OTLPSpanExporter`.
        otel_exp.OTLPSpanExporter = lambda **kw: object()  # type: ignore[attr-defined]  # WHY: Called in `main.py`. | DOES: Exposes stub exporter. | HOW: Lambda. | NEXT: Register instrumentation submodule.
        _ensure_module("opentelemetry.instrumentation", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register `fastapi` instrumentation.
        otel_inst = _ensure_module("opentelemetry.instrumentation.fastapi")  # WHY: Imported in `main.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Expose `FastAPIInstrumentor`.
        otel_inst.FastAPIInstrumentor = types.SimpleNamespace(instrument_app=lambda app: None)  # type: ignore[attr-defined]  # WHY: Called once at module import of `main.py`. | DOES: Exposes `instrument_app`. | HOW: `SimpleNamespace`. | NEXT: Register SDK submodules (`resources`, `trace`, `trace.export`).
        _ensure_module("opentelemetry.sdk", is_pkg=True)  # WHY: Parent package. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Register `resources`.
        otel_res = _ensure_module("opentelemetry.sdk.resources")  # WHY: Imported in `main.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Expose `Resource`.
        otel_res.Resource = types.SimpleNamespace(create=lambda d: d)  # type: ignore[attr-defined]  # WHY: Called at module top. | DOES: Exposes `Resource.create`. | HOW: `SimpleNamespace`. | NEXT: Register `sdk.trace`.
        otel_sdk_tr = _ensure_module("opentelemetry.sdk.trace", is_pkg=True)  # WHY: Imported in `main.py`. | DOES: Registers package. | HOW: `_ensure_module`. | NEXT: Expose `TracerProvider`.
        otel_sdk_tr.TracerProvider = lambda **kw: types.SimpleNamespace(add_span_processor=lambda p: None)  # type: ignore[attr-defined]  # WHY: Called at module top. | DOES: Exposes `TracerProvider`. | HOW: Lambda. | NEXT: Register `sdk.trace.export`.
        otel_sdk_exp = _ensure_module("opentelemetry.sdk.trace.export")  # WHY: Imported in `main.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Expose `BatchSpanProcessor`.
        otel_sdk_exp.BatchSpanProcessor = lambda exp: exp  # type: ignore[attr-defined]  # WHY: Wraps exporter. | DOES: Exposes `BatchSpanProcessor`. | HOW: Lambda. | NEXT: Check `temporalio`.

    if _needs_shim("temporalio"):  # WHY: Allows importing `temporal_workflows.py` & `worker.py` and executing `ClaimAdjudicationWorkflow` / `NetworkSLARemediationWorkflow` cleanly in unit tests! | DOES: Provides lightweight `temporalio.activity`, `temporalio.workflow`, `RetryPolicy`, `Worker`, and `Client`. | HOW: Exposes controllable `execute_activity` hook on `workflow` for unit tests! | NEXT: Build `temporalio` package tree.
        tio = _ensure_module("temporalio", is_pkg=True)  # WHY: Root package. | DOES: Registers `temporalio`. | HOW: `_ensure_module`. | NEXT: Build `activity` submodule.
        class _DummyActivityLogger:  # WHY: Supports `activity.logger.info(...)` / `.warning(...)` inside `@activity.defn` bodies! | DOES: Provides no-op/delegating info/warning methods. | HOW: Thin class. | NEXT: Define methods.
            def info(self, *a: Any, **kw: Any) -> None: pass  # WHY: Accepts logger args cleanly. | DOES: No-op. | HOW: `pass`. | NEXT: Define `warning`.
            def warning(self, *a: Any, **kw: Any) -> None: pass  # WHY: Accepts logger args cleanly. | DOES: No-op. | HOW: `pass`. | NEXT: Build `activity` module.
        tio_act = _ensure_module("temporalio.activity")  # WHY: Imported by `temporal_workflows.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Attach `defn` and `logger`.
        tio_act.defn = _identity_decorator  # type: ignore[attr-defined]  # WHY: Keeps activity coroutines directly awaitable in unit tests! | DOES: Exposes `@activity.defn`. | HOW: Identity decorator. | NEXT: Attach `logger`.
        tio_act.logger = _DummyActivityLogger()  # type: ignore[attr-defined]  # WHY: Used inside `release_claim_reserve` & `run_ai_fraud_triage`. | DOES: Exposes `activity.logger`. | HOW: Instance assignment. | NEXT: Build `temporalio.workflow` submodule.
        tio_wf = _ensure_module("temporalio.workflow")  # WHY: Imported by `temporal_workflows.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Attach `defn`, `run`, `unsafe`, and async `execute_activity`.
        tio_wf.defn = _identity_decorator  # type: ignore[attr-defined]  # WHY: Keeps workflow class instantiable in unit tests! | DOES: Exposes `@workflow.defn`. | HOW: Identity decorator. | NEXT: Attach `workflow.run`.
        tio_wf.run = _identity_decorator  # type: ignore[attr-defined]  # WHY: Keeps `@workflow.run` async method directly awaitable in unit tests! | DOES: Exposes `@workflow.run`. | HOW: Identity decorator. | NEXT: Attach `workflow.unsafe.imports_passed_through()` no-op context manager.
        class _PassThroughCM:  # WHY: Supports `with workflow.unsafe.imports_passed_through():` cleanly. | DOES: No-op context manager. | HOW: `__enter__`/`__exit__`. | NEXT: Define methods.
            def __enter__(self): return self  # WHY: Context enter. | DOES: Returns self. | HOW: Return. | NEXT: Context exit.
            def __exit__(self, *a): return False  # WHY: Propagates exceptions normally. | DOES: Returns `False`. | HOW: Return. | NEXT: Attach onto `workflow.unsafe`.
        tio_wf.unsafe = types.SimpleNamespace(imports_passed_through=lambda: _PassThroughCM())  # type: ignore[attr-defined]  # WHY: Used by `temporal_workflows.py` if sandbox pass-through is needed. | DOES: Exposes `unsafe`. | HOW: `SimpleNamespace`. | NEXT: Attach async `execute_activity` dispatching directly to the passed activity coroutine!
        async def _default_execute_activity(fn: Any, *args: Any, args_list: Any = None, **kwargs: Any) -> Any:  # WHY: Lets unit tests run `ClaimAdjudicationWorkflow().run(...)` end-to-end while mocking/patching the underlying `@activity.defn` functions! | DOES: Invokes `fn(*activity_args)` directly when real Temporal worker runtime isn't active. | HOW: Reads positional `args` or Temporal's `args=[...]` keyword parameter! | NEXT: Unpack `kwargs.get("args")` cleanly and await `fn`.
            call_args = kwargs.get("args", args)  # WHY: Temporal accepts either single positional arg or `args=[arg1, arg2, ...]`! | DOES: Resolves exact arguments passed to activity. | HOW: Keyword lookup falling back to `*args`. | NEXT: Invoke `fn(*call_args)`.
            res = fn(*call_args)  # WHY: Executes wrapped or mocked activity function directly! | DOES: Calls activity function. | HOW: Tuple unpacking. | NEXT: Await if coroutine (`hasattr(res, "__await__")`).
            if hasattr(res, "__await__"):  # WHY: Supports both `AsyncMock` / async functions and sync mocks cleanly. | DOES: Awaits awaitables. | HOW: `hasattr(..., "__await__")`. | NEXT: Return awaited result.
                return await res  # WHY: Unwraps coroutine result. | DOES: Returns awaited value. | HOW: `await`. | NEXT: Return non-awaitable directly.
            return res  # WHY: Supports sync helper mocks cleanly. | DOES: Returns sync value. | HOW: Return. | NEXT: Assign onto `tio_wf.execute_activity`.
        tio_wf.execute_activity = _default_execute_activity  # type: ignore[attr-defined]  # WHY: Connects workflows straight to activities in unit tests! | DOES: Exposes `execute_activity`. | HOW: Attribute write. | NEXT: Bind `tio.activity` and `tio.workflow` plus `common`, `worker`, and `client`.
        tio.activity = tio_act  # type: ignore[attr-defined]  # WHY: Supports `from temporalio import activity`. | DOES: Binds submodule. | HOW: Attribute write. | NEXT: Bind `workflow`.
        tio.workflow = tio_wf  # type: ignore[attr-defined]  # WHY: Supports `from temporalio import workflow`. | DOES: Binds submodule. | HOW: Attribute write. | NEXT: Register `temporalio.common`, `temporalio.worker`, and `temporalio.client`.
        tio_common = _ensure_module("temporalio.common")  # WHY: Holds `RetryPolicy`. | DOES: Registers `temporalio.common`. | HOW: `_ensure_module`. | NEXT: Define `RetryPolicy`.
        tio_common.RetryPolicy = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Stores retry policy arguments inspectably! | DOES: Exposes `RetryPolicy`. | HOW: Lambda. | NEXT: Register `temporalio.worker` and `temporalio.client`.
        tio_worker = _ensure_module("temporalio.worker")  # WHY: Imported by `worker.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Expose `Worker`.
        tio_worker.Worker = lambda *a, **kw: types.SimpleNamespace(run=lambda: None)  # type: ignore[attr-defined]  # WHY: Placeholder worker constructor. | DOES: Exposes `Worker`. | HOW: Lambda. | NEXT: Register `temporalio.client`.
        tio_client = _ensure_module("temporalio.client")  # WHY: Imported by `worker.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Expose `Client`.
        tio_client.Client = types.SimpleNamespace(connect=lambda *a, **kw: None)  # type: ignore[attr-defined]  # WHY: Placeholder client class. | DOES: Exposes `Client`. | HOW: `SimpleNamespace`. | NEXT: Check `httpx`.

    if _needs_shim("httpx"):  # WHY: Used inside `temporal_workflows.py` when calling AI RAG / NOC webhook. | DOES: Registers stub `httpx`. | HOW: `_ensure_module`. | NEXT: Expose `AsyncClient`.
        hx = _ensure_module("httpx")  # WHY: Creates `httpx` stub. | DOES: Registers `httpx`. | HOW: `_ensure_module`. | NEXT: Add dummy `AsyncClient`.
        hx.AsyncClient = object  # type: ignore[attr-defined]  # WHY: Mocked cleanly in unit tests when exercising HTTP paths. | DOES: Sets `AsyncClient`. | HOW: Attribute write. | NEXT: Check `google.genai`, `openai`, and `anthropic` for `ai_rag_orchestrator` tests!

    if _needs_shim("google"):  # WHY: Shim `google.genai` and `google.genai.types` for `ai_rag_orchestrator` tests offline. | DOES: Registers `google`, `google.genai`, and `google.genai.types`. | HOW: Package stubs with real `SimpleNamespace` Schema/Content/Part factories. | NEXT: Build `google` -> `genai` -> `types`.
        g_pkg = _ensure_module("google", is_pkg=True)  # WHY: Namespace root package. | DOES: Registers `google`. | HOW: `_ensure_module`. | NEXT: Register `google.genai`.
        g_genai = _ensure_module("google.genai", is_pkg=True)  # WHY: Holds `Client` & `types`. | DOES: Registers `google.genai`. | HOW: `_ensure_module`. | NEXT: Register `google.genai.types`.
        g_types = _ensure_module("google.genai.types")  # WHY: Provides `Tool`, `FunctionDeclaration`, `Schema`, `Type`, `GenerateContentConfig`, `Content`, `Part`. | DOES: Registers `google.genai.types`. | HOW: `_ensure_module`. | NEXT: Populate minimal `types` factory helpers.
        g_types.Tool = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Records declared tools cleanly. | DOES: Exposes `Tool`. | HOW: Lambda. | NEXT: Expose `FunctionDeclaration`.
        g_types.FunctionDeclaration = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Records tool metadata. | DOES: Exposes `FunctionDeclaration`. | HOW: Lambda. | NEXT: Expose `Schema` and `Type`.
        g_types.Schema = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Records JSON Schema. | DOES: Exposes `Schema`. | HOW: Lambda. | NEXT: Expose `Type` enum constants.
        g_types.Type = types.SimpleNamespace(OBJECT="OBJECT", STRING="STRING")  # type: ignore[attr-defined]  # WHY: Matches `types.Type.OBJECT` / `STRING` in `agents.py`. | DOES: Exposes `Type`. | HOW: `SimpleNamespace`. | NEXT: Expose `GenerateContentConfig`, `Content`, and `Part`.
        g_types.GenerateContentConfig = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Records generation config. | DOES: Exposes `GenerateContentConfig`. | HOW: Lambda. | NEXT: Expose `Content` and `Part`.
        g_types.Content = lambda **kw: types.SimpleNamespace(**kw)  # type: ignore[attr-defined]  # WHY: Structures multi-turn history messages cleanly in tests! | DOES: Exposes `Content`. | HOW: Lambda. | NEXT: Expose `Part.from_function_response`.
        g_types.Part = types.SimpleNamespace(from_function_response=lambda **kw: types.SimpleNamespace(function_response=kw))  # type: ignore[attr-defined]  # WHY: Preserves tool response structure cleanly for inspection in `agents.py` tests! | DOES: Exposes `Part.from_function_response`. | HOW: `SimpleNamespace`. | NEXT: Wire `genai.Client` & `genai.types`.
        g_genai.Client = lambda **kw: types.SimpleNamespace(models=types.SimpleNamespace())  # type: ignore[attr-defined]  # WHY: Allows `MultiLLMRouter.__init__` and `HybridRAGRetriever.__init__` to instantiate offline! | DOES: Exposes `Client`. | HOW: Lambda. | NEXT: Link `g_genai.types` & `g_pkg.genai`.
        g_genai.types = g_types  # type: ignore[attr-defined]  # WHY: Supports `from google.genai import types`. | DOES: Binds `.types`. | HOW: Attribute write. | NEXT: Bind `google.genai`.
        g_pkg.genai = g_genai  # type: ignore[attr-defined]  # WHY: Supports `from google import genai`. | DOES: Binds `.genai`. | HOW: Attribute write. | NEXT: Check `openai` and `anthropic`.

    if _needs_shim("openai"):  # WHY: Allows `MultiLLMRouter` to instantiate offline cleanly. | DOES: Registers stub `AsyncOpenAI`. | HOW: `_ensure_module`. | NEXT: Attach `AsyncOpenAI`.
        oa = _ensure_module("openai")  # WHY: Creates `openai` stub. | DOES: Registers `openai`. | HOW: `_ensure_module`. | NEXT: Expose `AsyncOpenAI`.
        oa.AsyncOpenAI = lambda **kw: types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace()))  # type: ignore[attr-defined]  # WHY: Instantiated in `MultiLLMRouter.__init__`. | DOES: Exposes `AsyncOpenAI`. | HOW: Lambda. | NEXT: Check `anthropic`.

    if _needs_shim("anthropic"):  # WHY: Allows `MultiLLMRouter` to instantiate offline cleanly. | DOES: Registers stub `AsyncAnthropic`. | HOW: `_ensure_module`. | NEXT: Attach `AsyncAnthropic`.
        an = _ensure_module("anthropic")  # WHY: Creates `anthropic` stub. | DOES: Registers `anthropic`. | HOW: `_ensure_module`. | NEXT: Expose `AsyncAnthropic`.
        an.AsyncAnthropic = lambda **kw: types.SimpleNamespace(messages=types.SimpleNamespace())  # type: ignore[attr-defined]  # WHY: Instantiated in `MultiLLMRouter.__init__`. | DOES: Exposes `AsyncAnthropic`. | HOW: Lambda. | NEXT: Check `pyspark`, `celery`, `pymongo`, `django`, and `rest_framework`.

    if _needs_shim("pyspark"):  # WHY: Lets unit tests verify `run_hourly_etl` DataFrame DAG calls cleanly with a mock `SparkSession`! | DOES: Registers `pyspark.sql` exposing `SparkSession` and `functions`. | HOW: `_ensure_module`. | NEXT: Build `pyspark.sql`.
        ps = _ensure_module("pyspark", is_pkg=True)  # WHY: Root package. | DOES: Registers `pyspark`. | HOW: `_ensure_module`. | NEXT: Build `pyspark.sql`.
        ps_sql = _ensure_module("pyspark.sql")  # WHY: Imported in `etl_spark_job.py`. | DOES: Registers `pyspark.sql`. | HOW: `_ensure_module`. | NEXT: Expose `SparkSession` and `functions`.
        ps_sql.SparkSession = types.SimpleNamespace(builder=types.SimpleNamespace())  # type: ignore[attr-defined]  # WHY: Patched/verified cleanly in Spark ETL tests! | DOES: Exposes `SparkSession`. | HOW: `SimpleNamespace`. | NEXT: Expose `functions`.
        class _ColExpr:  # WHY: Python special dunder operators (`/__truediv__`) only dispatch on a real class, never `SimpleNamespace`! | DOES: Supports `F.col("ts_ms") / 1000` cleanly in unit tests. | HOW: Custom `__init__` + `__truediv__`. | NEXT: Define methods cleanly.
            def __init__(self, col_name: str) -> None: self.col_name = col_name  # WHY: Captures column name string. | DOES: Stores `col_name`. | HOW: Assignment. | NEXT: Implement `__truediv__`.
            def __truediv__(self, other: Any) -> str: return f"col({self.col_name})/{other}"  # WHY: Evaluates Spark division expression cleanly. | DOES: Returns readable expression string. | HOW: f-string. | NEXT: Populate `ps_sql.functions`.
        ps_sql.functions = types.SimpleNamespace(  # type: ignore[attr-defined]  # WHY: Supplies Spark SQL expression helpers referenced in `etl_spark_job.py`. | DOES: Exposes `col`, `to_timestamp`, `date_trunc`, `count`, `sum`, `expr`. | HOW: `SimpleNamespace`. | NEXT: Bind expression builders returning inspectable strings/mocks.
            col=lambda c: _ColExpr(c),  # WHY: Supports `F.col("ts_ms") / 1000` inside `run_hourly_etl`! | DOES: Models Spark column division cleanly. | HOW: Instantiates `_ColExpr`. | NEXT: Add remaining SQL helpers.
            to_timestamp=lambda x: f"to_timestamp({x})",  # WHY: Supports `F.to_timestamp(...)`. | DOES: Returns string expression. | HOW: Lambda. | NEXT: Add `date_trunc`.
            date_trunc=lambda u, x: f"date_trunc({u},{x})",  # WHY: Supports `F.date_trunc("hour", ...)`. | DOES: Returns string expression. | HOW: Lambda. | NEXT: Add `count`, `sum`, and `expr` returning `.alias()` objects!
            count=lambda x: types.SimpleNamespace(alias=lambda a: f"count({x}) AS {a}"),  # WHY: Supports `F.count("*").alias(...)`. | DOES: Returns aliasable expr. | HOW: Lambda. | NEXT: Add `sum`.
            sum=lambda x: types.SimpleNamespace(alias=lambda a: f"sum({x}) AS {a}"),  # WHY: Supports `F.sum(...).alias(...)`. | DOES: Returns aliasable expr. | HOW: Lambda. | NEXT: Add `expr`.
            expr=lambda x: types.SimpleNamespace(alias=lambda a: f"expr({x}) AS {a}"),  # WHY: Supports `F.expr(...).alias(...)`. | DOES: Returns aliasable expr. | HOW: Lambda. | NEXT: Link `ps.sql`.
        )  # WHY: Closes `ps_sql.functions`. | DOES: Finishes Spark functions shim. | HOW: Ends constructor. | NEXT: Link `ps.sql` onto `ps`.
        ps.sql = ps_sql  # type: ignore[attr-defined]  # WHY: Supports attribute traversal. | DOES: Binds `.sql`. | HOW: Attribute write. | NEXT: Check `celery`, `pymongo`, `rest_framework`, and `django`.

    if _needs_shim("celery"):  # WHY: Lets `@shared_task(...)` functions inside `apps/insurance/tasks.py` run directly as normal functions in unit tests! | DOES: Registers `celery` exposing `shared_task` identity decorator. | HOW: `_ensure_module`. | NEXT: Expose `shared_task`.
        cel = _ensure_module("celery")  # WHY: Creates `celery` stub. | DOES: Registers `celery`. | HOW: `_ensure_module`. | NEXT: Attach `_identity_decorator`.
        cel.shared_task = _identity_decorator  # type: ignore[attr-defined]  # WHY: Allows `post_claim_settlement_ledger(None, ...)` direct unit testing! | DOES: Exposes `shared_task`. | HOW: Assignment. | NEXT: Check `pymongo`.

    if _needs_shim("pymongo"):  # WHY: Enables importing `apps/insurance/tasks.py` cleanly without PyMongo installed. | DOES: Registers `pymongo.MongoClient` stub. | HOW: `_ensure_module`. | NEXT: Attach `MongoClient`.
        pm = _ensure_module("pymongo")  # WHY: Creates `pymongo` stub. | DOES: Registers `pymongo`. | HOW: `_ensure_module`. | NEXT: Attach placeholder `MongoClient`.
        pm.MongoClient = lambda *a, **kw: None  # type: ignore[attr-defined]  # WHY: Patched cleanly in unit tests. | DOES: Exposes `MongoClient`. | HOW: Lambda. | NEXT: Check `rest_framework` and `django`.

    if _needs_shim("rest_framework"):  # WHY: Enables importing `apps/core/permissions.py` and exercising `TelecomRBACPermission`, `InsuranceRBACPermission`, and `BillingLedgerRBACPermission`! | DOES: Registers `rest_framework.permissions` exposing `BasePermission`. | HOW: `_ensure_module`. | NEXT: Build `rest_framework.permissions`.
        rf = _ensure_module("rest_framework", is_pkg=True)  # WHY: Root DRF package. | DOES: Registers `rest_framework`. | HOW: `_ensure_module`. | NEXT: Build `rest_framework.permissions`.
        rf_perm = _ensure_module("rest_framework.permissions")  # WHY: Imported in `apps/core/permissions.py`. | DOES: Registers submodule. | HOW: `_ensure_module`. | NEXT: Attach `BasePermission = object`.
        rf_perm.BasePermission = object  # type: ignore[attr-defined]  # WHY: Valid base class for permission subclasses. | DOES: Exposes `BasePermission`. | HOW: Attribute write. | NEXT: Check `django`.

    if _needs_shim("django"):  # WHY: Enables importing Django ORM model classes (e.g. `apps.billing_ledger.models.BillingLedgerEntry`) so `tasks.py` tests execute cleanly! | DOES: Registers minimal `django.db.models` and `django.db.migrations` placeholders. | HOW: `_ensure_module`. | NEXT: Build `django.db.models`.
        dj = _ensure_module("django", is_pkg=True)  # WHY: Root Django package. | DOES: Registers `django`. | HOW: `_ensure_module`. | NEXT: Build `django.db`.
        dj_db = _ensure_module("django.db", is_pkg=True)  # WHY: DB package. | DOES: Registers `django.db`. | HOW: `_ensure_module`. | NEXT: Build `django.db.models`.
        dj_models = _ensure_module("django.db.models", is_pkg=True)  # WHY: Imported by `models.py`. | DOES: Registers `django.db.models`. | HOW: `_ensure_module`. | NEXT: Provide lightweight `Model`, `Index`, `CheckConstraint`, `Q`, and field factory helpers!
        class _DummyModel:  # WHY: Gives Django ORM model subclasses a stub `.objects` manager cleanly patched in unit tests! | DOES: Provides class attribute `objects = SimpleNamespace()` and `Meta` tolerance. | HOW: Minimal class. | NEXT: Attach `.objects`.
            objects = types.SimpleNamespace()  # WHY: Tests mock `BillingLedgerEntry.objects.get_or_create` cleanly! | DOES: Exposes `objects`. | HOW: `SimpleNamespace`. | NEXT: Populate Django field types and `django.db.models.F`.
        dj_models.Model = _DummyModel  # type: ignore[attr-defined]  # WHY: Base class for `BillingLedgerEntry`. | DOES: Exposes `Model`. | HOW: Assignment. | NEXT: Populate common ORM field constructors returning dummy placeholders.
        for _fname in (  # WHY: `billing_ledger/models.py` uses these field/index/constraint classes at class-definition time! | DOES: Populates dummy Django ORM symbols onto `dj_models`. | HOW: Loop with `setattr`. | NEXT: List ORM field & index symbols.
            "BigAutoField", "CharField", "BigIntegerField", "DateTimeField", "BooleanField",  # WHY: Core scalar fields. | DOES: Listed for registration. | HOW: Tuple slice. | NEXT: Add numeric/JSON/FK/constraint symbols.
            "DecimalField", "FloatField", "IntegerField", "TextField", "DateField", "JSONField",  # WHY: Remaining model fields. | DOES: Listed for registration. | HOW: Tuple slice. | NEXT: Add constraints & indexes.
            "ForeignKey", "CASCADE", "Index", "CheckConstraint", "Q", "F",  # WHY: Keys, indexes, constraints, and expressions. | DOES: Listed for registration. | HOW: Tuple slice. | NEXT: Bind each symbol safely.
        ):  # WHY: Closes symbol tuple. | DOES: Iterates names. | HOW: `for` loop. | NEXT: Bind factory callable or constant.
            setattr(dj_models, _fname, (lambda *a, **kw: types.SimpleNamespace(args=a, kwargs=kw)) if _fname != "CASCADE" else "CASCADE")  # WHY: Evaluates class body fields and `Meta` indexes/constraints cleanly without hitting a DB! | DOES: Assigns callable stub or `"CASCADE"` string. | HOW: Conditional `setattr`. | NEXT: Link `dj.db` and `dj_db.models`.
        dj_db.models = dj_models  # type: ignore[attr-defined]  # WHY: Attribute traversal support. | DOES: Binds `.models`. | HOW: Attribute write. | NEXT: Bind `django.db`.
        dj.db = dj_db  # type: ignore[attr-defined]  # WHY: Attribute traversal support. | DOES: Binds `.db`. | HOW: Attribute write. | NEXT: Define reusable fake asyncpg pool (`DummyAsyncPool`) for DB-backed service tests!


class DummyPGConnection:  # WHY: Records exact parameterized SQL queries & bind arguments across FastAPI, Kafka, Temporal, and AI RAG tests without needing Postgres running! | DOES: Simulates `asyncpg.Connection` (`execute`, `fetchrow`, `fetch`, `fetchval`, `transaction`, `close`). | HOW: Returns canned rows/handlers configured per test while recording every query in `.queries`. | NEXT: Define `__init__` accepting canned responses.
    def __init__(self, *, fetchrow_fn: Any = None, fetch_fn: Any = None, fetchval_fn: Any = None, execute_fn: Any = None) -> None:  # WHY: Lets each test inject custom query handlers cleanly. | DOES: Stores callbacks and initializes `queries` / `closed` state. | HOW: Keyword-only optional callbacks. | NEXT: Initialize list and flags.
        self.queries: list[tuple[str, tuple[Any, ...]]] = []  # WHY: Lets tests assert SQL semantics (e.g. `ON CONFLICT DO NOTHING`, `FOR UPDATE SKIP LOCKED`, parameterized `$1` args!). | DOES: Records `(sql, args)` tuples executed. | HOW: Typed list. | NEXT: Store callback handlers and connection flags.
        self.closed = False  # WHY: Lets tests verify `finally: await conn.close()` ran without socket leaks! | DOES: Tracks `.close()` call. | HOW: Bool flag. | NEXT: Track active transaction count.
        self.transactions = 0  # WHY: Confirms atomic `async with conn.transaction():` blocks executed cleanly! | DOES: Counts entered transactions. | HOW: Integer counter. | NEXT: Save optional callback handlers.
        self._fetchrow_fn = fetchrow_fn  # WHY: Optional handler for `fetchrow`. | DOES: Stores callback. | HOW: Assignment. | NEXT: Store `fetch_fn`, `fetchval_fn`, `execute_fn`.
        self._fetch_fn = fetch_fn  # WHY: Optional handler for `fetch`. | DOES: Stores callback. | HOW: Assignment. | NEXT: Store `fetchval_fn`.
        self._fetchval_fn = fetchval_fn  # WHY: Optional handler for `fetchval`. | DOES: Stores callback. | HOW: Assignment. | NEXT: Store `execute_fn`.
        self._execute_fn = execute_fn  # WHY: Optional handler for `execute`. | DOES: Stores callback. | HOW: Assignment. | NEXT: Implement async transaction context manager and SQL methods.

    def transaction(self):  # WHY: Matches `async with conn.transaction():` in `asyncpg`. | DOES: Returns async context manager incrementing `self.transactions`. | HOW: Inner `_Tx` helper class. | NEXT: Define `_Tx`.
        parent = self  # WHY: Captures connection reference for inner async context manager. | DOES: Binds `parent`. | HOW: Closure variable. | NEXT: Define `_Tx`.
        class _Tx:  # WHY: Async context manager simulating Postgres `BEGIN ... COMMIT`. | DOES: Increments `parent.transactions` on `__aenter__`. | HOW: `__aenter__`/`__aexit__`. | NEXT: Define `__aenter__` and `__aexit__`.
            async def __aenter__(self):  # WHY: Entered at `async with conn.transaction():`. | DOES: Records transaction entry. | HOW: Increments counter. | NEXT: Increment and return `self`.
                parent.transactions += 1  # WHY: Observable invariant for tests. | DOES: Increments count. | HOW: `+= 1`. | NEXT: Return `self`.
                return self  # WHY: Context manager value. | DOES: Returns `_Tx`. | HOW: Return. | NEXT: Define `__aexit__`.
            async def __aexit__(self, *a):  # WHY: Never suppresses exceptions so test errors fail loudly! | DOES: Exits block cleanly. | HOW: Returns `False`. | NEXT: Return `False`.
                return False  # WHY: Propagates exceptions naturally. | DOES: Returns `False`. | HOW: Return. | NEXT: Return `_Tx()`.
        return _Tx()  # WHY: Returns transaction context manager. | DOES: Returns `_Tx` instance. | HOW: Instantiation. | NEXT: Implement `execute`, `fetchrow`, `fetch`, `fetchval`, and `close`.

    async def execute(self, sql: str, *args: Any) -> str:  # WHY: Records write statements (`INSERT`/`UPDATE`) cleanly. | DOES: Appends `(sql, args)` to `self.queries` and calls `_execute_fn` if supplied. | HOW: Async method. | NEXT: Record query and return `"OK"`.
        self.queries.append((sql, args))  # WHY: Captures exact SQL and parameters for assertions. | DOES: Appends query tuple. | HOW: `.append()`. | NEXT: Call optional custom handler.
        if self._execute_fn:  # WHY: Lets tests trigger custom behavior or simulate failure on specific SQL! | DOES: Invokes `_execute_fn`. | HOW: Conditional call. | NEXT: Return custom result.
            return self._execute_fn(sql, *args)  # WHY: Delegates response. | DOES: Returns handler output. | HOW: Return call. | NEXT: Return default Postgres command tag.
        return "UPDATE 1"  # WHY: Mimics real `asyncpg` command tag return string. | DOES: Returns `"UPDATE 1"`. | HOW: String literal. | NEXT: Implement `fetchrow`.

    async def fetchrow(self, sql: str, *args: Any) -> Any:  # WHY: Records single-row `SELECT`/`RETURNING` queries cleanly. | DOES: Appends `(sql, args)` and returns `_fetchrow_fn(sql, *args)` or `None`. | HOW: Async method. | NEXT: Record query and invoke callback.
        self.queries.append((sql, args))  # WHY: Captures SQL + args. | DOES: Records query. | HOW: `.append()`. | NEXT: Call `_fetchrow_fn` if provided.
        return self._fetchrow_fn(sql, *args) if self._fetchrow_fn else None  # WHY: Returns canned row dict or `None`. | DOES: Evaluates callback safely. | HOW: Ternary expression. | NEXT: Implement `fetch`.

    async def fetch(self, sql: str, *args: Any) -> list[Any]:  # WHY: Records multi-row `SELECT` queries cleanly. | DOES: Appends `(sql, args)` and returns `_fetch_fn(sql, *args)` or `[]`. | HOW: Async method. | NEXT: Record query and invoke callback.
        self.queries.append((sql, args))  # WHY: Captures SQL + args. | DOES: Records query. | HOW: `.append()`. | NEXT: Return rows.
        return self._fetch_fn(sql, *args) if self._fetch_fn else []  # WHY: Returns canned row list or `[]`. | DOES: Evaluates callback safely. | HOW: Ternary expression. | NEXT: Implement `fetchval`.

    async def fetchval(self, sql: str, *args: Any) -> Any:  # WHY: Supports `SELECT 1` readiness probes cleanly. | DOES: Appends `(sql, args)` and returns `_fetchval_fn(sql, *args)` or `1`. | HOW: Async method. | NEXT: Record query and return scalar.
        self.queries.append((sql, args))  # WHY: Captures SQL + args. | DOES: Records query. | HOW: `.append()`. | NEXT: Return scalar.
        return self._fetchval_fn(sql, *args) if self._fetchval_fn else 1  # WHY: Default `1` passes `SELECT 1` health checks! | DOES: Evaluates callback or returns `1`. | HOW: Ternary expression. | NEXT: Implement `close`.

    async def close(self) -> None:  # WHY: Marks connection closed so resource-cleanup tests can assert zero leaks. | DOES: Sets `self.closed = True`. | HOW: Async method. | NEXT: Set closed flag.
        self.closed = True  # WHY: Observable cleanup flag. | DOES: Marks closed. | HOW: Assignment. | NEXT: Define `DummyAsyncPool` wrapping `DummyPGConnection`.


class DummyAsyncPool:  # WHY: Simulates `asyncpg.Pool.acquire()` context manager around a shared `DummyPGConnection`. | DOES: Yields `self.conn` inside `async with pool.acquire() as conn:`. | HOW: Async context manager wrapper. | NEXT: Store `conn` and implement `acquire`.
    def __init__(self, conn: DummyPGConnection) -> None:  # WHY: Lets tests inspect `conn.queries` after pool operations finish! | DOES: Stores `conn` instance. | HOW: Constructor. | NEXT: Assign attribute.
        self.conn = conn  # WHY: Accessible directly on pool (`pool.conn.queries`). | DOES: Stores `DummyPGConnection`. | HOW: Assignment. | NEXT: Define `acquire`.

    def acquire(self):  # WHY: Matches `async with pool.acquire() as conn:`. | DOES: Returns async context manager yielding `self.conn`. | HOW: Inner `_Acquire` class. | NEXT: Define `_Acquire`.
        conn = self.conn  # WHY: Binds outer connection safely. | DOES: Saves ref. | HOW: Assignment. | NEXT: Define `_Acquire`.
        class _Acquire:  # WHY: Implements async context protocol cleanly. | DOES: Yields `conn`. | HOW: `__aenter__`/`__aexit__`. | NEXT: Implement `__aenter__` & `__aexit__`.
            async def __aenter__(self) -> DummyPGConnection: return conn  # WHY: Binds `conn` inside `async with`. | DOES: Returns `conn`. | HOW: Return. | NEXT: Define `__aexit__`.
            async def __aexit__(self, *a) -> bool: return False  # WHY: Propagates exceptions cleanly. | DOES: Returns `False`. | HOW: Return. | NEXT: Return `_Acquire()`.
        return _Acquire()  # WHY: Returns async context manager. | DOES: Returns `_Acquire`. | HOW: Instantiation. | NEXT: Add unit tests using `install_missing_shims()` across the 4 domain test suites!
