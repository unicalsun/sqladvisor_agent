# SQL Advisor 智能体镜像
# 构建：docker build -t sqladvisor-agent .
# 运行：docker run -d -p 8765:8765 --env-file .env sqladvisor-agent
FROM python:3.12-slim

LABEL maintainer="DB Team" description="SQL Advisor 智能体（SQL 审核与生成）"

# 环境变量默认值（可被 docker run -e / --env-file 覆盖）
ENV LLM_BASE_URL=https://api.deepseek.com \
    LLM_MODEL=deepseek-chat \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 先单独拷贝依赖清单，利用镜像层缓存
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 核心代码（.dockerignore 已排除 .env / data / .git 等敏感与运行时内容）
COPY app/ ./app/
COPY config/ ./config/

# 规范文档目录（运行时建议挂载卷持久化）
RUN mkdir -p data/specs/mysql data/specs/postgresql data/specs/sqlserver data/specs/mongodb

# 非 root 运行
RUN useradd -r -s /usr/sbin/nologin sqladvisor && chown -R sqladvisor:sqladvisor /app
USER sqladvisor

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8765/api/specs/mysql', timeout=3)" || exit 1

CMD ["python3", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
