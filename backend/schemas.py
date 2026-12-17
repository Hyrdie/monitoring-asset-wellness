import re
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.alias_generators import to_camel

from .models import Role

USERNAME = re.compile(r"^[a-z0-9._-]{3,64}$")


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class _PasswordRule(Camel):
    @field_validator("password", check_fields=False)
    @classmethod
    def check_password(cls, value):
        if value is not None and not (8 <= len(value.encode()) <= 72):
            raise ValueError("Kata sandi harus 8–72 byte.")
        return value


class UserOut(Camel):
    id: int
    username: str
    full_name: str
    role: Role
    is_active: bool
    created_at: object
    last_login_at: object | None


class Login(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class UserCreate(_PasswordRule):
    username: str
    full_name: str = Field(default="", max_length=120)
    role: Role
    password: str

    @field_validator("username")
    @classmethod
    def check_username(cls, value):
        value = value.strip().lower()
        if not USERNAME.match(value):
            raise ValueError("Nama pengguna 3–64 karakter: huruf kecil, angka, titik, garis bawah, atau tanda hubung.")
        return value


class UserUpdate(_PasswordRule):
    full_name: str | None = Field(default=None, max_length=120)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = None


class TableExport(BaseModel):
    format: str = Field(pattern="^(csv|xlsx)$")
    page: str = Field(max_length=40)
    table: str = Field(max_length=60)
    title: str = Field(default="", max_length=100)
    filters: str = Field(default="", max_length=500)
    snapshot: str = Field(default="", max_length=10)
    headers: list[str] = Field(max_length=50)
    rows: list[list[str]] = Field(max_length=20000)


class ReportRow(BaseModel):
    label: str = Field(max_length=80)
    counts: list[list[int]] = Field(min_length=1, max_length=2)  # per period: [hijau, kuning, merah]


class ReportAsset(BaseModel):
    """One asset for the PLTA sheets of the Excel report, laid out like the BB/BS/BM sheets of the database."""
    plant: str = Field(max_length=40)
    kks: str = Field(max_length=64)
    desc: str = Field(default="", max_length=500)
    condition: str = Field(default="", max_length=200)
    conditionCategory: str = Field(default="", max_length=16)
    age: str = Field(default="", max_length=40)
    ageCategory: str = Field(default="", max_length=16)
    ageConfirmed: bool = False
    plan: str = Field(default="", max_length=1000)
    spare: str = Field(default="", max_length=64)
    wellness: str = Field(default="", max_length=16)
    acr: float | None = None
    mpi: float | None = None
    judgement: str = Field(default="", max_length=40)  # last Engineering Judgement in the data


class WellnessReport(BaseModel):
    format: str = Field(pattern="^(pptx|xlsx)$")
    downloadedAt: str = Field(default="", max_length=40)
    assets: list[ReportAsset] = Field(default_factory=list, max_length=5000)
    title: str = Field(default="Hasil Asset Wellness", max_length=80)
    subtitle: str = Field(default="", max_length=200)
    page: str = Field(default="summary", max_length=40)
    periods: list[str] = Field(min_length=1, max_length=2)
    rows: list[ReportRow] = Field(min_length=1, max_length=60)


class ChangeRow(BaseModel):
    kks: str = Field(max_length=64)
    desc: str = Field(default="", max_length=500)
    program: str = Field(default="", max_length=500)


class WellnessChanges(BaseModel):
    title: str = Field(default="Daftar Aset yang Berubah Status Wellness", max_length=120)
    subtitle: str = Field(default="", max_length=200)
    page: str = Field(default="history", max_length=40)
    periods: list[str] = Field(min_length=2, max_length=2)
    source: str = Field(default="", max_length=60)  # date of the data used for Deskripsi and Tindak Lanjut
    rows: list[ChangeRow] = Field(max_length=5000)


class AgeConfirmationIn(BaseModel):
    kks: str = Field(min_length=1, max_length=64)
    category: str = Field(default="", max_length=16)  # category recorded in the data
    confirmed: str = Field(pattern="^(M|T|ST)$")       # category chosen by the user
    note: str = Field(default="", max_length=500)


class UploadStart(Camel):
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=1)
    content_type: str = Field(default="", max_length=255)
    snapshot_date: date


class UploadAbort(Camel):
    error: str = Field(default="", max_length=500)
