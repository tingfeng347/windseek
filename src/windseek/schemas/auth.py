"""
认证相关模式
"""
import re
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class UserCreate(BaseModel):
    """用户注册请求"""
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    email: EmailStr = Field(..., description="邮箱")
    password: str = Field(..., min_length=6, max_length=50, description="密码")
    nickname: str | None = Field(None, max_length=50, description="昵称")
    
    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_]+$", v):
            raise ValueError("用户名只能包含字母、数字和下划线")
        return v


class UserLogin(BaseModel):
    """用户登录请求"""
    username: str = Field(..., description="用户名或邮箱")
    password: str = Field(..., description="密码")


class TokenResponse(BaseModel):
    """Token 响应"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 1800


class RefreshTokenRequest(BaseModel):
    """刷新 Token 请求"""
    refresh_token: str


class UserInfo(BaseModel):
    """用户信息"""
    id: int
    username: str
    email: str
    nickname: str | None = None
    phone: str | None = None
    is_active: bool = True
    is_superuser: bool = False
    login_count: int = 0
    last_login: datetime | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class UserUpdate(BaseModel):
    """用户信息更新"""
    nickname: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=20)


class PasswordChange(BaseModel):
    """修改密码"""
    old_password: str
    new_password: str = Field(..., min_length=6, max_length=50)


class UserManagementCreate(BaseModel):
    """管理员创建用户"""
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    email: EmailStr = Field(..., description="邮箱")
    password: str = Field(..., min_length=6, max_length=50, description="密码")
    nickname: str | None = Field(None, max_length=50, description="昵称")
    phone: str | None = Field(None, max_length=20, description="手机号")
    is_superuser: bool = Field(default=False, description="是否为管理员")
    
    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9_]+$", v):
            raise ValueError("用户名只能包含字母、数字和下划线")
        return v


class UserManagementUpdate(BaseModel):
    """管理员更新用户"""
    username: str | None = Field(None, min_length=3, max_length=50, description="用户名")
    email: EmailStr | None = Field(None, description="邮箱")
    nickname: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=20)
    is_active: bool | None = None
    is_superuser: bool | None = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        if v is not None and not re.match(r"^[a-zA-Z0-9_]+$", v):
            raise ValueError("用户名只能包含字母、数字和下划线")
        return v


class UserManagementResponse(BaseModel):
    """用户管理响应"""
    id: int
    username: str
    email: str
    nickname: str | None = None
    phone: str | None = None
    is_active: bool = True
    is_superuser: bool = False
    login_count: int = 0
    last_login: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None

    class Config:
        from_attributes = True


class UserListResponse(BaseModel):
    """用户列表响应"""
    total: int
    page: int
    page_size: int
    items: list[UserManagementResponse]
