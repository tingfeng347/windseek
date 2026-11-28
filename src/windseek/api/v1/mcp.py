"""Administrator-managed MCP server settings and connection checks."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from windseek.agent.manager import agent_manager
from windseek.agent.mcp.multi_mcp import invalidate_mcp_tools, test_mcp_connection
from windseek.api.deps import get_current_superuser, get_current_user
from windseek.models.user import User
from windseek.schemas.response import ResponseModel
from windseek.services.mcp_configs import MCPConfigs

router = APIRouter()
available_router = APIRouter()


class MCPServerInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    transport: Literal["stdio", "streamable_http"]
    enabled: bool = True
    command: str = ""
    args: list[str] = Field(default_factory=list)
    env: dict[str, str | None] = Field(default_factory=dict)
    url: str = ""
    headers: dict[str, str | None] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_connection(self):
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("服务名称不能为空")
        if self.transport == "stdio" and not self.command.strip():
            raise ValueError("本地服务需要启动命令")
        if self.transport == "streamable_http" and not self.url.startswith(("http://", "https://")):
            raise ValueError("云端服务需要 HTTP(S) 地址")
        return self


@available_router.get("/available", response_model=ResponseModel)
async def list_available_servers(current_user: User = Depends(get_current_user)):
    """Return enabled MCP names for the chat command palette without exposing secrets."""
    return ResponseModel(
        code=200,
        message="success",
        data=[MCPConfigs.public(item) for item in MCPConfigs.list() if item.get("enabled", True)],
    )


async def refresh_tools() -> None:
    invalidate_mcp_tools()
    await agent_manager.refresh_async()


@router.get("", response_model=ResponseModel)
async def list_servers(current_user: User = Depends(get_current_superuser)):
    return ResponseModel(code=200, message="success", data=[MCPConfigs.public(item) for item in MCPConfigs.list()])


@router.post("", response_model=ResponseModel)
async def create_server(body: MCPServerInput, current_user: User = Depends(get_current_superuser)):
    try:
        entry = MCPConfigs.save(body.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await refresh_tools()
    return ResponseModel(code=200, message="创建成功", data=MCPConfigs.public(entry))


@router.put("/{server_id}", response_model=ResponseModel)
async def update_server(server_id: str, body: MCPServerInput, current_user: User = Depends(get_current_superuser)):
    try:
        entry = MCPConfigs.save(body.model_dump(), server_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    await refresh_tools()
    return ResponseModel(code=200, message="保存成功", data=MCPConfigs.public(entry))


@router.delete("/{server_id}", response_model=ResponseModel)
async def delete_server(server_id: str, current_user: User = Depends(get_current_superuser)):
    try:
        MCPConfigs.delete(server_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await refresh_tools()
    return ResponseModel(code=200, message="已删除")


@router.post("/{server_id}/test", response_model=ResponseModel)
async def test_server(server_id: str, current_user: User = Depends(get_current_superuser)):
    try:
        entry = MCPConfigs.get(server_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        tools = await test_mcp_connection(entry)
    except TimeoutError:
        return ResponseModel(code=200, message="连接超时", data={"connected": False, "error": "连接超时（15 秒），请检查服务地址、启动命令和网络", "tools": []})
    except Exception as exc:  # noqa: BLE001 - connection errors are user-facing test results
        return ResponseModel(code=200, message="连接失败", data={"connected": False, "error": str(exc), "tools": []})
    return ResponseModel(code=200, message="连接成功", data={"connected": True, "tools": tools})
