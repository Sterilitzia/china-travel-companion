# 中国旅行搭子 Render 部署

## 2026-10-30 最终版与界面更新

以 `trip觅食队/技术实现` 中的最终版为基线，已核对五个后端业务文件与原部署版本一致。
本次加入完整可编辑前端源码，界面采用奶油色背景、焦糖橙交互、旅行照片卡片与中英文首页文案；增加照片卡片的上一张/下一张按钮。
原有 AI 对话、菜单翻译、地图及多语言设置逻辑保持原有实现。

### 后续修改界面

前端源码位于 `frontend/src`，暖色主题集中在 `frontend/src/warm-ui.css`。
使用 Node.js 22.12+ 或 24 与 pnpm 11，在 `frontend` 目录执行：

```sh
pnpm install --frozen-lockfile
pnpm dev
```

打开开发地址可查看手机/平板预览；URL 加 `?embedded=1` 可直接查看自适应产品界面。
修改完成后执行 `pnpm build:deploy`，将编译产物写入仓库根目录 `static`，再提交源码和静态文件。
Render 继续使用下面的 Python 启动配置，无需增加 Node 构建步骤。

验证记录：前端生产构建通过；360px、390px、1024px、1440px 布局及卡片翻页、语言切换、设置保存、输入框交互已检查。
这些检查不代表真实模型和地图服务联调通过，在线功能仍依赖 Render 的环境变量和服务状态。

此目录是独立云端部署包，前端构建文件及后端业务代码与现有项目一致。
不包含 .env、模型密钥、地图密钥、日志或测试照片。

## GitHub 上传

创建空仓库 china-travel-companion。点击 Add file → Upload files。
上传本目录中的 app.py、requirements.txt、render.yaml、README.md、backend 和 static。
必须保留 backend 和 static 文件夹结构，不要把整个部署目录作为一层子目录上传。
不要上传原项目的 .env，也不要直接上传 ZIP；GitHub 不会自动解压。

## Render 创建服务

New → Web Service → 连接 GitHub → 选择新仓库。
Language：Python 3
Root Directory：留空
Build Command：pip install -r requirements.txt
Start Command：uvicorn app:app --host 0.0.0.0 --port $PORT
Instance Type：Free
Health Check Path：/api/health

Environment 中添加：
PYTHON_VERSION=3.11.11
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=qwen/qwen3.5-9b
LLM_VISION_MODEL=qwen/qwen3.5-9b
MENU_OCR_MODELS=qwen/qwen3.5-9b,deepseek/deepseek-v4.1-flash
MENU_TRANSLATE_MODEL=qwen/qwen3.5-9b
LLM_API_KEY=OpenRouter 密钥（https://openrouter.ai/settings/keys）
AMAP_KEY=从原项目 backend/.env 复制自己的值

密钥仅填写在 Render Environment 页面，不提交到 GitHub。
也可以使用 New → Blueprint，让 render.yaml 自动设置配置。

## 本地运行

在仓库根目录的 `.env` 中填写 `LLM_API_KEY`（OpenRouter）和 `AMAP_KEY`（该文件已被 .gitignore 忽略）。然后：

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --reload --port 8000
```

打开 http://localhost:8000 。模型可在 `.env` 中换成任意 OpenRouter 模型 ID；改回智谱只需把 `LLM_BASE_URL` 设为 `https://open.bigmodel.cn/api/paas/v4/` 并换回 glm 模型名。

## 部署后确认

等服务状态为 Live，打开 Render 提供的 https://实际服务名.onrender.com。
首页会自动进入产品界面。验证日期查询、AI 对话、菜单翻译和地图。
确认公网功能后即可关电脑。免费服务闲置 15 分钟会休眠，下次访问可能等待约一分钟。
模型和地图 API 费用、额度仍由各服务账户承担。
