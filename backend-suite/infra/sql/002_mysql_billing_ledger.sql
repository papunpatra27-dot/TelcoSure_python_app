-- Aurora MySQL 8 Double-Entry Financial Ledger (Claims Settlement & Telecom Billing)
CREATE DATABASE IF NOT EXISTS billing_ledger CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE billing_ledger;

CREATE TABLE IF NOT EXISTS ledger_accounts (
    account_id      VARCHAR(32) PRIMARY KEY,
    account_name    VARCHAR(128) NOT NULL,
    account_type    ENUM('ASSET', 'LIABILITY', 'REVENUE', 'EXPENSE') NOT NULL,
    currency        CHAR(3) NOT NULL DEFAULT 'USD',
    created_at      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;

CREATE TABLE IF NOT EXISTS billing_ledger_entries (
    ledger_id       BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    idempotency_key VARCHAR(96) NOT NULL,
    reference_id    VARCHAR(64) NOT NULL,
    debit_account   VARCHAR(32) NOT NULL,
    credit_account  VARCHAR(32) NOT NULL,
    amount_cents    BIGINT NOT NULL CHECK (amount_cents > 0),
    currency        CHAR(3) NOT NULL DEFAULT 'USD',
    domain          ENUM('TELECOM_MRC', 'TELECOM_ROAMING', 'INSURANCE_PAYOUT', 'INSURANCE_RESERVE') NOT NULL,
    created_at      TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    UNIQUE KEY uq_ledger_idempotency (idempotency_key),
    KEY idx_ledger_reference (reference_id, created_at),
    CONSTRAINT fk_debit_acct FOREIGN KEY (debit_account) REFERENCES ledger_accounts(account_id),
    CONSTRAINT fk_credit_acct FOREIGN KEY (credit_account) REFERENCES ledger_accounts(account_id)
) ENGINE=InnoDB ROW_FORMAT=DYNAMIC;
