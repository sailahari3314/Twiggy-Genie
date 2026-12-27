## Model-powered chat (Local Ollama)

Twiggy Genie supports a locally hosted LLM through Ollama, avoiding the need for a paid external API key.

Tested configuration:
- Runtime: Ollama
- Model: `qwen2.5:1.5b`
- API compatibility: OpenAI-compatible endpoint
- Base URL: `http://127.0.0.1:11434/v1`

Configure the backend environment variables in PowerShell:

```powershell
$env:OPENAI_API_KEY = "ollama"
$env:LLM_BASE_URL = "http://127.0.0.1:11434/v1"
$env:LLM_MODEL = "qwen2.5:1.5b"
```

Start the backend:

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Ensure Ollama is running and the model is available:

```powershell
ollama list
```

The streaming agent is available at `POST /api/agent/chat`. Order placement is deliberately excluded from model tool calls and requires explicit confirmation through the commerce API/UI.