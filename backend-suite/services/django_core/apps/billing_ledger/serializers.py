"""
DRF Serializer for Aurora MySQL Double-Entry Billing Ledger Entries.
Enforces positive minor-unit amounts and strict double-entry account validation.
"""  # WHY: Financial ledger serializers must reject zero/negative cents and self-balancing debit==credit entries! | DOES: Validates double-entry ledger payloads before MySQL insertion. | HOW: DRF `ModelSerializer` with field & object-level `validate()`. | NEXT: Enable postponed annotations and import DRF `serializers` + `BillingLedgerEntry`.
from __future__ import annotations  # WHY: Keep type annotations lazy across module. | DOES: Defers annotation evaluation. | HOW: PEP 563 directive. | NEXT: Import `serializers` and `BillingLedgerEntry`.

from rest_framework import serializers  # WHY: Provides declarative schema serialization and validation hooks. | DOES: Imports DRF `serializers`. | HOW: Standard DRF import. | NEXT: Import `BillingLedgerEntry`.

from .models import BillingLedgerEntry  # WHY: Relative import binds serializer directly to sibling `models.py`. | DOES: Imports `BillingLedgerEntry`. | HOW: Package relative import. | NEXT: Define `BillingLedgerEntrySerializer`.


class BillingLedgerEntrySerializer(serializers.ModelSerializer):  # WHY: Validates & serializes double-entry rows stored in Aurora MySQL. | DOES: Enforces positive `amount_cents`, valid currency/domain, and distinct debit/credit accounts. | HOW: Subclasses `serializers.ModelSerializer`. | NEXT: Configure `Meta` and add `validate_amount_cents` + `validate`.
    class Meta:  # WHY: Explicitly enumerates allowed input/output fields; `ledger_id` and `created_at` stay DB-managed read-only. | DOES: Declares model, fields, and `read_only_fields`. | HOW: DRF `ModelSerializer.Meta`. | NEXT: Bind `BillingLedgerEntry`.
        model = BillingLedgerEntry  # WHY: Introspects column lengths and uniqueness from `BillingLedgerEntry`. | DOES: Binds model. | HOW: Class reference. | NEXT: List all 9 fields explicitly.
        fields = [  # WHY: Explicit allowlist guarantees schema stability. | DOES: Opens field list. | HOW: List literal. | NEXT: Enumerate ledger columns.
            "ledger_id",  # WHY: Auto-incrementing 64-bit PK. | DOES: Exposes `ledger_id`. | HOW: Field name. | NEXT: Include `idempotency_key`.
            "idempotency_key",  # WHY: Prevents duplicate writes on client retries. | DOES: Exposes `idempotency_key`. | HOW: Field name. | NEXT: Include `reference_id`.
            "reference_id",  # WHY: Links back to claim or invoice ID. | DOES: Exposes `reference_id`. | HOW: Field name. | NEXT: Include `debit_account`.
            "debit_account",  # WHY: Double-entry source account. | DOES: Exposes `debit_account`. | HOW: Field name. | NEXT: Include `credit_account`.
            "credit_account",  # WHY: Double-entry destination account. | DOES: Exposes `credit_account`. | HOW: Field name. | NEXT: Include `amount_cents`.
            "amount_cents",  # WHY: Exact integer minor units. | DOES: Exposes `amount_cents`. | HOW: Field name. | NEXT: Include `currency`.
            "currency",  # WHY: ISO 3-letter currency code. | DOES: Exposes `currency`. | HOW: Field name. | NEXT: Include `domain`.
            "domain",  # WHY: Ledger product domain tag. | DOES: Exposes `domain`. | HOW: Field name. | NEXT: Include `created_at`.
            "created_at",  # WHY: Immutable creation timestamp. | DOES: Exposes `created_at`. | HOW: Field name. | NEXT: Close `fields` and lock PK/timestamp read-only.
        ]  # WHY: Closes `fields` list. | DOES: Completes field list. | HOW: Ends list literal. | NEXT: Set `read_only_fields`.
        read_only_fields = ["ledger_id", "created_at"]  # WHY: Callers must never spoof DB sequence IDs or audit timestamps! | DOES: Protects `ledger_id` and `created_at` on POST. | HOW: List of read-only field names. | NEXT: Add `validate_amount_cents` field validator.

    def validate_amount_cents(self, value: int) -> int:  # WHY: Matches MySQL `CHECK (amount_cents > 0)` before hitting DB so clients get friendly HTTP 400 validation errors. | DOES: Rejects zero or negative `amount_cents`. | HOW: DRF automatic `validate_<field>` hook. | NEXT: Check `value <= 0`.
        if value <= 0:  # WHY: Double-entry transfers must always move a strictly positive amount. | DOES: Tests non-positive integer cents. | HOW: Numeric comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("amount_cents must be strictly positive (> 0).")  # WHY: Produces crisp 400 JSON field error. | DOES: Aborts serialization validation. | HOW: Raises DRF `ValidationError`. | NEXT: Return validated positive `value`.
        return value  # WHY: DRF requires validators to return the validated value. | DOES: Passes `amount_cents` through. | HOW: Return statement. | NEXT: Add object-level `validate` checking `debit_account != credit_account`.

    def validate(self, attrs: dict) -> dict:  # WHY: Cross-field invariants cannot be checked in single-field validators. | DOES: Ensures `debit_account` and `credit_account` are distinct accounts. | HOW: DRF `validate(attrs)` hook. | NEXT: Compare `debit_account` vs `credit_account`.
        if attrs.get("debit_account") == attrs.get("credit_account"):  # WHY: Debiting and crediting the exact same GL account is a no-op / accounting bug! | DOES: Rejects self-transfer entries. | HOW: Equality check. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("debit_account and credit_account must be different GL accounts.")  # WHY: Enforces genuine double-entry accounting invariant at API edge. | DOES: Raises HTTP 400 validation error. | HOW: DRF `ValidationError`. | NEXT: Return validated `attrs` dict.
        return attrs  # WHY: Passes validated payload forward to `.create()`. | DOES: Returns `attrs`. | HOW: Return statement. | NEXT: Build `apps/billing_ledger/views.py` next.
