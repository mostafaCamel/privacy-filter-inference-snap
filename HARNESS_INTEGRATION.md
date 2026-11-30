# Harness Integration Guide

This guide explains how to integrate Privacy Filter with OpenCode, OMP, and other harnesses to build a complete PII detection & de-anonymization pipeline.

## Overview

Privacy Filter serves as a **PII detection & reversible masking middleware** that sits between:
- **Input Harness** (OpenCode, OMP, Web UI) → Accepts user/application text
- **Privacy Filter Snap** → Detects, masks, and de-anonymizes PII
- **LLM Backend** (Local or Remote) → Processes sanitized text
- **Output Harness** → Receives actionable, de-anonymized responses

## Architecture: Complete Round-Trip with De-anonymization

```
┌─────────────────────────────────────────────────────────────┐
│                     Your Harness                             │
│            (OpenCode, OMP, Web UI, etc.)                    │
└──────────┬────────────────────────────────────────┬────────┘
           │                                        │
           │ 1. Raw Question                        │ 5. Actionable Answer
           │    (IPs, Hostnames, etc.)              │    (Real values restored)
           ↓                                        │
┌──────────────────────────────────────────────────┐│
│  Privacy Filter Snap: Anonymize (Step 2)         ││
│  POST /v1/anonymize                              ││
│  ├─ Input: "Deploy to 192.168.1.100, prod-db-01"││
│  ├─ Detect: IP, HOSTNAME entities                ││
│  ├─ Create mapping: {[IP_0]: "192.168.1.100"}    ││
│  ├─ Mask: "Deploy to [IP_0], [HOSTNAME_0]"      ││
│  └─ Output: masked_text, request_id, mapping    ││
└──────────┬───────────────────────────────────────┘│
           │                                        │
           │ 3. Send masked_text                    │
           │    to LLM                              │
           ↓                                        │
     ┌──────────────┐                               │
     │ LLM Backend  │                               │
     │(Local/Remote)│                               │
     └──────────────┘                               │
           │                                        │
           │ 4. LLM Response                        │
           │    "[HOSTNAME_0] at [IP_0]..."         │
           ↓                                        │
┌──────────────────────────────────────────────────┐│
│  Privacy Filter Snap: De-anonymize (Step 4)      ││
│  POST /v1/deanonymize                            ││
│  ├─ Input: "[HOSTNAME_0] at [IP_0]..."           ││
│  ├─ request_id: (from step 2)                    ││
│  ├─ Retrieve mapping                             ││
│  ├─ Replace [IP_0] → 192.168.1.100               ││
│  └─ Output: "prod-db-01 at 192.168.1.100..."    ││
└──────────┬────────────────────────────────────────┘│
           │                                        │
           └────────────────────────────────────────┘
```

## ⭐ New Endpoints (Full Masking + De-anonymization Support)

### Quick Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/v1/anonymize` | POST | Mask PII + create mapping |
| `/v1/deanonymize` | POST | Restore original values |
| `/v1/token-classification` | POST | Detect entities (raw, no masking) |
| `/v1/mappings/{request_id}` | GET | Audit: retrieve stored mapping |
| `/v1/mappings/{request_id}` | DELETE | Cleanup: delete stored mapping |
| `/health` | GET | Health check |

**📖 Full API Reference:** See [SNAP_API_REFERENCE.md](SNAP_API_REFERENCE.md)

---

## 🚀 Quick Start: 3-Step DevOps Workflow

### Your Use Case: Deploy with Privacy

```
You ask:     "Deploy app to 192.168.1.100 (prod-db-01)"
     ↓
Snap masks:  "Deploy app to [IP_0] ([HOSTNAME_0])"
     ↓
LLM thinks:  "Generic IP/hostname, no problem"
     ↓
LLM says:    "Use [HOSTNAME_0] backup at [IP_0]"
     ↓
Snap restores: "Use prod-db-01 backup at 192.168.1.100"
     ↓
You act:     Deploy to prod-db-01 ✅
```

