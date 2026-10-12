# 中国旅行搭子 Render 部署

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
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4/
LLM_MODEL=glm-4.5-flash
MENU_OCR_MODELS=glm-4.5v:fast,glm-4.6v-flash:fast,glm-4.1v-thinking-flash
MENU_TRANSLATE_MODEL=glm-4.5-air
LLM_API_KEY=从原项目 backend/.env 复制自己的值
AMAP_KEY=从原项目 backend/.env 复制自己的值

密钥仅填写在 Render Environment 页面，不提交到 GitHub。
也可以使用 New → Blueprint，让 render.yaml 自动设置配置。

## 部署后确认

等服务状态为 Live，打开 Render 提供的 https://实际服务名.onrender.com。
首页会自动进入产品界面。验证日期查询、AI 对话、菜单翻译和地图。
确认公网功能后即可关电脑。免费服务闲置 15 分钟会休眠，下次访问可能等待约一分钟。
模型和地图 API 费用、额度仍由各服务账户承担。
