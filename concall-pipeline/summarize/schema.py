from pydantic import BaseModel, Field


class SegmentPerformance(BaseModel):
    segment: str
    notes: str


class KeyMetric(BaseModel):
    metric: str
    value: str
    context: str


class NotableQA(BaseModel):
    question: str
    answer: str
    asked_by: str


class ConcallSummary(BaseModel):
    company: str
    scrip_code: str
    nse_symbol: str
    quarter: str = Field(description="e.g. Q2 FY26, inferred strictly from transcript")
    call_date: str = Field(description="YYYY-MM-DD")
    source: str
    source_url: str
    management_tone: str = Field(description="Bullish, Cautiously Optimistic, Neutral, or Defensive")
    tldr: list[str] = Field(description="3-5 concise bullets a busy analyst can read in 20 seconds")
    management_commentary: list[str]
    guidance: list[str]
    segment_performance: list[SegmentPerformance]
    key_metrics: list[KeyMetric]
    notable_qa: list[NotableQA]
    risks: list[str]