### Step 1: Anonymize User Input

```bash
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Deploy my app to 192.168.1.100 on host prod-db-01. Use SSL on port 5432."
  }'
```

**Response:**
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "masked_text": "Deploy my app to [IP_0] on host [HOSTNAME_0]. Use SSL on port 5432.",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01"
  },
  "entities": [
    {"entity": "IP", "word": "192.168.1.100", "start": 23, "end": 37, "score": 0.98},
    {"entity": "HOSTNAME", "word": "prod-db-01", "start": 48, "end": 58, "score": 0.95}
  ]
}
```

### Step 2: Send Masked Text to LLM

**Save the `request_id` from Step 1!** You'll need it in Step 3.

```python
masked_text = "Deploy my app to [IP_0] on host [HOSTNAME_0]. Use SSL on port 5432."

# Send to your LLM
llm_response = llm_client.generate(masked_text)
# LLM Output: "To deploy on [HOSTNAME_0] at [IP_0]: Use PostgreSQL replication..."
```

### Step 3: De-anonymize LLM Response

```bash
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "To deploy on [HOSTNAME_0] at [IP_0]: Use PostgreSQL replication with write-ahead logging enabled.",
    "request_id": "550e8400-e29b-41d4-a716-446655440000"
  }'
```

**Response:**
```json
{
  "text": "To deploy on prod-db-01 at 192.168.1.100: Use PostgreSQL replication with write-ahead logging enabled.",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01"
  },
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

✅ **Now you have actionable advice about your actual servers!**

---

## Python Client Example (Full Round-Trip)

Here's a complete, production-ready Python client:

```python
import requests
import json
from typing import Tuple, Dict

class PrivacyFilterHarness:
    """Complete harness integration with masking + de-anonymization"""
    
    def __init__(self, snap_host="localhost", snap_port=9090, llm_client=None):
        self.snap_base_url = f"http://{snap_host}:{snap_port}"
        self.llm_client = llm_client  # Your LLM client
    
    def process_user_query(self, user_question: str) -> Tuple[str, str]:
        """
        Complete workflow: Anonymize → LLM → De-anonymize
        
        Args:
            user_question: Raw question with IPs, hostnames, etc.
        
        Returns:
            (final_response, request_id) for audit
        """
        # Step 1: Anonymize
        print(f"\n[1/3] Anonymizing: {user_question}")
        anon_response = self._anonymize(user_question)
        masked_text = anon_response["masked_text"]
        request_id = anon_response["request_id"]
        mapping = anon_response["mapping"]
        
        print(f"      Masked: {masked_text}")
        print(f"      Mapping: {mapping}")
        print(f"      Request ID: {request_id}")
        
        # Step 2: Send to LLM
        print(f"\n[2/3] Sending to LLM...")
        llm_response = self.llm_client.generate(masked_text)
        print(f"      LLM Response: {llm_response}")
        
        # Step 3: De-anonymize
        print(f"\n[3/3] De-anonymizing...")
        final_response = self._deanonymize(llm_response, request_id)
        print(f"      Final Response: {final_response}")
        
        return final_response, request_id
    
    def _anonymize(self, text: str) -> Dict:
        """Call /v1/anonymize endpoint"""
        response = requests.post(
            f"{self.snap_base_url}/v1/anonymize",
            json={"text": text, "aggregation_strategy": "simple"}
        )
        response.raise_for_status()
        return response.json()
    
    def _deanonymize(self, text: str, request_id: str) -> str:
        """Call /v1/deanonymize endpoint"""
        response = requests.post(
            f"{self.snap_base_url}/v1/deanonymize",
            json={"text": text, "request_id": request_id}
        )
        response.raise_for_status()
        return response.json()["text"]
    
    def get_audit_log(self, request_id: str) -> Dict:
        """Retrieve mapping for audit purposes"""
        response = requests.get(
            f"{self.snap_base_url}/v1/mappings/{request_id}"
        )
        response.raise_for_status()
        return response.json()

# Usage Example
if __name__ == "__main__":
    harness = PrivacyFilterHarness(llm_client=your_llm_client)
    
    user_input = "Deploy app to 10.0.0.1 on prod-db-01 with backup to 10.0.0.2 on prod-db-02"
    
    final_answer, request_id = harness.process_user_query(user_input)
    
    # Save audit log
    audit = harness.get_audit_log(request_id)
    print(f"\nAudit Log:\n{json.dumps(audit, indent=2)}")
```

