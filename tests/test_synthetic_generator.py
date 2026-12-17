"""Unit tests for deterministic synthetic CRM generator."""

import pathlib

from config import SYNTHETIC_DIR
from src.crm_intelligence.generators.generate_crm_data import generate_synthetic_data


def test_generator_determinism(tmp_path: pathlib.Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    acc_a, _, _ = generate_synthetic_data(num_accounts=5, output_dir=dir_a, seed=100)
    content_a = acc_a.read_text(encoding="utf-8")

    acc_b, _, _ = generate_synthetic_data(num_accounts=5, output_dir=dir_b, seed=100)
    content_b = acc_b.read_text(encoding="utf-8")

    assert content_a == content_b
    assert "ACC-0001" in content_a
