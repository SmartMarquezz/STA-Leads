"""Website enrichment and candidate validation."""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

from src.config.settings import Settings
from src.sources.base import (
    classify_asset_buckets,
    classify_firm_types,
    extract_employee_count,
    infer_country_region,
    validate_candidate,
)
from src.sources.models import LeadCandidate
from src.utils.http import build_http_client
from src.utils.linkedin import extract_linkedin_urls_from_html, normalize_linkedin_company_url, resolve_linkedin_url

logger = logging.getLogger("sta_leads.enrichment")


class CandidateEnricher:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = build_http_client(settings)

    def close(self) -> None:
        self.client.close()

    def enrich(self, candidate: LeadCandidate) -> LeadCandidate:
        if not candidate.website:
            candidate.website = self._guess_website(candidate.firm_name)

        website_html = ""
        if candidate.website:
            website_html = self._fetch_website_signals(candidate)

        if website_html and not candidate.linkedin_url:
            for url in extract_linkedin_urls_from_html(website_html):
                candidate.linkedin_url = url
                break

        self._build_rationale(candidate)
        return candidate

    def finalize_linkedin(self, candidate: LeadCandidate) -> None:
        """Verify LinkedIn URL for leads selected to append (avoid probing every candidate)."""
        website_html = ""
        if candidate.website:
            try:
                response = self.client.get(candidate.website)
                if response.status_code < 400:
                    website_html = response.text
            except Exception:
                pass

        candidate.linkedin_url = resolve_linkedin_url(
            self.client,
            candidate.firm_name,
            website_html=website_html,
            existing_url=candidate.linkedin_url,
            max_probes=5,
        )

    def _guess_website(self, firm_name: str) -> str:
        slug = re.sub(r"[^a-z0-9]+", "", firm_name.lower())
        if not slug:
            return ""
        for tld in (".com", ".io", ".net"):
            url = f"https://www.{slug}{tld}"
            try:
                response = self.client.head(url)
                if response.status_code < 400:
                    return url
            except Exception:
                continue
        return ""

    def _fetch_website_signals(self, candidate: LeadCandidate) -> str:
        html = ""
        try:
            response = self.client.get(candidate.website)
            if response.status_code >= 400:
                candidate.validation_notes.append(f"website unreachable ({response.status_code})")
                return html
            html = response.text
            soup = BeautifulSoup(html, "lxml")
            text = soup.get_text(" ", strip=True)[:8000]
            title = (soup.title.string if soup.title and soup.title.string else "").strip()

            for bucket in classify_asset_buckets(text):
                if bucket not in candidate.asset_buckets:
                    candidate.asset_buckets.append(bucket)
            for ftype in classify_firm_types(text):
                if ftype not in candidate.firm_types:
                    candidate.firm_types.append(ftype)

            region = infer_country_region(text)
            if region and not candidate.country_region:
                candidate.country_region = region

            emp_count, emp_est = extract_employee_count(text)
            if emp_count and not candidate.employee_count:
                candidate.employee_count = emp_count
            if emp_est:
                candidate.employee_count_estimated = True

            if not candidate.summary and title:
                candidate.summary = title[:200]

            candidate.add_source("Firm Website", candidate.website)
        except Exception as exc:
            candidate.validation_notes.append(f"website fetch failed: {exc}")
        return html

    def _build_rationale(self, candidate: LeadCandidate) -> None:
        parts: list[str] = []
        if candidate.asset_buckets:
            inferred = any("inferred" in n.lower() for n in candidate.validation_notes)
            bucket_text = ", ".join(candidate.asset_buckets)
            parts.append(f"Asset buckets: {bucket_text}" + (" (inferred from public content)" if inferred else ""))
        if candidate.firm_types:
            parts.append(f"Firm type: {', '.join(candidate.firm_types)}")
        if candidate.employee_count_estimated and not candidate.employee_count:
            parts.append("Employee count estimated 50+ based on public footprint/industry references")
        elif candidate.employee_count:
            parts.append(f"Employee count: {candidate.employee_count}")

        source_refs = "; ".join(
            f"{s.name} ({s.url})" if s.url else s.name for s in candidate.sources
        )
        if source_refs:
            parts.append(f"Sources: {source_refs}")

        candidate.rationale = ". ".join(parts)


def filter_valid_candidates(
    candidates: list[LeadCandidate],
    *,
    min_employees: int,
) -> tuple[list[LeadCandidate], list[LeadCandidate]]:
    valid: list[LeadCandidate] = []
    rejected: list[LeadCandidate] = []
    for candidate in candidates:
        if validate_candidate(candidate, min_employees=min_employees):
            valid.append(candidate)
        else:
            rejected.append(candidate)
    return valid, rejected
