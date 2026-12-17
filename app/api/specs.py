"""规范文档 API。

权限模型：
- 普通用户：列表、查看内容（GET，只读）
- 管理员（登录后台）：上传、删除、下载（写操作，需会话 cookie）
"""
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse

from ..config import ENGINES
from ..services import spec_service
from .auth import require_admin

router = APIRouter(prefix="/api/specs", tags=["specs"])


def _check_engine(engine: str) -> None:
    if engine not in ENGINES:
        raise HTTPException(status_code=400, detail=f"不支持的引擎: {engine}")


@router.get("/{engine}")
def list_specs(engine: str):
    """列出该引擎的规范文档（所有用户）。"""
    _check_engine(engine)
    try:
        return spec_service.list_specs(engine)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{engine}/file/{name}")
def get_spec(engine: str, name: str):
    """查看规范文档内容（所有用户，页面内点击查看）。"""
    _check_engine(engine)
    try:
        text = spec_service.get_spec(engine, name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return PlainTextResponse(text)


@router.post("/{engine}/upload")
async def upload_spec(engine: str, request: Request, file: UploadFile = File(...),
                      _admin: None = Depends(require_admin)):
    """上传规范文档（仅管理员）。"""
    _check_engine(engine)
    content = await file.read()
    try:
        specs = spec_service.save_spec(engine, file.filename or "spec.md", content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"engine": engine, "message": "上传成功", **specs}


@router.get("/{engine}/download/{name}")
def download_spec(engine: str, name: str, _admin: None = Depends(require_admin)):
    """下载规范文档原文件（仅管理员）。"""
    _check_engine(engine)
    try:
        text = spec_service.get_spec(engine, name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return PlainTextResponse(
        text,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.delete("/{engine}/file/{name}")
def delete_spec(engine: str, name: str, _admin: None = Depends(require_admin)):
    """删除规范文档（仅管理员）。"""
    _check_engine(engine)
    try:
        specs = spec_service.delete_spec(engine, name)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"engine": engine, "message": "删除成功", **specs}
