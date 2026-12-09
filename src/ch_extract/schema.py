"""The structured output we want from every set of accounts."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

FIELDS = ["company_name", "period_end", "turnover", "profit_loss", "net_assets", "cash", "employees"]


class Accounts(BaseModel):
    company_name: str | None = Field(None, description="Registered company name")
    period_end: date | None = Field(None, description="Balance sheet date (YYYY-MM-DD)")
    turnover: float | None = Field(None, description="Turnover / revenue for the period, in GBP")
    profit_loss: float | None = Field(None, description="Profit (positive) or loss (negative) for the period, GBP")
    net_assets: float | None = Field(None, description="Net assets (liabilities if negative), GBP")
    cash: float | None = Field(None, description="Cash at bank and in hand, GBP")
    employees: int | None = Field(None, ge=0, description="Average number of employees")
