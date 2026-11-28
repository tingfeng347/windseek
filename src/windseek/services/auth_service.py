"""
认证服务
"""
from datetime import datetime

from windseek.core.config import settings
from windseek.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
    verify_refresh_token,
)
from windseek.models.user import LoginLog, User
from windseek.schemas.auth import TokenResponse, UserCreate


def _parse_user_agent(user_agent: str | None) -> tuple[str | None, str | None]:
    """
    从 User-Agent 简单解析浏览器和操作系统

    为避免引入第三方依赖，这里实现一个足够用的轻量解析：
    - 浏览器：Chrome / Edge / Firefox / Safari
    - 操作系统：Windows / macOS / Linux / Android / iOS
    """
    if not user_agent:
        return None, None

    ua = user_agent.lower()

    # 浏览器判断（顺序很重要）
    browser = None
    if "edg/" in ua or "edge/" in ua:
        browser = "Microsoft Edge"
    elif "chrome/" in ua and "safari/" in ua:
        browser = "Google Chrome"
    elif "firefox/" in ua:
        browser = "Mozilla Firefox"
    elif "safari/" in ua and "chrome/" not in ua:
        browser = "Safari"

    # 操作系统判断
    os_name = None
    if "windows nt " in ua:
        os_name = "Windows"
    elif "mac os x" in ua:
        os_name = "macOS"
    elif "android" in ua:
        os_name = "Android"
    elif "iphone" in ua or "ipad" in ua:
        os_name = "iOS"
    elif "linux" in ua:
        os_name = "Linux"

    return browser, os_name


def _get_location_from_ip(ip_address: str | None) -> str | None:
    """
    根据 IP 地址获取大致登录地点

    当前仅做一个简单映射：
    - 本地 / 内网 IP 显示为“本地登录”
    真实环境可以在这里接入第三方 IP 地理位置服务。
    """
    if not ip_address:
        return None

    ip = ip_address.strip()
    if ip.startswith(("127.", "10.", "192.168.")) or ip == "::1":
        return "本地登录"

    # 其它 IP 暂时不解析，返回 None，在前端显示为“未知”
    return None


class AuthService:
    """认证服务类"""
    
    @staticmethod
    async def register(user_data: UserCreate) -> User:
        """用户注册"""
        # 检查用户名是否已存在
        existing_user = await User.filter(username=user_data.username).first()
        if existing_user:
            raise ValueError("用户名已存在")
        
        # 检查邮箱是否已存在
        existing_email = await User.filter(email=user_data.email).first()
        if existing_email:
            raise ValueError("邮箱已被注册")
        
        # 创建用户
        user = await User.create(
            username=user_data.username,
            email=user_data.email,
            hashed_password=hash_password(user_data.password),
            nickname=user_data.nickname or user_data.username
        )
        return user
    
    @staticmethod
    async def authenticate(username: str, password: str) -> User | None:
        """用户认证"""
        # 支持用户名或邮箱登录
        user = await User.filter(username=username).first()
        if not user:
            user = await User.filter(email=username).first()
        
        if not user:
            raise ValueError("无此用户")
        
        if not user.is_active:
            raise ValueError("账号已被禁用")
        
        if not verify_password(password, user.hashed_password):
            raise ValueError("密码错误")
        
        return user
    
    @staticmethod
    async def create_tokens(user: User) -> TokenResponse:
        """创建认证令牌"""
        access_token = create_access_token(data={"sub": str(user.id)})
        refresh_token = create_refresh_token(data={"sub": str(user.id)})
        
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )
    
    @staticmethod
    async def refresh_tokens(refresh_token: str) -> TokenResponse | None:
        """刷新令牌"""
        payload = verify_refresh_token(refresh_token)
        if not payload:
            return None
        
        user_id = payload.get("sub")
        if not user_id:
            return None
        
        user = await User.filter(id=int(user_id), is_active=True).first()
        if not user:
            return None
        
        return await AuthService.create_tokens(user)
    
    @staticmethod
    async def update_login_info(user: User):
        """更新用户登录信息"""
        user.login_count += 1
        user.last_login = datetime.now()  # noqa: DTZ005 - 数据库 use_tz=False，按配置时区写入本地朴素时间
        await user.save()
    
    @staticmethod
    async def create_login_log(user: User, ip_address: str | None = None, user_agent: str | None = None, 
                               status: bool = True, message: str | None = None):
        """创建登录日志"""
        browser, os_name = _parse_user_agent(user_agent)
        location = _get_location_from_ip(ip_address)

        await LoginLog.create(
            user=user,
            ip_address=ip_address,
            user_agent=user_agent,
            browser=browser,
            os=os_name,
            location=location,
            status=status,
            message=message
        )
