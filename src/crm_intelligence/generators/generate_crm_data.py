"""Deterministic Synthetic CRM Estate Generator."""

from __future__ import annotations

import csv
import json
import random
from typing import Final
from faker import Faker

from config import SYNTHETIC_DIR

__version__ = "1.0.0"
__canonical__ = True

SEED: Final[int] = 42


def generate_synthetic_data(num_accounts: int = 10, seed: int = SEED) -> None:
    """Generate deterministic CSV records for accounts, tickets, and subscriptions."""
    fake = Faker()
    fake.seed_instance(seed)
    random.seed(seed)

    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)

    accounts_file = SYNTHETIC_DIR / "accounts.csv"
    tickets_file = SYNTHETIC_DIR / "tickets.csv"
    subs_file = SYNTHETIC_DIR / "subscriptions.csv"

    account_ids = []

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


if __name__ == "__main__":
    generate_synthetic_data()
