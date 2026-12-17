"""对话 API：SQL 审核与 SQL 生成。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..config import ENGINES
from ..services import llm_service

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    engine: str = Field(..., description="数据库引擎")
    question: str = Field(..., min_length=1, max_length=8000)


class ChatResponse(BaseModel):
    engine: str
    model: str
    usage: dict
    raw: str
    segments: list

    model_config = {"protected_namespaces": ()}


@router.post("", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if req.engine not in ENGINES:
        raise HTTPException(status_code=400, detail=f"不支持的引擎: {req.engine}")
    try:
        return await llm_service.chat(req.engine, req.question)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM 调用失败: {e}")
