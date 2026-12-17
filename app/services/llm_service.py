"""LLM 服务：调用 OpenAI 兼容的 chat/completions 接口（默认 DeepSeek，可 .env 自定义）。"""
import re

import httpx

from ..config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT, PROMPT_CONFIG
from .spec_service import get_engine_specs_text


def _build_system_prompt() -> str:
    """从 config/agent_prompt.yaml 拼装 system prompt。"""
    rules = "\n".join(
        f"{i}. {rule}" for i, rule in enumerate(PROMPT_CONFIG["output_rules"], 1)
    )
    return (
        f"{PROMPT_CONFIG['role']}\n\n"
        f"回答风格：{PROMPT_CONFIG['tone']}\n"
        f"回答语言：{PROMPT_CONFIG['language']}\n\n"
        f"规则：\n{rules}"
    )


def _strip_code_blocks(text: str) -> list[dict]:
    """从 LLM 回复中提取代码块（供前端渲染成代码卡片）。"""
    blocks = []
    pattern = re.compile(r"```([\w+-]*)\s*\n(.*?)```", re.S)
    pos = 0
    for m in pattern.finditer(text):
        before = text[pos:m.start()]
        blocks.append({"type": "text", "content": before})
        blocks.append({
            "type": "code",
            "lang": (m.group(1) or "sql").lower(),
            "content": m.group(2).rstrip("\n"),
        })
        pos = m.end()
    blocks.append({"type": "text", "content": text[pos:]})
    # 去掉空文本段
    return [b for b in blocks if b["type"] != "text" or b["content"].strip()]


async def chat(engine: str, question: str) -> dict:
    """针对指定引擎对话：拼装规范文档 + 用户问题，调用 LLM。"""
    if not LLM_API_KEY:
        raise RuntimeError("LLM_API_KEY 未配置，请在项目根目录 .env 中设置")

    spec_text = get_engine_specs_text(engine)
    if spec_text:
        user_content = f"【当前数据库引擎】{engine}\n【公司数据库标准规范】\n{spec_text}\n\n【我的问题】\n{question}"
    else:
        user_content = f"【当前数据库引擎】{engine}\n（尚未上传规范文档，请依据通用最佳实践回答，并提醒我上传规范文档）\n\n【我的问题】\n{question}"

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": _build_system_prompt()},
            {"role": "user", "content": user_content},
        ],
        "temperature": float(PROMPT_CONFIG.get("temperature", 0.2)),
        "stream": False,
    }
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
    url = f"{LLM_BASE_URL}/chat/completions"

    async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    return {
        "engine": engine,
        "model": data.get("model", LLM_MODEL),
        "usage": data.get("usage", {}),
        "raw": content,
        "segments": _strip_code_blocks(content),
    }