---

## Bash/cURL Workflow (For Testing)

```bash
#!/bin/bash

# Configuration
SNAP_URL="http://localhost:9090"
LLM_URL="http://your-llm:8000"

# Step 1: Anonymize
echo "=== Step 1: Anonymizing ==="
ANON_RESPONSE=$(curl -s -X POST "$SNAP_URL/v1/anonymize" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Configure 192.168.1.1 (router-01) and 10.0.0.1 (switch-01) with VLAN 100"
  }')

REQUEST_ID=$(echo "$ANON_RESPONSE" | jq -r '.request_id')
MASKED_TEXT=$(echo "$ANON_RESPONSE" | jq -r '.masked_text')

echo "Request ID: $REQUEST_ID"
echo "Masked Text: $MASKED_TEXT"

# Step 2: Send to LLM
echo -e "\n=== Step 2: Sending to LLM ==="
LLM_RESPONSE=$(curl -s -X POST "$LLM_URL/chat/completions" \
  -H "Content-Type: application/json" \
  -d "{\"prompt\": \"$MASKED_TEXT\"}" | jq -r '.response')

echo "LLM Response: $LLM_RESPONSE"

# Step 3: De-anonymize
echo -e "\n=== Step 3: De-anonymizing ==="
FINAL_RESPONSE=$(curl -s -X POST "$SNAP_URL/v1/deanonymize" \
  -H "Content-Type: application/json" \
  -d "{
    \"text\": \"$LLM_RESPONSE\",
    \"request_id\": \"$REQUEST_ID\"
  }")

echo "Final Response:"
echo "$FINAL_RESPONSE" | jq '.text'
```

---

### Environment Variables

Set these in your harness configuration to control Privacy Filter behavior:

```bash
# Privacy Filter connection
PRIVACY_FILTER_HOST=localhost
PRIVACY_FILTER_PORT=9090
PRIVACY_FILTER_ENABLED=true

# PII masking strategy
PRIVACY_FILTER_AGGREGATION=simple    # or "first", "simple", "average"
PRIVACY_FILTER_MIN_CONFIDENCE=0.9    # Minimum detection confidence (0.0-1.0)

# Operational modes
PRIVACY_FILTER_MODE=mask_all         # mask_all, detect_only, bypass
PRIVACY_FILTER_CATEGORIES=private_email,private_person,private_phone

# Logging
PRIVACY_FILTER_DEBUG=false
PRIVACY_FILTER_LOG_DETECTIONS=false

# Caching (optional)
PRIVACY_FILTER_CACHE_RESULTS=false
PRIVACY_FILTER_CACHE_TTL=3600
```

### Snap Options

Configure via snap options:

```bash
# Set via snap set command
sudo privacy-filter set http.port=9090
sudo privacy-filter set engine=generic-cpu

# View current config
sudo privacy-filter show

# Reset to defaults
sudo privacy-filter reset-config
```

## OpenCode Integration

### Setup

1. **Ensure Privacy Filter is running:**
```bash
sudo snap start privacy-filter
```

2. **Configure OpenCode to use Privacy Filter:**

Add to your OpenCode configuration file (e.g., `config.yaml`):

```yaml
privacy_filter:
  enabled: true
  endpoint: "http://localhost:9090"
  v1_path: "/v1/token-classification"
  
llm:
  type: "openai"  # or your preferred LLM
  endpoint: "http://localhost:8000"  # Your LLM endpoint
```

