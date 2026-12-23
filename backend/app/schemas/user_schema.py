
from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    ConfigDict,
    field_validator
)
from typing import Literal


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(
        ..., min_length=8, max_length=72, repr=False
    )

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError(
                "Password must not exceed 72 bytes"
            )
        return value


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., repr=False)


class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    role: Literal["citizen", "officer", "admin"]
    
class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserResponse