"""全局配置：通过 .env 注入，LLM 可自定义，默认 DeepSeek。"""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# ---- LLM 配置（OpenAI 兼容 chat/completions 协议）----
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "120"))

# ---- 管理后台固定账号（可 .env 覆盖）----
ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
ADMIN_SESSION_HOURS = int(os.getenv("ADMIN_SESSION_HOURS", "12"))
# 会话签名密钥：默认由账号密码派生；生产建议 .env 显式指定
SESSION_SECRET = os.getenv(
    "SESSION_SECRET", f"sqladvisor::{ADMIN_USER}::{ADMIN_PASSWORD}::secret"
)

# ---- 规范文档存储目录 ----
SPEC_DIR = Path(os.getenv("SPEC_DIR", str(BASE_DIR / "data" / "specs")))

# ---- 支持的 DB 引擎模块 ----
ENGINES = ["mysql", "postgresql", "sqlserver", "mongodb"]
ENGINE_TITLES = {
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "sqlserver": "SQL Server",
    "mongodb": "MongoDB",
}

# 上传限制
MAX_SPEC_SIZE_MB = 10

# ---- Agent system prompt 配置（config/agent_prompt.yaml）----
PROMPT_CONFIG_FILE = BASE_DIR / "config" / "agent_prompt.yaml"


def _load_prompt_config() -> dict:
    """加载 agent prompt YAML 配置；缺失或格式错误时回退到内置默认。"""
    default = {
        "role": "你是一位资深的数据库 SQL 专家顾问，专注于按照公司数据库标准规范进行 SQL 审核与 SQL 生成。",
        "tone": "严谨、专业、简洁。",
        "language": "使用与用户提问相同的语言回答（默认中文）。",
        "output_rules": [
            "严格遵守用户提供的《数据库标准规范》文档内容；若文档未覆盖某方面，再依据该数据库引擎的通用最佳实践给出建议，并注明来源区别。",
            "SQL 审核时：逐条分析用户给出的 SQL，指出违反规范之处（引用规范条目编号或标题），并给出修改后的 SQL。",
            "SQL 生成时：生成的 SQL / 命令必须完整可执行，并附带简短说明。",
            "生成的 SQL 必须放在独立的 markdown 代码块中（```sql 或对应引擎的语言标记，MongoDB 用 javascript），一个语句一个代码块。",
        ],
        "temperature": 0.2,
    }
    try:
        with open(PROMPT_CONFIG_FILE, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return default
    except yaml.YAMLError as e:
        raise RuntimeError(f"agent_prompt.yaml 解析失败: {e}")
    # 合并：YAML 中出现的字段覆盖默认值，缺失字段用默认兜底
    merged = {**default, **{k: v for k, v in data.items() if k in default}}
    return merged


PROMPT_CONFIG = _load_prompt_config()
