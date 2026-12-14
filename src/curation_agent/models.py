
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
)


class SoftwareMetadata(BaseModel):
    """Metadata describing a software entity."""

    model_config = ConfigDict(extra="allow")

    name: str
    type: str | list[str] | None = None

    version: list[str] = Field(default_factory=list)
    label: list[str] = Field(default_factory=list)
    other_names: list[str] = Field(default_factory=list)
    description: list[str] = Field(default_factory=list)

    webpage: list[str] = Field(default_factory=list)
    download: list[str] = Field(default_factory=list)
    source_code: list[str] = Field(default_factory=list)

    links: list[Any] = Field(default_factory=list)
    repository: list[dict[str, Any]] = Field(default_factory=list)
    documentation: list[dict[str, Any]] = Field(default_factory=list)

    authors: list[dict[str, Any]] = Field(default_factory=list)
    publication: list[str | dict[str, Any]] = Field(
        default_factory=list
    )

    source: list[str] = Field(default_factory=list)


class SoftwareRecord(BaseModel):
    """A software metadata record from the dataset."""

    model_config = ConfigDict(extra="allow")

    id: str = Field(alias="_id")
    data: SoftwareMetadata


class CurationInput(RootModel):
    """Exactly two software records to disambiguate."""

    root: tuple[SoftwareRecord, SoftwareRecord]

    @property
    def record_a(self) -> SoftwareRecord:
        return self.root[0]

    @property
    def record_b(self) -> SoftwareRecord:
        return self.root[1]



Decision = Literal["same", "different", "unclear"]
Confidence = Literal["high", "medium", "low"]


class Evidence(BaseModel):
    """An individual piece of evidence used in the decision."""

    model_config = ConfigDict(extra="forbid")

    source: Literal["metadata", "web"] = Field(
        description="Origin of the evidence."
    )

    reference: str = Field(
        description=(
            "URL or metadata field from which "
            "the evidence was obtained."
        )
    )

    finding: str = Field(
        description="The relevant factual observation."
    )

    supports: Literal["same", "different", "neither"] = Field(
        description=(
            "Whether the evidence supports shared identity, "
            "distinct identities, or neither."
        )
    )


class CurationOutput(BaseModel):
    """Result of a software identity resolution task."""

    model_config = ConfigDict(extra="forbid")

    decision: Decision = Field(
        description=(
            "Whether the records describe the same software "
            "entity, different entities, or whether their "
            "identity cannot be determined."
        )
    )

    confidence: Confidence = Field(
        description=(
            "Confidence in the decision based on the quality, "
            "consistency and sufficiency of the evidence."
        )
    )

    why: str = Field(
        description=(
            "A very brief explanation of the decision "
            "in one or two sentences. Focus on the decisive "
            "evidence or the main reason for uncertainty."
        )
    )

    evidence: list[Evidence] = Field(
        description="Relevant evidence supporting or contradicting the decision."
    )

    limitations: list[str] = Field(
        description="Missing information, unresolved contradictions or inaccessible resources."
    )



