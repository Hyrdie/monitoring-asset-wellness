import re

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
