# SQL Advisor 智能体

DB 团队的 SQL 审核与 SQL 生成智能体。支持 MySQL / PostgreSQL / SQL Server / MongoDB 四大引擎模块，依据上传的数据库标准规范文档（Markdown）进行 SQL 审核与 SQL 生成。

## 功能特性

- **多引擎模块**：MySQL / PostgreSQL / SQL Server / MongoDB，左侧导航点击，右侧页面联动切换
- **对话式 SQL 审核与生成**：基于 LLM（默认 DeepSeek，可自定义），生成的 SQL 以独立代码块呈现，支持一键复制
- **规范文档管理与权限分离**：普通用户在前台只读浏览规范（点击查看内容）；管理员经 `/admin` 登录后上传/下载/删除规范文档
- **LLM 灵活注入**：通过 `.env` 配置，无需改代码即可切换模型供应商
- **无会话状态**：不保存 session 与历史会话，每次请求独立

## 技术栈

| 组件 | 选型 |
|------|------|
| 语言 | Python 3.12+ |
| Web 框架 | FastAPI + Uvicorn |
| LLM 调用 | httpx（OpenAI 兼容 chat/completions 协议） |
| 配置 | .env（LLM）+ YAML（agent 风格） |
| 前端 | 原生 HTML + JS，AJAX 异步更新 |

## 项目结构

```
sqladvisor_agent/
├── app/
│   ├── config.py            # .env 配置加载（LLM / 存储路径 / prompt YAML）
│   ├── services/
│   │   ├── llm_service.py   # LLM 调用、System Prompt、回复代码块解析
│   │   └── spec_service.py  # 规范文档管理（上传/列表/读取/删除）
│   ├── api/
│   │   ├── chat.py          # POST /api/chat 对话接口
│   │   └── specs.py         # 规范文档接口
│   └── static/
│       └── index.html       # 前端页面（左侧导航 + 右侧联动）
├── data/specs/<engine>/     # 规范文档存储目录（按引擎隔离）
├── config/agent_prompt.yaml # agent 回答风格配置（role/tone/output_rules/temperature）
├── .env.example             # 环境变量模板
├── requirements.txt         # 依赖清单
├── changelog.md             # 迭代记录（最新在上）
└── agents.md                # 开发约定
```

## 快速开始

### 1. 安装依赖

系统 Python 环境已具备全部依赖；新环境按 `requirements.txt` 安装：

```bash
pip3 install fastapi uvicorn httpx python-dotenv python-multipart PyYAML \
  -i https://pypi.tuna.tsinghua.edu.cn/simple
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`：

```ini
LLM_BASE_URL=https://api.deepseek.com     # 任何 OpenAI 兼容接口均可
LLM_API_KEY=sk-xxxx                       # 必填
LLM_MODEL=deepseek-chat                    # 模型名

# 管理后台账号（/admin 页面登录用，默认 admin/admin123）
ADMIN_USER=admin
ADMIN_PASSWORD=admin123
```

### 3. 启动服务

方式一（uvicorn）：

```bash
python3 -m uvicorn app.main:app --port 8765
```

方式二（直接运行，支持 `--host` / `--port`）：

```bash
python3 -m app.main --port 8765
```

浏览器打开 `http://127.0.0.1:8765`。

### 方式三：Docker 部署

#### 1. 构建镜像

```bash
docker build -t sqladvisor-agent .
```

镜像只打包核心代码（`app/` + `config/` + 依赖），`.env`、规范文档、git 记录均不进镜像（见 `.dockerignore`）。

#### 2. 运行容器（.env 通过参数注入）

方式 A —— 逐个环境变量注入：

```bash
docker run -d --name sqladvisor \
  -p 8765:8765 \
  -e LLM_BASE_URL=https://api.deepseek.com \
  -e LLM_API_KEY=sk-xxxx \
  -e LLM_MODEL=deepseek-chat \
  -e ADMIN_USER=admin \
  -e ADMIN_PASSWORD=admin123 \
  sqladvisor-agent
```

方式 B —— 用 `--env-file` 整体注入（推荐，复用本地 `.env` 文件）：

```bash
docker run -d --name sqladvisor \
  -p 8765:8765 \
  --env-file .env \
  sqladvisor-agent
```

