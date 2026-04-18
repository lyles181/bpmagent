# Byte PM Agent

字节面试版研发协同 Agent，目录已经拆成简洁的前后端：

- `backend`: FastAPI + SQLModel + AgentScope
- `frontend`: Vue 3 + Vite + Element Plus

## Backend

```powershell
cd D:\agent\BytePMAgent\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
Copy-Item .env.example .env
python .\data\generate_eval_dataset.py
uvicorn app.main:app --reload
```

如果暂时没有千问或豆包的 API Key，把 `.env` 里的 `AGENT_MOCK_MODE=true` 打开，就可以先跑通本地流程和测试。

## Frontend

```powershell
cd D:\agent\BytePMAgent\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

默认主模型是千问，备选是豆包；可以在前端右上角“模型设置”里切换。
