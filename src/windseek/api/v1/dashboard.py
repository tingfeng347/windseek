"""
仪表盘 API
"""
from fastapi import APIRouter, Depends

from windseek.api.deps import get_current_user
from windseek.models.user import User
from windseek.schemas.response import ResponseModel
from windseek.services.dashboard_service import DashboardService

router = APIRouter()

@router.get("/statistics", response_model=ResponseModel, summary="获取仪表盘统计数据")
async def get_dashboard_statistics(current_user: User = Depends(get_current_user)):
    """获取仪表盘统计数据"""
    data = await DashboardService.get_statistics(current_user)
    return ResponseModel(code=200, message="success", data=data)


@router.get("/user-info", response_model=ResponseModel, summary="获取仪表盘用户信息")
async def get_dashboard_user_info(current_user: User = Depends(get_current_user)):
    """获取仪表盘显示的用户信息"""
    data = DashboardService.get_user_info(current_user)
    return ResponseModel(code=200, message="success", data=data)


@router.get("/recent-activities", response_model=ResponseModel, summary="获取最近会话")
async def get_recent_activities(limit: int = 10, current_user: User = Depends(get_current_user)):
    """获取最近的活动记录"""
    data = await DashboardService.get_recent_activities(current_user.id, limit)
    return ResponseModel(code=200, message="success", data=data)
