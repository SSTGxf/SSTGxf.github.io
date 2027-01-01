"""Division VII presentation and shared contracts, Genesis 2027.

Phase II adds the portfolio data build and the privacy value scan.
Schema version stays 1.0.0, the Phase I contracts are preserved.
"""
from .contracts import (
    CLASSIFICATIONS, CLASS_RANK, ContractError, SCHEMA_VERSION,
    assert_valid, validate,
)
from .portfolio import (
    classify_benchmark_record, classify_evidence, classify_project,
    validate_benchmark_record, validate_bundle, validate_evidence,
    validate_profile_draft, validate_project,
)
from .portfolio_data import build_portfolio_data, prepare_profile
from .privacy import scan_privacy

__all__ = [
    "CLASSIFICATIONS", "CLASS_RANK", "ContractError", "SCHEMA_VERSION",
    "assert_valid", "validate", "classify_benchmark_record",
    "classify_evidence", "classify_project", "validate_benchmark_record",
    "validate_bundle", "validate_evidence", "validate_profile_draft",
    "validate_project", "build_portfolio_data", "prepare_profile",
    "scan_privacy",
]
__version__ = "1.1.0"