3. **Create a Privacy Filter Wrapper:**

```python
# privacy_filter_client.py
import requests
from typing import Dict, List, Any

class PrivacyFilterClient:
    def __init__(self, host="localhost", port=9090):
        self.base_url = f"http://{host}:{port}"
    
    def detect_pii(self, text: str) -> List[Dict[str, Any]]:
        """Detect PII entities in text"""
        response = requests.post(
            f"{self.base_url}/v1/token-classification",
            json={
                "text": text,
                "aggregation_strategy": "simple"
            }
        )
        return response.json()
    
    def mask_pii(self, text: str, 
                 replacement: str = "[REDACTED]") -> str:
        """Mask PII entities in text"""
        entities = self.detect_pii(text)
        result = text
        
        # Sort by position (reverse) to maintain indices
        for entity in sorted(entities, 
                            key=lambda x: x.get('start', 0), 
                            reverse=True):
            start = entity.get('start', 0)
            end = entity.get('end', 0)
            result = result[:start] + replacement + result[end:]
        
        return result
    
    def sanitize_for_llm(self, text: str) -> str:
        """Prepare text for LLM processing"""
        return self.mask_pii(text)

# Usage in OpenCode
pf_client = PrivacyFilterClient()

def handle_user_input(user_text):
    # Sanitize input
    safe_text = pf_client.sanitize_for_llm(user_text)
    
    # Send to LLM
    llm_response = llm.generate(safe_text)
    
    # Optional: Check LLM output for PII
    safe_output = pf_client.sanitize_for_llm(llm_response)
    
    return safe_output
```

## OMP (OpenClaw/Similar) Integration

### Setup

1. **Register Privacy Filter as an external tool:**

```yaml
# In your OMP tools configuration
tools:
  privacy_filter:
    type: "http_service"
    name: "Privacy Filter PII Detector"
    endpoint: "http://localhost:9090"
    capabilities:
      - "token_classification"
      - "pii_detection"
    description: "Detects and masks PII in text"
```

2. **Pipeline Configuration:**

```yaml
pipelines:
  safe_llm_processing:
    stages:
      - name: "sanitize_input"
        tool: "privacy_filter"
        operation: "mask_pii"
        config:
          min_confidence: 0.95
      
      - name: "process_with_llm"
        tool: "llm"
        config:
          engine: "local_model"
      
      - name: "sanitize_output"
        tool: "privacy_filter"
        operation: "mask_pii"
        config:
          categories: ["private_email", "private_phone", "account_number"]
```

## Multi-LLM Setup: Local Privacy Filter + Remote LLM

For compliance and privacy, use Privacy Filter locally to mask sensitive data before sending to a remote LLM:

```python
class SecureMultiLLMClient:
    def __init__(self):
        self.pf = PrivacyFilterClient(host="localhost", port=9090)
        self.local_llm = LocalLLMClient(endpoint="http://localhost:8000")
        self.remote_llm = RemoteLLMClient(api_key=os.getenv("OPENAI_API_KEY"))
    
    def process_securely(self, text: str, use_remote: bool = False):
        """
        Process text with PII masking:
        1. Detect PII locally
        2. Mask PII before sending to LLM
        3. Process with LLM (local or remote)
        """
        # Step 1: Detect entities (don't send to external service)
        entities = self.pf.detect_pii(text)
        
        # Step 2: Mask sensitive data
        safe_text = self.pf.mask_pii(text)
        
        # Step 3: Process safely
        if use_remote:
            result = self.remote_llm.generate(safe_text)
        else:
            result = self.local_llm.generate(safe_text)
        
        return {
            "original_pii_detected": entities,
            "result": result,
            "safe_processing": True
        }
```

## OpenShell / CLI Integration

### Direct Usage

