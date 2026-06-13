from pydantic import BaseModel, EmailStr, Field, field_validator
from enum import Enum

class RoleEnum(str, Enum):
    vendor = "vendor"
    customer = "customer"

class UserSignUp(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: RoleEnum = RoleEnum.customer

    @field_validator("email")
    def validate_gmail(cls, v):
        if not v.endswith("@gmail.com"):
            raise ValueError("Only @gmail.com emails are allowed")
        return v
    
class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str

    model_config = {
    "from_attributes": True
}

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"

class ForgetPassword(BaseModel):
    email: EmailStr

    @field_validator("email")
    def validate_gmail(cls, v):
        if not v.endswith("@gmail.com"):
            raise ValueError("Only @gmail.com emails are allowed")
        return v


class ResetPasswordSubmit(BaseModel):
    token: str
    new_password: str

class VerifyAccountSubmit(BaseModel):
    email: EmailStr
    code: str