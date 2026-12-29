"""Public data contracts. Expected answers are never passed to an adapter."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ID = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$")]
Scalar = str | int | float | bool | None
Matcher = Literal["exact", "text", "date", "decimal"]
PageNumber = Annotated[int, Field(ge=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class DocumentSpec(StrictModel):
    id: ID
    path: Annotated[str, Field(min_length=1)]
    expected_pages: PageNumber
    # Literal markers to detect missing / reordered pages, even with unchanged counts.
    page_markers: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_markers(self):
        for page, marker in self.page_markers.items():
            if not page.isascii() or not page.isdigit() or str(int(page)) != page or not 1 <= int(page) <= self.expected_pages or not marker.strip():
                raise ValueError("page_markers must use valid 1-based page keys and nonempty text")
        return self


class CitationTarget(StrictModel):
    document_id: ID
    page: PageNumber


class ExpectedField(StrictModel):
    value: Scalar
    matcher: Matcher = "exact"
    citation: CitationTarget | None = None
    # False for deliberately derived fields: still verify quote provenance, not literal value.
    literal_evidence: bool = True
    alternate_citations: list[CitationTarget] = Field(default_factory=list, max_length=10)
    quote_contains: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(default_factory=list, max_length=10)
    tolerance: str | None = None

    @model_validator(mode="after")
    def validate_expectation(self):
        if self.value is not None and self.citation is None:
            raise ValueError("non-null expected values must specify a source citation")
        if self.value is None and self.citation is not None:
            raise ValueError("null expected values cannot specify a source citation")
        if self.matcher in ("text", "date") and self.value is not None and not isinstance(self.value, str):
            raise ValueError("text/date expectations must be strings")
        if self.matcher == "decimal" and self.value is not None and (isinstance(self.value, bool) or not isinstance(self.value, (str, int, float))):
            raise ValueError("decimal expectation must be a number or numeric string")
        if self.value is not None and isinstance(self.value, str) and not self.value.strip():
            raise ValueError("use null to represent a missing value, not an empty string")
        if self.value is None and (self.alternate_citations or self.quote_contains or self.tolerance is not None):
            raise ValueError("null expectations cannot have evidence conditions or tolerance")
        if self.tolerance is not None and self.matcher != "decimal":
            raise ValueError("tolerance is only valid with decimal matcher")
        if any(not x.strip() for x in self.quote_contains):
            raise ValueError("quote context cannot be blank")
        return self


class Constraint(StrictModel):
    id: ID
    kind: Literal["sum_equals", "less_equal", "date_order", "equal", "different"]
    fields: Annotated[list[ID], Field(min_length=2, max_length=30)]
    tolerance: str | None = None

    @model_validator(mode="after")
    def validate_shape(self):
        if len(set(self.fields)) != len(self.fields):
            raise ValueError("constraint fields must be unique")
        if self.kind == "sum_equals" and len(self.fields) < 3:
            raise ValueError("sum_equals needs two operands and a total")
        if self.kind != "sum_equals" and len(self.fields) != 2:
            raise ValueError("comparison constraints require two fields")
        if self.tolerance is not None and self.kind != "sum_equals":
            raise ValueError("constraint tolerance only applies to sum_equals")
        return self


class CaseSpec(StrictModel):
    id: ID
    description: Annotated[str, Field(min_length=1)]
    instruction: Annotated[str, Field(min_length=1)]
    documents: Annotated[list[DocumentSpec], Field(min_length=1)]
    # field name -> extraction hint, explicitly visible to the adapter.
    fields: Annotated[dict[ID, str], Field(min_length=1)]
    expected: dict[ID, ExpectedField]
    tags: list[ID] = Field(default_factory=list, max_length=20)
    constraints: list[Constraint] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_refs(self):
        docs = {d.id: d for d in self.documents}
        if len(docs) != len(self.documents):
            raise ValueError("duplicate document IDs")
        if set(self.fields) != set(self.expected):
            raise ValueError("fields and expected must have exactly the same keys")
        if any(not hint.strip() for hint in self.fields.values()):
            raise ValueError("field hints cannot be blank")
        for value in self.expected.values():
            for target in ([value.citation] if value.citation else []) + value.alternate_citations:
                if target.document_id not in docs or target.page > docs[target.document_id].expected_pages:
                    raise ValueError("expected citation refers to unknown document or page")
        if len({c.id for c in self.constraints}) != len(self.constraints):
            raise ValueError("duplicate constraint IDs")
        for constraint in self.constraints:
            if not set(constraint.fields) <= set(self.fields):
                raise ValueError("constraint refers to unknown field")
        return self


class Suite(StrictModel):
    schema_version: Literal[1]
    name: Annotated[str, Field(min_length=1)]
    cases: Annotated[list[CaseSpec], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_ids(self):
        ids = [c.id for c in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate case IDs")
        return self


class Citation(StrictModel):
    document_id: ID
    page: PageNumber
    quote: Annotated[str, Field(min_length=1, max_length=4000)]


class FieldResult(StrictModel):
    value: Scalar
    citation: Citation | None


class ExtractionResult(StrictModel):
    fields: dict[ID, FieldResult]


@dataclass(frozen=True)
class DocumentInput:
    id: str
    path: Path
    pages: tuple[str, ...]
    methods: tuple[str, ...] = ()


@dataclass(frozen=True)
class CaseInput:
    id: str
    instruction: str
    documents: tuple[DocumentInput, ...]
    fields: dict[str, str]
