"""Data models for source ingestion and lead candidates."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SourceReference:
    name: str
    url: str = ""


@dataclass
class LeadCandidate:
    firm_name: str
    website: str = ""
    linkedin_url: str = ""
    country_region: str = ""
    asset_buckets: list[str] = field(default_factory=list)
    firm_types: list[str] = field(default_factory=list)
    summary: str = ""
    rationale: str = ""
    sources: list[SourceReference] = field(default_factory=list)
    employee_count: int | None = None
    employee_count_estimated: bool = False
    recent_visibility: bool = False
    validation_notes: list[str] = field(default_factory=list)
    risk_flags: list[str] = field(default_factory=list)
    is_related_entity: bool = False
    related_to: str | None = None
    notes: str = ""

    def add_source(self, name: str, url: str = "") -> None:
        ref = SourceReference(name=name, url=url)
        if ref not in self.sources:
            self.sources.append(ref)

    def merge(self, other: LeadCandidate) -> None:
        if other.website and not self.website:
            self.website = other.website
        if other.linkedin_url and not self.linkedin_url:
            self.linkedin_url = other.linkedin_url
        if other.country_region and not self.country_region:
            self.country_region = other.country_region
        if other.summary and not self.summary:
            self.summary = other.summary
        if other.rationale and not self.rationale:
            self.rationale = other.rationale

        for bucket in other.asset_buckets:
            if bucket not in self.asset_buckets:
                self.asset_buckets.append(bucket)
        for ftype in other.firm_types:
            if ftype not in self.firm_types:
                self.firm_types.append(ftype)

        for source in other.sources:
            if source not in self.sources:
                self.sources.append(source)

        if other.employee_count and not self.employee_count:
            self.employee_count = other.employee_count
        if other.employee_count_estimated:
            self.employee_count_estimated = True
        if other.recent_visibility:
            self.recent_visibility = True

        self.validation_notes.extend(n for n in other.validation_notes if n not in self.validation_notes)
