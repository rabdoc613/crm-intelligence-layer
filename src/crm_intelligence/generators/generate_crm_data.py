"""Deterministic Synthetic CRM Estate Generator.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import csv
import json
import pathlib
import random
from typing import Final
from faker import Faker

import config
from src.crm_intelligence.errors import IngestionError, InvalidInputError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.1.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────

SEED: Final[int] = 42


def generate_synthetic_data(
    num_accounts: int = 10,
    output_dir: pathlib.Path | None = None,
    seed: int = SEED,
) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    """Generate deterministic CSV records for accounts, tickets, and subscriptions.

    Args:
        num_accounts: Positive integer count of account entities to generate (> 0).
        output_dir: Optional destination directory path. Defaults to config.SYNTHETIC_DIR.
        seed: Deterministic RNG seed. Defaults to 42.

    Returns:
        3-tuple of absolute Paths (accounts_csv, tickets_csv, subscriptions_csv).

    Raises:
        InvalidInputError: If num_accounts <= 0.
        IngestionError: If file I/O or directory creation fails.
    """
    if num_accounts <= 0:
        raise InvalidInputError(f"num_accounts must be > 0, got {num_accounts}")

    target_dir = (output_dir or config.SYNTHETIC_DIR).resolve()

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        raise IngestionError(f"Failed to create synthetic output directory at {target_dir}: {exc}") from exc

    accounts_file = target_dir / "accounts.csv"
    tickets_file = target_dir / "tickets.csv"
    subs_file = target_dir / "subscriptions.csv"

    fake = Faker()
    fake.seed_instance(seed)
    random.seed(seed)

    account_ids: list[str] = []

    try:
        with accounts_file.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "account_id", "name", "domain", "normalized_domain", "industry",
                "country", "phone", "billing_address", "created_at", "is_active",
                "source_system", "external_id", "metadata"
            ])
            for i in range(num_accounts):
                acc_id = f"ACC-{i+1:04d}"
                account_ids.append(acc_id)
                domain = fake.domain_name()
                writer.writerow([
                    acc_id,
                    fake.company(),
                    domain,
                    domain.lower(),
                    fake.bs(),
                    fake.country_code(),
                    fake.phone_number(),
                    fake.address().replace("\n", ", "),
                    fake.date_time_this_year().isoformat(),
                    True,
                    "salesforce",
                    f"SF-{i+1:05d}",
                    json.dumps({"tier": "standard"}),
                ])

        with tickets_file.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "ticket_id", "account_id", "subject", "description", "status",
                "priority", "created_at", "updated_at", "closed_at", "contact_email",
                "source_system"
            ])
            for i, acc_id in enumerate(account_ids):
                writer.writerow([
                    f"TCK-{i+1:04d}",
                    acc_id,
                    fake.sentence(nb_words=4),
                    fake.text(max_nb_chars=100),
                    "closed",
                    "normal",
                    fake.date_time_this_year().isoformat(),
                    fake.date_time_this_year().isoformat(),
                    fake.date_time_this_year().isoformat(),
                    fake.company_email(),
                    "zendesk",
                ])

        with subs_file.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "subscription_id", "account_id", "plan_tier", "mrr_cents",
                "billing_entity_name", "start_date", "renewal_date", "status",
                "payment_terms", "created_at"
            ])
            for i, acc_id in enumerate(account_ids):
                writer.writerow([
                    f"SUB-{i+1:04d}",
                    acc_id,
                    "enterprise",
                    500000,
                    fake.company(),
                    fake.date_this_year().isoformat(),
                    fake.date_this_year().isoformat(),
                    "active",
                    "net_30",
                    fake.date_time_this_year().isoformat(),
                ])

        return accounts_file, tickets_file, subs_file

    except Exception as exc:
        raise IngestionError(f"Failed to generate synthetic data estate in {target_dir}: {exc}") from exc


if __name__ == "__main__":
    generate_synthetic_data()
