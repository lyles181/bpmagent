# Byte PM Agent Backend

FastAPI + SQLModel + AgentScope backend for the interview-friendly project manager agent.

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .[dev]
Copy-Item .env.example .env
# Put real API keys and Feishu credentials in .env.local
uvicorn app.main:app --reload
```

Set `AGENT_MOCK_MODE=true` in `.env` if you want deterministic local runs without model keys.
Keep `.env` safe for source control and place real secrets in `.env.local`, which overrides `.env` at runtime.
