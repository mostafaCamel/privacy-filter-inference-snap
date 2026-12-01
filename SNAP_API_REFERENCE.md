# Privacy Filter Snap API Reference

The privacy-filter snap provides four main API endpoints for PII detection, anonymization, and de-anonymization.

## Base URL

```
http://localhost:9090
```

## Endpoints

### 1. Detect Entities (Original Endpoint)

**Endpoint:** `POST /v1/token-classification`

Detects PII entities without masking. Returns raw entity detections.

**Request:**
```json
{
  "text": "Deploy to 192.168.1.100, prod-db-01",
  "aggregation_strategy": "simple"
}
```

**Response:**
```json
[
  {
    "entity": "IP",
    "word": "192.168.1.100",
    "start": 10,
    "end": 24,
    "score": 0.95
  },
  {
    "entity": "HOSTNAME",
    "word": "prod-db-01",
    "start": 26,
    "end": 36,
    "score": 0.92
  }
]
```

**Use When:**
- You just want to detect where PII is
- You'll implement your own masking logic
- You only need entity locations and confidence scores

---

### 2. Anonymize (Mask + Create Mapping) ⭐ **NEW**

**Endpoint:** `POST /v1/anonymize`

Masks PII entities with reversible variable names and creates a mapping dictionary.

**Request:**
```json
{
  "text": "Deploy to 192.168.1.100, prod-db-01",
  "aggregation_strategy": "simple"
}
```

