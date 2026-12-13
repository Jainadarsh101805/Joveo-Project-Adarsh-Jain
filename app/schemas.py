"""Pydantic schemas for requests, postings, computed statistics, and briefs."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

ConfidenceLevel = Literal["High", "Medium", "Low"]
OutlookLabel = Literal["Favourable", "Competitive", "Hard to fill", "Insufficient data"]


class HiringRequest(BaseModel):
    """Normalized hiring request supplied by the user."""

    role: str = Field(..., min_length=1, description="Target job role or title.")
    location: str = Field(..., min_length=1, description="Target city, state, or country.")
    seniority: str | None = Field(default=None, description="Optional seniority level.")
    work_mode: Literal["remote", "hybrid", "onsite", "any"] | None = Field(
        default=None, description="Preferred work mode."
    )
    currency: str | None = Field(default=None, description="Preferred output currency code.")
    raw_text: str = Field(default="", description="Original unparsed user prompt.")


class ClarifyingQuestion(BaseModel):
    """Single clarifying question shown to the user during an interrupt."""

    id: str
    question: str
    choices: list[str] = Field(default_factory=list)


class SearchPlan(BaseModel):
    """Search parameters generated before querying the jobs API."""

    titles: list[str] = Field(default_factory=list)
    location: str
    country: str = Field(default="us", description="Two-letter Adzuna country code.")
    days: int = Field(default=30, ge=1, le=90)
    target_count: int = Field(default=50, ge=1, le=300)


class JobPosting(BaseModel):
    """Normalized representation of a single job posting from Adzuna."""

    id: str
    title: str
    company: str
    location: str
    created: str | None = None
    description: str = ""
    salary_min: float | None = None
    salary_max: float | None = None
    salary_is_predicted: bool = False
    currency: str | None = None
    contract_type: str | None = None
    contract_time: str | None = None
    redirect_url: str | None = None
    source: str = "Adzuna Jobs API"
    country: str = "us"


class SearchJobsResult(BaseModel):
    """Structured return payload from the Adzuna search_jobs tool."""

    source: str = "Adzuna Jobs API"
    query_used: str
    where_used: str = ""
    country: str
    page: int = 1
    total_matching_count: int = 0
    returned_count: int = 0
    from_cache: bool = False
    postings: list[JobPosting] = Field(default_factory=list)


class SkillStat(BaseModel):
    """Aggregated skill frequency with exact supporting posting IDs."""

    name: str
    count: int
    share_pct: float
    denominator: int
    posting_ids: list[str] = Field(default_factory=list)


class SalaryStats(BaseModel):
    """Normalized annual compensation stats computed strictly from disclosed pay."""

    currency: str
    period: Literal["annual"] = "annual"
    disclosed_count: int = 0
    total_postings: int = 0
    predicted_excluded_count: int = 0
    p25: float | None = None
    median: float | None = None
    p75: float | None = None
    confidence: ConfidenceLevel | None = None
    posting_ids: list[str] = Field(default_factory=list)
    fx_note: str | None = None


class Insight(BaseModel):
    """Single evidence-backed finding in the final market brief."""

    text: str
    confidence: ConfidenceLevel
    n: int = Field(..., ge=0)
    posting_ids: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    """Actionable hiring recommendation for the job description and offer."""

    title: str
    salary_band: str
    top_skills: list[str] = Field(default_factory=list)


class Brief(BaseModel):
    """Final structured market brief returned to the user and exported as JSON/MD."""

    summary: str
    insights: list[Insight] = Field(default_factory=list)
    recommendations: Recommendation
    outlook: OutlookLabel
    outlook_reason: str
    run_notes: list[str] = Field(default_factory=list)
    data_source: str = "Adzuna Jobs API"
