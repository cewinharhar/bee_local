# Phone LLM Server

Run a local LLM on your phone to use as a provider for Bee Service.

## Android (Termux)

### 1. Install Termux

Download from [F-Droid](https://f-droid.org/packages/com.termux/) (recommended) or Play Store.

### 2. Setup Python

```bash
pkg update && pkg upgrade
pkg install python
pip install fastapi uvicorn
```

### 3. Install LLM Backend

Choose one of:

**Option A: llama-cpp-python (recommended)**
```bash
pkg install clang cmake
pip install llama-cpp-python

# Download a small model (e.g., TinyLlama)
wget https://huggingface.co/TheBloke/TinyLlama-1.1B-Chat-v1.0-GGUF/resolve/main/tinyllama-1.1b-chat-v1.0.Q4_K_M.gguf
```

**Option B: MLC LLM**
```bash
pip install mlc-llm-nightly
# Follow MLC LLM setup for Android
```

### 4. Run Server

```bash
python server.py
```

### 5. Find Your IP

```bash
ifconfig wlan0 | grep "inet "
```

### 6. Register with Bee Service

```bash
curl -X POST http://YOUR_MAC_IP:8000/api/v1/llm/providers \
  -H "Content-Type: application/json" \
  -d '{
    "type": "remote",
    "name": "android-phone",
    "base_url": "http://YOUR_PHONE_IP:8080",
    "set_active": true
  }'
```

## iOS

### Option 1: MLC Chat App

1. Install [MLC Chat](https://apps.apple.com/app/mlc-chat/id6448482937) from App Store
2. Download a model in the app
3. Enable "Server Mode" in settings
4. Register with Bee Service using the exposed URL

### Option 2: a]Shell + Python

1. Install a Python environment app (a]Shell, Pyto, etc.)
2. Install dependencies: `pip install fastapi uvicorn`
3. Run `server.py`

## Customizing the Server

Edit `server.py` to use your preferred LLM backend:

```python
# Example with llama-cpp-python
from llama_cpp import Llama

class LocalLLM:
    def __init__(self, model_path: str):
        self.model = Llama(model_path=model_path, n_ctx=2048)

    def generate(self, prompt: str, temperature: float = 0.7, max_tokens: int = 512) -> str:
        response = self.model(prompt, temperature=temperature, max_tokens=max_tokens)
        return response["choices"][0]["text"]
```

## Model Recommendations

For phones, use small quantized models:

| Model | Size | Quality | Speed |
|-------|------|---------|-------|
| TinyLlama 1.1B Q4 | ~600MB | Basic | Fast |
| Phi-2 Q4 | ~1.5GB | Good | Medium |
| Llama 3.2 1B Q4 | ~700MB | Good | Fast |
| Mistral 7B Q2 | ~2.5GB | Great | Slow |

## Troubleshooting

### "Connection refused" from Bee Service

- Check phone and Mac are on same WiFi
- Check firewall/security apps aren't blocking port 8080
- Try `curl http://PHONE_IP:8080/health` from Mac

### Out of memory

- Use a smaller model (Q2 quantization)
- Reduce context length in model config
- Close other apps

### Slow generation

- Use Q4 or Q2 quantized models
- Reduce max_tokens
- Enable GPU acceleration if available
