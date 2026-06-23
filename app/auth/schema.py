from pydantic import BaseModel, EmailStr, Field, field_validator
from enum import Enum

class RoleEnum(str, Enum):
    vendor = "vendor"
    customer = "customer"
    admin = "admin"

class UserSignUp(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: RoleEnum = RoleEnum.customer
    bank_name: str | None = None
    bank_account_number: str | None = None
    bank_code: str | None = None
    recipient_code: str | None = None
    
    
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
    


class ResetPasswordSubmit(BaseModel):
    token: str
    new_password: str

class VerifyAccountSubmit(BaseModel):
    email: EmailStr
    code: str