> 两种方式等价；镜像内不含任何密钥，配置只在运行时进入容器。

#### 3. （推荐）规范文档持久化

上传的规范文档默认写在容器内 `data/specs/`，容器删除即丢失。挂载卷持久化：

```bash
docker run -d --name sqladvisor \
  -p 8765:8765 \
  --env-file .env \
  -v /your/path/specs:/app/data/specs \
  sqladvisor-agent
```

#### 4. 常用运维命令

```bash
docker logs -f sqladvisor          # 看日志
docker restart sqladvisor          # 重启（改 agent_prompt.yaml 风格后需重启生效）
docker exec sqladvisor env | grep LLM   # 检查注入的 LLM 配置（不回显 key 值时注意权限）
docker rm -f sqladvisor             # 删除容器
```

镜像内置 `HEALTHCHECK`（每 30s 探活 `/api/specs/mysql`），可用 `docker ps` 查看 `(healthy)` 状态。

### 4. 使用流程

**管理员（先准备规范文档）**

1. 打开 `http://127.0.0.1:8765/admin`，用 `.env` 配置的账号登录（默认 `admin` / `admin123`）
2. 选择引擎 → 上传该引擎的公司规范文档（.md，支持拖拽），可查看 / 下载 / 删除

**普通用户（前台对话）**

1. 打开 `http://127.0.0.1:8765`
2. 左侧导航选择数据库引擎（如 MySQL）
3. 「标准规范文档」区只读展示该引擎的规范，点击文档名即可查看内容（不可上传/删除/下载）
4. 在对话框提问，例如：
   - `审核这条 SQL：SELECT * FROM order_info WHERE create_time > '2026-01-01'`
   - `帮我生成订单表的分页查询 SQL`
4. 回复中的 SQL 渲染为代码块卡片，点击「复制」即可取用

> 未上传规范文档时，智能体按通用最佳实践回答并提醒上传。

### 5. 自定义回答风格

编辑 `config/agent_prompt.yaml`，无需改代码，重启服务生效：

```yaml
role: "你是一位资深的数据库 SQL 专家顾问……"   # 角色设定
tone: "严谨、专业、简洁。"                     # 回答风格/语气
language: "使用与用户提问相同的语言回答（默认中文）。"
output_rules:                                  # 回答格式要求（SQL 代码块等，建议保留）
  - "……"
temperature: 0.2                               # 采样温度，审核场景建议偏低
```

YAML 文件缺失时回退内置默认；格式错误时启动即报错并提示具体位置。

## API 摘要

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/chat` | 对话（SQL 审核/生成），body：`{"engine": "mysql", "question": "..."}` |
| POST | `/api/auth/login` | 管理后台登录（固定账号），body：`{"username": "...", "password": "..."}` |
| POST | `/api/auth/logout` | 登出 |
| GET | `/api/auth/status` | 当前会话是否管理员 |
| GET | `/api/specs/{engine}` | 列出该引擎的规范文档（所有用户） |
| GET | `/api/specs/{engine}/file/{name}` | 查看规范文档原文（所有用户） |
| POST | `/api/specs/{engine}/upload` | 上传 .md 规范文档（**管理员**） |
| GET | `/api/specs/{engine}/download/{name}` | 下载规范文档（**管理员**） |
| DELETE | `/api/specs/{engine}/file/{name}` | 删除规范文档（**管理员**） |

完整交互式文档见 `http://127.0.0.1:8765/docs`。

## 约定与注意事项

- LLM 通过 `.env` 注入，规范文档存本地文件（`data/specs/`）
- 应用自身无数据库依赖，纯无状态服务
- 权限：管理后台为固定账号（`ADMIN_USER` / `ADMIN_PASSWORD`，会话签名默认由账号密码派生，生产建议显式配置 `SESSION_SECRET`）；前台所有访客可读规范内容
- 不启用 session 记忆与历史会话保留（聊天上下文）
- 规范文档上传限制：仅 `.md`，单文件 ≤ 10MB，文件名做了路径穿越防护
- 迭代记录写入 `changelog.md`，最新记录在上方

## 迭代记录

见 [changelog.md](changelog.md)。
