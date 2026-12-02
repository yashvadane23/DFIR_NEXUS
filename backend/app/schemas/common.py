from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class BootstrapAdminRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    role_name: str


class UserUpdateRequest(BaseModel):
    role_name: Optional[str] = None
    is_active: Optional[bool] = None
    full_name: Optional[str] = None


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: Optional[str] = None
    incident_type: str = "General Investigation"
    priority: str = "Medium"
    quota_mb: Optional[int] = Field(default=None, ge=10, le=50000)
    enable_encryption: bool = False
    encryption_password: Optional[str] = Field(default=None, min_length=8)


class CaseUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    conclusions: Optional[str] = None
    quota_mb: Optional[int] = Field(default=None, ge=10, le=50000)


class DecryptEvidenceRequest(BaseModel):
    password: Optional[str] = None
    recovery_key: Optional[str] = None


class ReportGenerateRequest(BaseModel):
    case_id: int
    report_format: str = Field(..., pattern="^(pdf|docx|pptx|xlsx)$")


class RevokeCertificateRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class ToolExecuteRequest(BaseModel):
    evidence_id: Optional[int] = None


class SettingsUpdateRequest(BaseModel):
    settings: Dict[str, str]
