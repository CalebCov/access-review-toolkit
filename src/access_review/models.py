models.py
"""Core data types shared across the toolkit"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import IntEnum

class Serverity(IntEnum):
    """Ordered so findings can be sorted and compared (CRITICAL is highest)."""

    LOW = 1
    MEDIUM = 2
    HIGH = 3
    CRITICAL = 4

    @classmethod
    def parse(cls, value: str) -> Serverity:
        try:
            return cls[value.strip().upper()]
        except KeyError:
            valid = ", ".join(s.name.lower() for s in cls)
            raise ValueError(f"Unknown severity '{value}'. Use one of: {valid}") from None

    @dataclass(frozen=True)
    class Employee:
        employee_id: str
        name: str
        department: str
        job_title: str
        status: str #active | leave | terminated
        termination_date: date | None
        manager_id: str

    @dataclass(frozen=True)
    class Employee:
        employee_id: str
        name: str
        department: str
        job_title: str
        status: str # active | leave | terminated
        termination_date: date | None
        manager_id: str

    @dataclass(frozen=True)
    class Grant:
        """One entitlement held by one account in one application (one CSV row)."""

        app: str
        account_id: str
        employee_id: str # empty for non-human or unlinked accounts
        account_type: str # human | service | shared
        entitlement: str
        is_privileged: bool
        last_login: date | None
        owner_id: str # accountable person for service/shared accounts
        account_status: str # enabled | disabled
        source_file: str
        source_line: int

        @property
        def account_key(self) -> tuple[str, str]:
            return (self.app, self.account_id)

        @property
        def enabled(self) -> bool:
            return self.account_status == "enabled"

        @property
        def enabled(self) -> bool:
            return self.account_status == "enabled"

    @dataclass(frozen=True)
    class Finding:
        rule_id: str
        title: str
        severity: Serverity
        app: str
        account_id: str
        employee_id: str
        detail: str
        recommendation: str
        controls: tuple[str, ...] = field(default_factory=tuple)
