"""
DRF Role-Based Access Control (RBAC) permissions for internal Envoy/FastAPI-authenticated requests.
Extracts verified principal role from `X-TelcoSure-Role` (forwarded by Envoy/OIDC edge) or `request.user`.
"""  # WHY: Ensures Django endpoints enforce the exact same 5-role RBAC contract as FastAPI & GraphQL BFF! | DOES: Provides reusable DRF `BasePermission` subclasses and role extraction helper. | HOW: Checks trusted proxy header `X-TelcoSure-Role` or Django superuser/staff flags. | NEXT: Enable postponed annotations and import DRF `BasePermission`.
from __future__ import annotations  # WHY: Keeps type annotations lazy across Python files. | DOES: Defers annotation evaluation. | HOW: PEP 563 compiler directive. | NEXT: Import `BasePermission` from `rest_framework.permissions`.

from rest_framework.permissions import BasePermission  # WHY: DRF calls `.has_permission(request, view)` on configured `permission_classes` before executing views. | DOES: Imports DRF's permission base class. | HOW: Loaded from `rest_framework.permissions`. | NEXT: Declare canonical `VALID_ROLES` set and helper `extract_request_role`.

VALID_ROLES = {  # WHY: Prevents unrecognized/forged role header strings from gaining privileges. | DOES: Enumerates the 5 canonical TelcoSure RBAC roles. | HOW: Frozen-intent set lookup. | NEXT: List all 5 roles matching `fastapi_gateway/app/security.py`.
    "platform_admin",  # WHY: Full administrative access across Telecom, Insurance, and Billing. | DOES: Admin role token. | HOW: String in set. | NEXT: Add `underwriter_lead`.
    "underwriter_lead",  # WHY: Authorized for policy underwriting, reserves, and SIU overrides. | DOES: Lead underwriter role token. | HOW: String in set. | NEXT: Add `claims_adjuster`.
    "claims_adjuster",  # WHY: Authorized for claim reviews and adjuster triage queues. | DOES: Claims adjuster role token. | HOW: String in set. | NEXT: Add `telecom_noc`.
    "telecom_noc",  # WHY: Authorized for telecom subscribers, cell towers, and CDR telemetry. | DOES: NOC engineer role token. | HOW: String in set. | NEXT: Add `customer_readonly`.
    "customer_readonly",  # WHY: Least-privilege read-only customer portal fallback role. | DOES: Customer read-only role token. | HOW: String in set. | NEXT: Close `VALID_ROLES`.
}  # WHY: Closes `VALID_ROLES`. | DOES: Completes allowed role set. | HOW: Ends set literal. | NEXT: Write `extract_request_role(request)` helper.


def extract_request_role(request) -> str:  # WHY: Centralizes role resolution cleanly with fail-closed fallback (`customer_readonly`). | DOES: Reads `X-TelcoSure-Role` header or Django staff status and normalizes to a valid role. | HOW: Checks `request.headers` then `request.user.is_superuser`. | NEXT: Read `X-TelcoSure-Role` header stripped/lowercased.
    header_role = str(request.headers.get("X-TelcoSure-Role", "")).strip()  # WHY: Envoy/FastAPI edge sets `X-TelcoSure-Role` after verifying the RS256 OIDC JWT! | DOES: Extracts `X-TelcoSure-Role` header safely. | HOW: `.headers.get()` handles missing header cleanly. | NEXT: Return immediately if recognized in `VALID_ROLES`.
    if header_role in VALID_ROLES:  # WHY: Only trusted canonical roles are accepted. | DOES: Validates header against `VALID_ROLES`. | HOW: O(1) set lookup. | NEXT: Return validated role.
        return header_role  # WHY: Propagates verified upstream RBAC role cleanly. | DOES: Returns `header_role`. | HOW: Early return. | NEXT: Fallback to Django superuser check for `/admin/` session users.
    user = getattr(request, "user", None)  # WHY: Unit tests or minimal requests might omit `AuthenticationMiddleware` `user`. | DOES: Safely fetches `request.user` or `None`. | HOW: `getattr` with default `None`. | NEXT: Grant `platform_admin` if authenticated Django superuser.
    if user is not None and getattr(user, "is_authenticated", False) and getattr(user, "is_superuser", False):  # WHY: Logged-in Django superusers shouldn't be locked out of DRF endpoints. | DOES: Detects active Django superuser session. | HOW: Compound truthy attribute check. | NEXT: Return `"platform_admin"`.
        return "platform_admin"  # WHY: Maps Django superuser cleanly to `platform_admin`. | DOES: Returns `"platform_admin"`. | HOW: Return statement. | NEXT: Default every other anonymous/unknown caller to least-privilege `"customer_readonly"`.
    return "customer_readonly"  # WHY: Fail-closed security ensures missing headers never grant write or sensitive read rights! | DOES: Returns `"customer_readonly"`. | HOW: Safe default return. | NEXT: Build reusable `RolePermission` base class.


