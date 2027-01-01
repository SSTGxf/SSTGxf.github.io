"""Division VII presentation and shared contracts, Genesis 2027."""
from .contracts import (
    CLASSIFICATIONS, CLASS_RANK, ContractError, SCHEMA_VERSION,
    assert_valid, validate,
)
from .portfolio import (
    classify_benchmark_record, classify_evidence, classify_project,
    validate_benchmark_record, validate_bundle, validate_evidence,
    validate_profile_draft, validate_project,
)

__all__ = [
    "CLASSIFICATIONS", "CLASS_RANK", "ContractError", "SCHEMA_VERSION",
    "assert_valid", "validate", "classify_benchmark_record",
    "classify_evidence", "classify_project", "validate_benchmark_record",
    "validate_bundle", "validate_evidence", "validate_profile_draft",
    "validate_project",
]
__version__ = "1.0.0"