```bash
#!/bin/bash
# privacy-safe-query.sh - Use Privacy Filter before sending to LLM

QUERY="$1"
PRIVACY_FILTER_URL="http://localhost:9090/v1/token-classification"
LLM_URL="http://localhost:8000/v1/completions"

# Step 1: Detect PII
echo "Analyzing for PII..."
pii_response=$(curl -s -X POST "$PRIVACY_FILTER_URL" \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$QUERY\", \"aggregation_strategy\": \"simple\"}")

# Step 2: Extract detected entities
echo "Detected entities: $pii_response"

# Step 3: Mask sensitive data in query
masked_query=$(echo "$QUERY" | sed 's/\[email protected][^ ]*/[EMAIL_REDACTED]/g')

# Step 4: Send to LLM
echo "Processing with LLM..."
result=$(curl -s -X POST "$LLM_URL" \
  -H "Content-Type: application/json" \
  -d "{\"prompt\": \"$masked_query\"}")

echo "$result"
```

### Snap Wrapper Script

```bash
#!/bin/bash
# /snap/bin/privacy-safe-llm - Wrapper for safe LLM queries

# This script is installed by the snap to provide a convenient CLI interface

QUERY="${1:-}"
LLM_ENDPOINT="${LLM_ENDPOINT:-http://localhost:8000}"
PRIVACY_FILTER_PORT=$(sudo privacy-filter get http.port 2>/dev/null || echo "9090")

if [ -z "$QUERY" ]; then
  echo "Usage: privacy-safe-llm \"Your query here\""
  exit 1
fi

# Detect and mask PII
MASKED=$(curl -s -X POST "http://localhost:$PRIVACY_FILTER_PORT/v1/token-classification" \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$QUERY\", \"aggregation_strategy\": \"simple\"}" | \
  jq -r 'map(.word) | join(" ")')

# Send to LLM
curl -s -X POST "$LLM_ENDPOINT/v1/completions" \
  -H "Content-Type: application/json" \
  -d "{\"prompt\": \"$MASKED\"}"
```

## Engine Selection & Performance Tuning

### Default CPU Engine

The snap defaults to `generic-cpu` for maximum compatibility:

```bash
# View current engine
sudo privacy-filter show-engine

# Output: generic-cpu
```

### Switch to GPU (if available)

```bash
# Check available engines
sudo privacy-filter list-engines

# Switch engine (requires nvidia GPU)
sudo privacy-filter use-engine nvidia-gpu

# Restart service
sudo snap restart privacy-filter
```

### Environment Variable Control

```bash
# Override engine selection via environment
export PRIVACY_FILTER_ENGINE=generic-cpu

# Or set in snap environment
sudo privacy-filter set-env PRIVACY_FILTER_ENGINE=generic-cpu

# Disable auto-engine-selection on install
export SKIP_AUTO_ENGINE_SELECTION=1
```

## Performance Optimization

### For CPU Processing

```bash
# Optimal settings for CPU
sudo privacy-filter set http.port=9090
sudo privacy-filter set engine=generic-cpu
sudo privacy-filter set batch_size=1
sudo privacy-filter set num_workers=1
```

### For GPU Processing

```bash
# Optimal settings for GPU
sudo privacy-filter use-engine nvidia-gpu
sudo privacy-filter set batch_size=32
sudo privacy-filter set num_workers=4
```

### Caching & Performance

```python
# Client-side caching for repeated texts
from functools import lru_cache

class CachedPrivacyFilter:
    def __init__(self):
        self.client = PrivacyFilterClient()
    
    @lru_cache(maxsize=1000)
    def detect_pii_cached(self, text: str):
        """Cache PII detection results"""
        return tuple(self.client.detect_pii(text))
    
    def mask_pii_cached(self, text: str):
        """Use cached results for faster masking"""
        entities = self.detect_pii_cached(text)
        return self.mask_pii_from_entities(text, entities)
```

## Monitoring & Logging

### Enable Debug Logging