class _RoleAllowlistPermission(BasePermission):  # WHY: Avoids duplicating `has_permission` logic across Telecom, Insurance, and Billing permission classes. | DOES: Grants read/write access based on `read_roles` and `write_roles` class attributes. | HOW: Subclasses DRF `BasePermission` and inspects `request.method`. | NEXT: Define empty default role sets and override `has_permission`.
    read_roles: set[str] = set()  # WHY: Safe empty default ensures subclass forgetting to set `read_roles` denies by default. | DOES: Holds roles allowed for `GET`/`HEAD`/`OPTIONS`. | HOW: Class attribute overridden by subclasses. | NEXT: Define `write_roles`.
    write_roles: set[str] = set()  # WHY: Separates read permissions from `POST`/`PUT`/`PATCH`/`DELETE` mutation permissions. | DOES: Holds roles allowed for mutating HTTP methods. | HOW: Class attribute overridden by subclasses. | NEXT: Implement `has_permission`.

    def has_permission(self, request, view) -> bool:  # WHY: DRF checks this before running `.list()`, `.create()`, or `.partial_update()`. | DOES: Returns `True` if extracted role belongs to `read_roles` (safe methods) or `write_roles` (unsafe methods). | HOW: Compares `request.method` against `{"GET", "HEAD", "OPTIONS"}`. | NEXT: Resolve caller role via `extract_request_role(request)`.
        role = extract_request_role(request)  # WHY: Normalizes caller identity once per permission check. | DOES: Gets verified or fail-closed role string. | HOW: Calls `extract_request_role`. | NEXT: Check safe read HTTP methods.
        if request.method in ("GET", "HEAD", "OPTIONS"):  # WHY: Safe HTTP methods do not mutate database state. | DOES: Routes read requests to `read_roles` check. | HOW: Tuple membership test. | NEXT: Return membership in `self.read_roles`.
            return role in self.read_roles  # WHY: Restricts reads to authorized domain roles. | DOES: Returns `True` iff role is permitted to read. | HOW: Set lookup. | NEXT: Enforce stricter `write_roles` for mutations.
        return role in self.write_roles  # WHY: Restricts mutations strictly to authorized write roles. | DOES: Returns `True` iff role is permitted to write. | HOW: Set lookup. | NEXT: Define concrete permissions for Telecom, Insurance, and Billing Ledger.


class TelecomRBACPermission(_RoleAllowlistPermission):  # WHY: Scopes subscriber, tower, CDR, and KB routes to NOC engineers and admins. | DOES: Allows NOC/admin/underwriters to read; only NOC/admin to write. | HOW: Subclasses `_RoleAllowlistPermission`. | NEXT: Configure `read_roles` and `write_roles`.
    read_roles = {"platform_admin", "telecom_noc", "underwriter_lead"}  # WHY: Underwriters may correlate telecom reliability for cyber policies; customers/adjusters cannot browse raw tower CDRs. | DOES: Permits 3 roles for read access. | HOW: Set literal. | NEXT: Restrict telecom writes to NOC and Admin.
    write_roles = {"platform_admin", "telecom_noc"}  # WHY: Only telecom NOC and platform admins create/update towers, subscribers, CDRs, or SOP chunks. | DOES: Permits 2 roles for writes. | HOW: Set literal. | NEXT: Define `InsuranceRBACPermission`.


class InsuranceRBACPermission(_RoleAllowlistPermission):  # WHY: Matches gateway rule: customers can view/read status, adjusters/underwriters triage, admins manage. | DOES: Enforces insurance RBAC on `/api/v1/insurance/*`. | HOW: Subclasses `_RoleAllowlistPermission`. | NEXT: Configure `read_roles` and `write_roles`.
    read_roles = {"platform_admin", "underwriter_lead", "claims_adjuster", "customer_readonly"}  # WHY: Blocks telecom-only `telecom_noc` from reading policyholder claims while allowing customers read tracking. | DOES: Permits 4 insurance-relevant roles to read. | HOW: Set literal. | NEXT: Restrict writes to admins, underwriters, and adjusters (plus claim filing).
    write_roles = {"platform_admin", "underwriter_lead", "claims_adjuster"}  # WHY: Prevents `customer_readonly` from calling `PATCH` to approve their own claims! | DOES: Permits 3 operational insurance roles to mutate records. | HOW: Set literal. | NEXT: Define `BillingLedgerRBACPermission`.


class BillingLedgerRBACPermission(_RoleAllowlistPermission):  # WHY: Double-entry financial ledger entries require the tightest access control! | DOES: Restricts `/api/v1/billing/*` strictly to `platform_admin` and `underwriter_lead`. | HOW: Subclasses `_RoleAllowlistPermission`. | NEXT: Configure `read_roles` and `write_roles`.
    read_roles = {"platform_admin", "underwriter_lead"}  # WHY: Financial reconciliation stays restricted to leadership & SRE admins. | DOES: Permits 2 senior roles to read MySQL ledger entries. | HOW: Set literal. | NEXT: Restrict ledger writes to `platform_admin` (plus automated Temporal/Celery tasks).
    write_roles = {"platform_admin"}  # WHY: Manual financial ledger adjustments are admin-only via REST. | DOES: Restricts `POST` ledger entries over HTTP to `platform_admin`. | HOW: Single-element set. | NEXT: Create `apps/core/management/commands/seed_telcosure.py` for repeatable test/dev seeding.
