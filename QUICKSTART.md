# Quick Start Guide

Get up and running with the Privacy Filter Inference Snap in minutes!

## 5-Minute Quick Start

### 1. Install Prerequisites
```bash
sudo apt update
sudo apt install snapcraft jq tree curl
curl -LsSf https://hf.co/cli/install.sh | bash
```

### 2. Download Model
```bash
cd privacy-filter-inference-snap
bash download_model.sh
```

### 3. Build Snap
```bash
snapcraft
```
⏱️ Takes ~20-30 minutes depending on internet speed

### 4. Install
```bash
sudo snap install --dangerous privacy-filter_1.0_amd64.snap
sudo snap install --dangerous privacy-filter+*.comp
```

### 5. Connect & Configure
```bash
sudo snap connect privacy-filter:hardware-observe
sudo privacy-filter use-engine --auto
```

### 6. Start Server
```bash
sudo snap start privacy-filter
sleep 5
```

### 7. Test It
```bash
# Check if running
curl http://localhost:9090/v1/models

# Example 1: Detect PII (raw detection)
curl -X POST http://localhost:9090/v1/token-classification \
  -H "Content-Type: application/json" \
  -d '{"text": "My email is john@example.com", "aggregation_strategy": "simple"}'

# Example 2: Anonymize (mask + create mapping)
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.100 on prod-db-01"}'

# Example 3: De-anonymize (restore from mapping)
# Replace REQUEST_ID and TEXT with actual values from Example 2
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Configure [HOSTNAME_0] at [IP_0]", "request_id": "REQUEST_ID"}'
```

Done! 🎉

---

## What It Does

Privacy Filter provides **three usage modes**:

### Mode 1: Detect Only
See what PII is in your text (no masking)
```bash
POST /v1/token-classification
```
Detects **8 types of PII**:
- Person names, Email addresses, Phone numbers
- Home addresses, Account numbers, URLs
- Dates, Secrets (API keys, etc.)

### Mode 2: Anonymize (Mask + Track)
Mask PII with reversible variable names
```bash
POST /v1/anonymize
```
Returns:
- `masked_text`: Safe for LLM ("Deploy to [IP_0]")
- `mapping`: Track original values ([IP_0] = "192.168.1.100")
- `request_id`: ID to retrieve mapping later

### Mode 3: De-anonymize (Restore)
Restore original values in LLM responses
```bash
POST /v1/deanonymize
```
Converts "Configure [HOSTNAME_0]" back to "Configure prod-db-01"

## Usage Examples

### Python: Full Round-Trip (Anonymize → LLM → De-anonymize)
```python
import requests

SNAP = "http://localhost:9090"

# 1. Anonymize your question
user_question = "Deploy to 192.168.1.100 on prod-db-01"
anon = requests.post(f"{SNAP}/v1/anonymize", json={"text": user_question})
masked_text = anon.json()["masked_text"]
request_id = anon.json()["request_id"]
print(f"Masked: {masked_text}")

# 2. Send masked text to LLM (not shown here)
llm_response = "Configure [HOSTNAME_0] at [IP_0] with HA enabled"

# 3. De-anonymize LLM response
restored = requests.post(f"{SNAP}/v1/deanonymize", json={
    "text": llm_response,
    "request_id": request_id
})
print(f"Restored: {restored.json()['text']}")
# Output: "Configure prod-db-01 at 192.168.1.100 with HA enabled"
```

### cURL Examples
```bash
# 1. Anonymize
ANON=$(curl -s -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.1 on host-prod"}')

REQUEST_ID=$(echo $ANON | jq -r '.request_id')
MASKED=$(echo $ANON | jq -r '.masked_text')

echo "Masked: $MASKED"

# 2. De-anonymize (simulate LLM response)
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"Use $MASKED for HA\", \"request_id\": \"$REQUEST_ID\"}"
```

### Check server status
```bash
curl http://localhost:9090/health
curl http://localhost:9090/v1/models
sudo privacy-filter show
```

## Common Tasks

### View Logs
```bash
sudo snap logs privacy-filter -f
```

### Stop Service
```bash
sudo snap stop privacy-filter
```

### Change Port
```bash
sudo privacy-filter set http.port=8080
sudo snap restart privacy-filter
```

### Uninstall
```bash
sudo snap remove privacy-filter --purge
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Server won't connect" | Check logs: `snap logs privacy-filter -f` |
| "Permission denied" | Grant hardware access: `sudo snap connect privacy-filter:hardware-observe` |
| "Model files missing" | Re-download: `huggingface-cli download openai/privacy-filter --local-dir components/privacy-filter-model/model/` |
| "High memory usage" | Reduce batch size or use quantized model variant |

## Next Steps

- 📖 Read [README.md](README.md) for detailed documentation
- 🛠️ See [BUILD.md](BUILD.md) for complete build instructions
- 💻 Check [DEVELOP.md](DEVELOP.md) for development guide
- 🐛 Report issues on GitHub

## Need Help?

```bash
# View snap info
snap info privacy-filter

# Check all connections
snap connections privacy-filter

# View detailed logs
snap logs privacy-filter -n 50

# Check system hardware
lscpu
nvidia-smi  # (if GPU available)
```

---

**Happy detecting!** 🔐✨
