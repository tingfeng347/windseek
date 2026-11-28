"""仪表盘服务 - 统计数据、用户信息与最近活动。"""
from datetime import datetime

from windseek.models.chat import ChatMessage, ChatSession
from windseek.models.user import User
from windseek.services.chat_service import ChatService
from windseek.services.knowledge_service import KnowledgeService
from windseek.services.user_service import UserService


class DashboardService:
    """工作台所需的聚合数据。"""

    @staticmethod
    async def get_statistics(current_user: User) -> dict:
        """统计会话、登录与知识库文件数量（非管理员仅统计自己）。"""
        user_stats = await UserService.get_statistics()

        # 管理员统计所有用户，普通用户只统计自己
        if current_user.is_superuser:
            total_sessions = await ChatSession.all().count()
        else:
            chat_stats = await ChatService.get_chat_statistics(current_user.id)
            total_sessions = chat_stats["total_sessions"]

        knowledge_file_count = 0
        if current_user.is_superuser:
            knowledge_file_count = KnowledgeService.count_files(
                KnowledgeService.get_data_path(),
                KnowledgeService.allowed_types(),
            )

        return {
            "unread_notifications": 9,
            "total_notifications": 279,
            "today_login_count": user_stats["today_login_count"] if current_user.is_superuser else 0,
            "knowledge_file_count": knowledge_file_count,
            "total_sessions": total_sessions,
        }

    @staticmethod
    def get_user_info(current_user: User) -> dict:
        """问候语、角色与当前时间。"""
        now = datetime.now()  # noqa: DTZ005 - 问候语按服务器本地时间展示
        hour = now.hour

        if 5 <= hour < 12:
            greeting = "上午好"
        elif 12 <= hour < 14:
            greeting = "中午好"
        elif 14 <= hour < 18:
            greeting = "下午好"
        else:
            greeting = "晚上好"

        role_name = "超级管理员" if current_user.is_superuser else "普通用户"
        weekdays = {0: "星期一", 1: "星期二", 2: "星期三", 3: "星期四", 4: "星期五", 5: "星期六", 6: "星期日"}

        return {
            "greeting": greeting,
            "username": current_user.nickname or current_user.username,
            "role": role_name,
            "department": "windseek",
            "current_time": now.strftime("%H:%M:%S"),
            "current_date": f"{now.strftime('%Y年%m月%d日')} {weekdays[now.weekday()]}",
        }

    @staticmethod
    async def get_recent_activities(user_id: int, limit: int = 10) -> list[dict]:
        """最近会话活动。"""
        messages = await ChatMessage.filter(session__user_id=user_id).order_by(
            "-created_at"
        ).limit(limit).prefetch_related("session")

        activities = []
        for msg in messages:
            activities.append({
                "type": "chat",
                "title": f"{'发送消息' if msg.role == 'user' else '收到回复'}",
                "content": msg.content[:50] + ("..." if len(msg.content) > 50 else ""),
                "session_title": msg.session.title if msg.session else "未知会话",
                "created_at": msg.created_at.isoformat() if msg.created_at else None,
            })
        return activities