```bash
# View real-time logs
sudo snap logs privacy-filter -f

# Enable detailed logging
export PRIVACY_FILTER_DEBUG=true
sudo snap restart privacy-filter

# View system logs
journalctl -u snap.privacy-filter.server -f
```

### Health Check

```bash
# Health endpoint
curl http://localhost:9090/health

# Response: {"status": "ok", "model": "openai/privacy-filter"}
```

### Metrics Collection

```python
# Monitor Privacy Filter performance
import time
import requests

class PrivacyFilterMonitor:
    def __init__(self, endpoint="http://localhost:9090"):
        self.endpoint = endpoint
    
    def measure_latency(self, text: str) -> float:
        """Measure detection latency"""
        start = time.time()
        requests.post(
            f"{self.endpoint}/v1/token-classification",
            json={"text": text}
        )
        return time.time() - start
    
    def get_metrics(self):
        """Get current metrics"""
        # This endpoint would be implemented in the server
        return requests.get(f"{self.endpoint}/metrics").json()
```

## Security Considerations

### For Harness Integration

1. **Network Isolation**: Run Privacy Filter on localhost, not exposed to network
2. **Data Flow**: Ensure PII detection happens before remote API calls
3. **Caching**: Be careful with caching PII detection results
4. **Logging**: Disable logging of detected PII for compliance

### Configuration for Compliance

```bash
# Disable logging of detections (HIPAA, GDPR compliance)
sudo privacy-filter set log_detections=false

# Enable encryption for cached results (if caching)
sudo privacy-filter set encrypt_cache=true

# Set data retention (delete old cache entries)
sudo privacy-filter set cache_retention_days=7
```

## Example: Complete Integration

```python
# complete_integration_example.py
import os
from privacy_filter_client import PrivacyFilterClient, SecureMultiLLMClient

class ComplianceAwareHarness:
    """Example harness with Privacy Filter integration"""
    
    def __init__(self):
        self.pf = PrivacyFilterClient()
        self.llm_client = SecureMultiLLMClient()
        self.audit_log = []
    
    def process_user_request(self, user_id: str, request: str) -> str:
        """
        Process request with PII detection and masking
        Audit trail included for compliance
        """
        # Detect PII
        pii_entities = self.pf.detect_pii(request)
        
        # Log detection (without storing actual PII)
        self.audit_log.append({
            "user_id": user_id,
            "timestamp": datetime.now(),
            "pii_categories_detected": [e['entity_group'] for e in pii_entities],
            "entities_count": len(pii_entities),
            "confidence_scores": [e['score'] for e in pii_entities]
        })
        
        # Mask sensitive data
        safe_request = self.pf.mask_pii(request)
        
        # Process with LLM
        response = self.llm_client.process_securely(safe_request, use_remote=False)
        
        return response['result']
```

## Troubleshooting Integration

### Privacy Filter Not Connected

```bash
# Check if service is running
sudo snap services privacy-filter

# Check port availability
sudo netstat -tlnp | grep 9090

# Test connectivity
curl http://localhost:9090/health
```

### High Latency with Harness

```bash
# Monitor latency
for i in {1..5}; do
  curl -w "Time: %{time_total}s\n" -X POST http://localhost:9090/v1/token-classification \
    -H "Content-Type: application/json" \
    -d '{"text": "Test sample text"}'
done

# If high, consider:
# - Switching to GPU engine
# - Reducing batch size
# - Enabling caching
```

### Model Not Loading

```bash
# Verify model files
ls -lh components/privacy-filter-model/model/

# Check logs
sudo snap logs privacy-filter -n 50

# Restart service
sudo snap restart privacy-filter
```

## References

- [Privacy Filter Documentation](README.md)
- [OpenCode Documentation](https://github.com/openai/privacy-filter)
- [OMP Integration Guide](BUILD.md)
- [Architecture Overview](ARCHITECTURE.md)

---

**Ready to integrate?** Start with the Python client example above! 🚀
