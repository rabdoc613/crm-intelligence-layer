"""Unit tests for string normalization, phonetic extraction, and inverted index blocking."""

from __future__ import annotations

import json
import pathlib
from src.crm_intelligence.blocking import (
    build_blocking_index,
    extract_phone_digits,
    generate_phonetic_key,
    normalize_company_name,
    normalize_domain,
)
from src.crm_intelligence.schemas import NormalizedAccount

FIXTURES_DIR: pathlib.Path = pathlib.Path(__file__).resolve().parent / "fixtures"


def test_normalize_company_name_legal_suffixes() -> None:
    assert normalize_company_name("Acme Corporation, Inc.") == "acme"
    assert normalize_company_name("Beta LLC") == "beta"
    assert normalize_company_name("Gamma Corp") == "gamma"
    assert normalize_company_name("Delta Co., Ltd.") == "delta"
    assert normalize_company_name("Umbrella Pharmaceuticals S.p.A.") == "umbrella pharmaceuticals"
    assert normalize_company_name("") == ""
    assert normalize_company_name(None) == ""


def test_normalize_domain_schemes() -> None:
    assert normalize_domain("https://www.acme.co.uk/path") == "acme.co.uk"
    assert normalize_domain("http://globex.io:8080") == "globex.io"
    assert normalize_domain("www.soylent.com/about") == "soylent.com"
    assert normalize_domain("invalid-domain") is None
    assert normalize_domain("") is None
    assert normalize_domain(None) is None


def test_extract_phone_digits_seven_and_extensions() -> None:
    assert extract_phone_digits("+1 (555) 019-2834") == "0192834"
    assert extract_phone_digits("555-1234") == "5551234"
    assert extract_phone_digits("001-809-239-8495x85857") == "2398495"
    assert extract_phone_digits("+1-401-495-5702 ext 1095") == "4955702"
    assert extract_phone_digits("(377)657-8399 extension 46236") == "6578399"
    assert extract_phone_digits("123") is None
    assert extract_phone_digits(None) is None


def test_generate_phonetic_key_metaphone_homophones() -> None:
    # Spec §4 requirement: "Pfizer" and "Phizer" yield matching phonetic stems
    key_pfizer = generate_phonetic_key("pfizer pharma")
    key_phizer = generate_phonetic_key("phizer therapeutics")
    assert key_pfizer == key_phizer
    assert key_pfizer == "FSR"
    assert generate_phonetic_key("globex technologies") == "KLBKS"
    assert generate_phonetic_key("acme corp") == "AKM"
    assert generate_phonetic_key("1234") == "UNKNOWN"
    assert generate_phonetic_key("") == "UNKNOWN"
    assert generate_phonetic_key(None) == "UNKNOWN"


def test_blocking_fixture_parity() -> None:
    fixture_path = FIXTURES_DIR / "blocking_snapshot.json"
    assert fixture_path.exists()
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert len(payload) >= 5

    for item in payload:
        inp = item["input"]
        exp = item["expected_output"]
        assert normalize_company_name(inp["raw_name"]) == exp["normalized_name"]
        assert normalize_domain(inp["raw_domain"]) == exp["clean_domain"]
        assert extract_phone_digits(inp["raw_phone"]) == exp["phone_digits"]
        assert generate_phonetic_key(exp["normalized_name"]) == exp["phonetic_key"]


def test_build_blocking_index_buckets() -> None:
    acc1 = NormalizedAccount(
        account_id="ACC-001",
        raw_name="Acme Inc",
        normalized_name="acme",
        clean_domain="acme.com",
        phonetic_key="AKM",
        phone_digits="0192834",
        address_tokens="123 main st 94105",
        source_system="crm",
    )
    acc2 = NormalizedAccount(
        account_id="ACC-002",
        raw_name="Acme Corporation",
        normalized_name="acme",
        clean_domain="acme.com",
        phonetic_key="AKM",
        phone_digits="9999999",
        address_tokens="123 main st 94105",
        source_system="crm",
    )
    index = build_blocking_index([acc1, acc2])
    assert "domain:acme.com" in index
    assert index["domain:acme.com"] == {"ACC-001", "ACC-002"}
    assert "phonetic:AKM" in index
    assert index["phonetic:AKM"] == {"ACC-001", "ACC-002"}