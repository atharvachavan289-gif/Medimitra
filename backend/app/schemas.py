"""Request bodies. Every field is validated and cleaned before it is used."""
from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from .config import LANGUAGES
from .security import clean_text
from .services.extraction import ExtractedMedicine, ExtractedTest

_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class RegisterIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL.match(v):
            raise ValueError("Enter a valid email address.")
        return v


class LoginIn(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return v.strip().lower()


class DeleteAccountIn(Strict):
    password: str = Field(min_length=1, max_length=128)


class ProfileIn(Strict):
    name: Annotated[str, BeforeValidator(lambda v: clean_text(v, 60)), Field(min_length=1, max_length=60)]
    sex: Literal["male", "female"] | None = None
    birth_year: int | None = Field(default=None, ge=1900)
    allergies: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("birth_year")
    @classmethod
    def _year(cls, v: int | None) -> int | None:
        if v is not None and v > date.today().year:
            raise ValueError("Birth year cannot be in the future.")
        return v

    @field_validator("allergies")
    @classmethod
    def _allergies(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(a for a in (clean_text(x, 40) for x in v) if a))


class RecheckIn(Strict):
    medicines: list[ExtractedMedicine] = Field(default_factory=list, max_length=30)
    tests: list[ExtractedTest] = Field(default_factory=list, max_length=80)
    report_date: date | None = None
    title: str | None = Field(default=None, max_length=60)


class CalendarMedicine(Strict):
    name: Annotated[str, BeforeValidator(lambda v: clean_text(v, 80)), Field(min_length=1)]
    strength: Annotated[str | None, BeforeValidator(lambda v: clean_text(v, 40) or None)] = None
    frequency: Annotated[str | None, BeforeValidator(lambda v: clean_text(v, 40) or None)] = None
    duration: Annotated[str | None, BeforeValidator(lambda v: clean_text(v, 40) or None)] = None
    timing_note: Annotated[str | None, BeforeValidator(lambda v: clean_text(v, 40) or None)] = None


class CalendarIn(Strict):
    medicines: list[CalendarMedicine] = Field(min_length=1, max_length=30)
    language: str = "English"
    start_date: date | None = None
    days: int | None = Field(default=None, ge=1, le=365)

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in LANGUAGES:
            raise ValueError("Unsupported language.")
        return v


class TestReminder(Strict):
    test: Annotated[str, BeforeValidator(lambda v: clean_text(v, 60)), Field(min_length=1)]
    every_months: int = Field(ge=1, le=24)
    first_date: date | None = None


class TestRemindersIn(Strict):
    reminders: list[TestReminder] = Field(min_length=1, max_length=20)
    language: str = "English"

    @field_validator("language")
    @classmethod
    def _lang(cls, v: str) -> str:
        if v not in LANGUAGES:
            raise ValueError("Unsupported language.")
        return v
