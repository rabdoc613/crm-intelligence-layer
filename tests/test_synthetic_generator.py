"""Unit tests for deterministic synthetic CRM generator."""

from config import SYNTHETIC_DIR
from src.crm_intelligence.generators.generate_crm_data import generate_synthetic_data


def test_generator_determinism() -> None:
    generate_synthetic_data(num_accounts=5, seed=100)
    acc_file = SYNTHETIC_DIR / "accounts.csv"
    content_a = acc_file.read_text(encoding="utf-8")

    generate_synthetic_data(num_accounts=5, seed=100)
    content_b = acc_file.read_text(encoding="utf-8")

    assert content_a == content_b
    assert "ACC-0001" in content_a