**Response:**
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "masked_text": "Deploy to [IP_0], [HOSTNAME_0]",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01"
  },
  "entities": [
    {
      "entity": "IP",
      "word": "192.168.1.100",
      "start": 10,
      "end": 24,
      "score": 0.95
    },
    {
      "entity": "HOSTNAME",
      "word": "prod-db-01",
      "start": 26,
      "end": 36,
      "score": 0.92
    }
  ]
}
```

**Key Points:**
- Returns `request_id`: Save this to retrieve the mapping later
- Returns `masked_text`: Send this to your LLM
- Returns `mapping`: Shows the variable-to-value translations
- Returns `entities`: Same entity detections as token-classification

**Use When:**
- ✅ You want to protect PII before sending to LLM
- ✅ You plan to de-anonymize responses later
- ✅ You need actionable results (e.g., DevOps advice about specific servers)

---

### 3. De-anonymize (Restore Original Values) ⭐ **NEW**

**Endpoint:** `POST /v1/deanonymize`

Replaces masked variable names with original values using stored mapping.

**Request:**
```json
{
  "text": "Configure [HOSTNAME_0] at [IP_0] with autoscaling enabled",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**Response:**
```json
{
  "text": "Configure prod-db-01 at 192.168.1.100 with autoscaling enabled",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01"
  },
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**Key Points:**
- Takes the same `request_id` from the anonymize response
- Replaces all `[VARIABLE_N]` with original values
- Returns the actionable response ready for the user

**Error Cases:**
- `404 Not Found`: If `request_id` doesn't exist or has expired
- `400 Bad Request`: If `text` or `request_id` missing

**Use When:**
- ✅ LLM has responded with masked variables
- ✅ You need to restore original IPs/hostnames for actionable advice
- ✅ You want to log what was de-anonymized

---

### 4. Get Stored Mapping (For Audit)

**Endpoint:** `GET /v1/mappings/{request_id}`

Retrieves the mapping for a given request_id (useful for audit/debugging).

**Response:**
```json
{
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01"
  }
}
```

---

### 5. Delete Stored Mapping (For Cleanup)

**Endpoint:** `DELETE /v1/mappings/{request_id}`

Explicitly delete a mapping after de-anonymization (optional cleanup).

**Response:**
```json
{
  "status": "deleted",
  "request_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

---

### 6. List All Stored Mappings (For Debugging)

**Endpoint:** `GET /v1/mappings`

Lists all currently stored mappings.

**Response:**
```json
{
  "count": 3,
  "request_ids": [
    "550e8400-e29b-41d4-a716-446655440000",
    "660e8400-e29b-41d4-a716-446655440001",
    "770e8400-e29b-41d4-a716-446655440002"
  ]
}
```

---

### 7. Health Check

**Endpoint:** `GET /health`

**Response:**
```json
{
  "status": "ok",
  "model": "openai/privacy-filter"
}
```

---

### 8. List Available Models

**Endpoint:** `GET /v1/models`

**Response:**
```json
{
  "object": "list",
  "data": [
    {"id": "openai/privacy-filter", "object": "model"}
  ]
}
```

---

## Complete Example: DevOps Workflow

### Step 1: Send Question to Snap (Anonymize)

```bash
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "I need to deploy app to 192.168.1.100 (prod-db-01) and 10.0.0.50 (prod-app-02). What are the best practices?"
  }'
```

**Response:**
```json
{
  "request_id": "abc123def456",
  "masked_text": "I need to deploy app to [IP_0] ([HOSTNAME_0]) and [IP_1] ([HOSTNAME_1]). What are the best practices?",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01",
    "[IP_1]": "10.0.0.50",
    "[HOSTNAME_1]": "prod-app-02"
  }
}
```

### Step 2: Send Masked Text to LLM

Your harness sends `masked_text` to the LLM:

```
Input to LLM:
"I need to deploy app to [IP_0] ([HOSTNAME_0]) and [IP_1] ([HOSTNAME_1]). What are the best practices?"
```

### Step 3: LLM Responds

```
LLM Output:
"For [HOSTNAME_0] at [IP_0]: Use PostgreSQL replication. For [HOSTNAME_1] at [IP_1]: Use Kubernetes StatefulSet. Configure secrets on [IP_0] and [IP_1]."
```

### Step 4: De-anonymize LLM Response

```bash
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "For [HOSTNAME_0] at [IP_0]: Use PostgreSQL replication. For [HOSTNAME_1] at [IP_1]: Use Kubernetes StatefulSet. Configure secrets on [IP_0] and [IP_1].",
    "request_id": "abc123def456"
  }'
```

**Response:**
```json
{
  "text": "For prod-db-01 at 192.168.1.100: Use PostgreSQL replication. For prod-app-02 at 10.0.0.50: Use Kubernetes StatefulSet. Configure secrets on 192.168.1.100 and 10.0.0.50.",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01",
    "[IP_1]": "10.0.0.50",
    "[HOSTNAME_1]": "prod-app-02"
  }
}
```

### Step 5: Display to User

```
LLM says:
"For prod-db-01 at 192.168.1.100: Use PostgreSQL replication. For prod-app-02 at 10.0.0.50: Use Kubernetes StatefulSet. Configure secrets on 192.168.1.100 and 10.0.0.50."
```

✅ **Now you have actionable advice about your actual servers!**

---

## Implementation Notes

### Entity Type Names

The snap generates variable names based on detected entity types:

| Entity Type | Variable Format | Example |
|------------|-----------------|---------|
| IP Address | `[IP_N]` | `[IP_0]`, `[IP_1]` |
| CIDR | `[CIDR_N]` | `[CIDR_0]` |
| Hostname | `[HOSTNAME_N]` | `[HOSTNAME_0]` |
| Email | `[EMAIL_N]` | `[EMAIL_0]` |
| Person | `[PERSON_N]` | `[PERSON_0]` |
| Phone | `[PHONE_N]` | `[PHONE_0]` |

The `_N` counter increments for each occurrence of that entity type (N = 0, 1, 2, ...).

### Request ID Lifetime

- Request IDs are stored in the snap's memory
- If the snap restarts, all mappings are lost
- **Important:** Do not rely on mappings lasting hours; complete the cycle (anonymize → LLM → deanonymize) quickly
- Future versions may add persistent storage (Redis, file-based)

### Aggregation Strategies

The `aggregation_strategy` parameter accepts:
- `"simple"` (default): One token per entity
- `"first"`: First token wins
- `"average"`: Average score
- `"max"`: Maximum score

Most use cases should use `"simple"`.

---

## Error Responses

### 400 Bad Request

```json
{
  "detail": "text field is required"
}
```

**Occurs when:**
- Required fields missing (`text`, `request_id`)
- Invalid JSON format

### 404 Not Found

```json
{
  "detail": "Mapping not found for request_id: abc123. Mapping may have expired."
}
```

**Occurs when:**
- `request_id` doesn't exist
- Mapping was deleted or expired
- Snap was restarted

---

## Best Practices

### ✅ DO:

1. **Store `request_id` immediately** after anonymizing
   ```python
   response = requests.post("http://localhost:9090/v1/anonymize", ...)
   request_id = response["request_id"]  # Save this!
   ```

2. **Use masked_text with LLM** (never send original)
   ```python
   masked = response["masked_text"]
   llm_response = llm_client.generate(masked)
   ```

3. **De-anonymize promptly** (before mappings expire)
   ```python
   final = requests.post("http://localhost:9090/v1/deanonymize", {
       "text": llm_response,
       "request_id": request_id
   })
   ```

4. **Log de-anonymized responses** for audit trails

### ❌ DON'T:

1. **Don't send original text to LLM** (defeats the purpose)
2. **Don't reuse request_ids** across different questions
3. **Don't store request_ids long-term** (snap may restart)
4. **Don't expose request_ids to end users** (they don't need them)

