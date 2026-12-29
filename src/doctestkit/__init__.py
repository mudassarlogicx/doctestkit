"""DocTestKit: deterministic document extraction regression tests."""
from .models import CaseInput, Citation, DocumentInput, ExtractionResult, FieldResult
from .runner import run_suite, compare_runs
from .fixtures import generate_suite
from .analysis_tools import mutation_audit, regress

__version__ = "0.2.0"
__all__ = ["CaseInput", "Citation", "DocumentInput", "ExtractionResult", "FieldResult",
           "run_suite", "compare_runs", "generate_suite", "mutation_audit", "regress"]
