"""规范文档服务：md 文件按引擎存于 data/specs/<engine>/，支持上传/列表/读取/删除。"""
import re
from pathlib import Path

from ..config import ENGINES, MAX_SPEC_SIZE_MB, SPEC_DIR

for eng in ENGINES:
    (SPEC_DIR / eng).mkdir(parents=True, exist_ok=True)


def _engine_dir(engine: str) -> Path:
    if engine not in ENGINES:
        raise ValueError(f"不支持的引擎: {engine}")
    return SPEC_DIR / engine


def _safe_name(engine: str, filename: str) -> str:
    """清洗文件名，防止路径穿越；强校验 .md 后缀。

    允许常见安全字符：字母、数字、下划线、连字符、点、括号、空格、加号、中文等。
    """
    name = Path(filename).name
    if not name.lower().endswith(".md"):
        raise ValueError("仅支持 .md 格式的规范文档")
    if not re.fullmatch(r"[\w\-一-鿿. ()（）+]+", name):
        raise ValueError("文件名包含非法字符")
    return name


def save_spec(engine: str, filename: str, content: bytes) -> dict:
    name = _safe_name(engine, filename)
    if len(content) > MAX_SPEC_SIZE_MB * 1024 * 1024:
        raise ValueError(f"文件超过 {MAX_SPEC_SIZE_MB}MB 上限")
    path = _engine_dir(engine) / name
    path.write_bytes(content)
    return list_specs(engine)


def list_specs(engine: str) -> dict:
    d = _engine_dir(engine)
    items = []
    for p in sorted(d.glob("*.md")):
        items.append({"name": p.name, "size_kb": round(p.stat().st_size / 1024, 1)})
    return {"engine": engine, "specs": items}


def get_spec(engine: str, name: str) -> str:
    name = _safe_name(engine, name)
    path = _engine_dir(engine) / name
    if not path.is_file():
        raise FileNotFoundError(f"规范文档不存在: {name}")
    return path.read_text(encoding="utf-8")


def delete_spec(engine: str, name: str) -> dict:
    name = _safe_name(engine, name)
    path = _engine_dir(engine) / name
    if not path.is_file():
        raise FileNotFoundError(f"规范文档不存在: {name}")
    path.unlink()
    return list_specs(engine)


def get_engine_specs_text(engine: str) -> str:
    """读取该引擎下全部规范文档，拼接为一段文本（供 LLM 上下文）。"""
    d = _engine_dir(engine)
    parts = []
    for p in sorted(d.glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        parts.append(f"### 规范文档：{p.name}\n{text}")
    return "\n\n".join(parts)