---

## Testing Endpoints

### Test with curl:

```bash
# 1. Anonymize
REQUEST_ID=$(curl -s -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text":"My IP is 192.168.1.1"}' | jq -r '.request_id')

echo "Request ID: $REQUEST_ID"

# 2. De-anonymize
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d "{\"text\":\"Your IP [IP_0] is registered\", \"request_id\":\"$REQUEST_ID\"}"
```

### Test with Python:

```python
import requests

snap_url = "http://localhost:9090"

# Anonymize
anon_resp = requests.post(f"{snap_url}/v1/anonymize", json={
    "text": "Connect to 10.0.0.1 on host-01"
})
request_id = anon_resp.json()["request_id"]
masked = anon_resp.json()["masked_text"]

print(f"Masked: {masked}")
print(f"Request ID: {request_id}")

# De-anonymize
deanon_resp = requests.post(f"{snap_url}/v1/deanonymize", json={
    "text": f"Use SSH to reach {masked}",
    "request_id": request_id
})
print(f"Restored: {deanon_resp.json()['text']}")
```

---

## Snap Configuration Options

Privacy Filter can be configured via snap options for persistent behavior without code changes.

### View Current Configuration

```bash
# View all snap options
snap get privacy-filter

# View specific LLM configuration
snap get privacy-filter llm-endpoint llm-api-key llm-model
```

### Network Entity Detection (Optional)

By default, Privacy Filter detects standard PII (email, phone, credit card, SSN). Enable network entity detection:

```bash
# Enable network entity detection
snap set privacy-filter detect-networks=true

# Enable specific network entity types
snap set privacy-filter ipv4-enabled=true
snap set privacy-filter ipv6-enabled=true
snap set privacy-filter cidr-enabled=true
snap set privacy-filter hostname-enabled=true
snap set privacy-filter mac-address-enabled=true

# Restart server to apply
snap restart privacy-filter.server
```

**What gets masked:**
- IPv4: `192.168.1.50` → `[IP_0]`
- IPv6: `2001:db8::1` → `[IP_1]`
- CIDR: `10.0.0.0/8` → `[CIDR_0]`
- Hostnames: `db.prod.internal` → `[HOSTNAME_0]`
- MAC: `aa:bb:cc:dd:ee:ff` → `[MAC_0]`

### LLM Configuration (Optional Pre-configuration)

Pre-configure LLM credentials for use with `/v1/query` endpoint:

```bash
# Set LLM endpoint
snap set privacy-filter llm-endpoint="https://api.anthropic.com/v1/messages"

# Set LLM API key (stored securely in snap)
snap set privacy-filter llm-api-key="sk-ant-your-actual-key"

# Set LLM model (optional, defaults to claude-3-sonnet-20240229)
snap set privacy-filter llm-model="claude-3-sonnet-20240229"

# ⚠️ IMPORTANT: Restart server to apply changes
snap restart privacy-filter.server
```

**How it works:**
- When `/v1/query` is called without `llm_config`, it uses these pre-configured values
- If `/v1/query` request includes `llm_config`, the request values override snap config
- This allows optional pre-configuration while maintaining flexibility
- **Changes take effect only after restart** (the configure hook will remind you)

**Security note:**
- API keys are stored in snap options (confined by snap security model)
- For multi-user systems, consider using per-request `llm_config` instead

### Verify Configuration

```bash
# Check if LLM is pre-configured
curl http://localhost:9090/v1/config | jq '.llm_configuration'

# Expected output if configured:
# {
#   "configured": true,
#   "endpoint": "https://api.anthropic.com...",
#   "model": "claude-3-sonnet-20240229"
# }
```

### Engine Selection

```bash
# View available engines
snap get privacy-filter engine

# Set engine (default is cpu)
snap set privacy-filter engine="cpu"

# Restart to apply
snap restart privacy-filter.server
```

---

## See Also

- [HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md) - How to integrate with harnesses
- [DEANONYMIZATION_AND_REMAPPING.md](DEANONYMIZATION_AND_REMAPPING.md) - Design principles
- [QUICKSTART.md](QUICKSTART.md) - Quick start guide
- [INTEGRATION_GUIDE.md](INTEGRATION_GUIDE.md) - OpenCode integration with snap options
