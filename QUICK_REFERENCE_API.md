# Quick Reference: Privacy Filter Anonymization API

## 3-Step Workflow

```python
# Step 1: Anonymize your question
anon = requests.post("http://localhost:9090/v1/anonymize", json={"text": user_input})
request_id = anon.json()["request_id"]
masked_text = anon.json()["masked_text"]

# Step 2: Send masked_text to LLM
llm_response = llm.generate(masked_text)  # LLM never sees real data!

# Step 3: De-anonymize LLM response
result = requests.post("http://localhost:9090/v1/deanonymize", json={
    "text": llm_response,
    "request_id": request_id
})
print(result.json()["text"])  # Actionable with real values restored!
```

## API Endpoints

### POST /v1/anonymize
Mask PII + create mapping for later restoration

**Request:**
```json
{"text": "Deploy to 192.168.1.100 on prod-db-01"}
```

**Response:**
```json
{
  "request_id": "uuid",
  "masked_text": "Deploy to [IP_0] on [HOSTNAME_0]",
  "mapping": {"[IP_0]": "192.168.1.100", "[HOSTNAME_0]": "prod-db-01"},
  "entities": [...]
}
```

### POST /v1/deanonymize
Restore original values using stored mapping

**Request:**
```json
{
  "text": "Configure [HOSTNAME_0] at [IP_0]",
  "request_id": "uuid"
}
```

**Response:**
```json
{
  "text": "Configure prod-db-01 at 192.168.1.100",
  "mapping": {"[IP_0]": "192.168.1.100", "[HOSTNAME_0]": "prod-db-01"}
}
```

### GET /v1/mappings/{request_id}
Retrieve stored mapping for audit

### DELETE /v1/mappings/{request_id}
Clean up mapping after use

### GET /v1/mappings
List all stored mappings (debugging)

## Variable Naming Convention

```
[IP_0], [IP_1], ...           # IP addresses
[CIDR_0], [CIDR_1], ...       # CIDR blocks
[HOSTNAME_0], [HOSTNAME_1]    # Hostnames
[EMAIL_0], [EMAIL_1], ...     # Emails
[PERSON_0], [PERSON_1], ...   # Names
[PHONE_0], [PHONE_1], ...     # Phone numbers
```

## cURL Quick Tests

### Anonymize
```bash
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.100 on prod-db-01"}'
```

### De-anonymize
```bash
curl -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Configure [HOSTNAME_0] at [IP_0]", "request_id": "UUID"}'
```

## Key Points

✅ **Privacy**: LLM never sees real IPs, hostnames, or server names  
✅ **Actionable**: You get advice about your actual infrastructure  
✅ **Simple**: Just 3 API calls, no code required  
✅ **Reversible**: Variables map back to original values  
✅ **Traceable**: Request IDs let you audit what was anonymized  

## Error Codes

- `400 Bad Request`: Missing required fields (text, request_id)
- `404 Not Found`: Mapping expired or request_id doesn't exist
- `200 OK`: Success

## Best Practices

✅ Save request_id immediately after anonymizing  
✅ Send masked_text to LLM (never original text)  
✅ De-anonymize promptly (mappings lost on snap restart)  
✅ Delete mappings after use (cleanup)  
✅ Use audit endpoint for compliance logging  

## See Also

- **Full API Docs**: SNAP_API_REFERENCE.md
- **Integration Guide**: HARNESS_INTEGRATION.md
- **Quick Start**: QUICKSTART.md
- **Implementation Details**: IMPLEMENTATION_SUMMARY.md
