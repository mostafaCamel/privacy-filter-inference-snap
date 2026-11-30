# Privacy Filter Snap: Anonymization + De-anonymization Implementation

## ✅ What's New

The privacy-filter snap now supports **complete round-trip privacy workflows** with reversible masking and de-anonymization.

### New Endpoints Added

1. **`POST /v1/anonymize`** - Mask PII + create mapping
   - Input: Raw text with IPs, hostnames, PII
   - Output: Masked text + `request_id` + mapping dictionary
   - Use: Before sending to LLM

2. **`POST /v1/deanonymize`** - Restore original values
   - Input: LLM response with masked variables + `request_id`
   - Output: Original values restored
   - Use: After LLM response

3. **`POST /v1/token-classification`** (unchanged)
   - Original endpoint for raw entity detection only

4. **Supporting endpoints:**
   - `GET /v1/mappings/{request_id}` - Audit retrieved mappings
   - `DELETE /v1/mappings/{request_id}` - Clean up mappings
   - `GET /v1/mappings` - List all stored mappings

---

## 🎯 For Your DevOps Use Case

### The Complete Workflow

```
Your Question:
"Deploy to 192.168.1.100 (prod-db-01) with backup at 10.0.0.50 (prod-db-02)"
      ↓
Snap /v1/anonymize:
{
  "request_id": "abc123",
  "masked_text": "Deploy to [IP_0] ([HOSTNAME_0]) with backup at [IP_1] ([HOSTNAME_1])",
  "mapping": {
    "[IP_0]": "192.168.1.100",
    "[HOSTNAME_0]": "prod-db-01",
    "[IP_1]": "10.0.0.50",
    "[HOSTNAME_1]": "prod-db-02"
  }
}
      ↓
You send masked_text to LLM:
"Deploy to [IP_0] ([HOSTNAME_0]) with backup at [IP_1] ([HOSTNAME_1])"
      ↓
LLM Response:
"Use streaming replication from [HOSTNAME_0] at [IP_0] to [HOSTNAME_1] at [IP_1]"
      ↓
Snap /v1/deanonymize with request_id:
{
  "text": "Use streaming replication from prod-db-01 at 192.168.1.100 to prod-db-02 at 10.0.0.50"
}
      ↓
You act on:
"Use streaming replication from prod-db-01 at 192.168.1.100 to prod-db-02 at 10.0.0.50"
✅ ACTIONABLE with real server details!
```

---

## 📚 Documentation Updated

### New Files
- **[SNAP_API_REFERENCE.md](SNAP_API_REFERENCE.md)** - Complete API documentation with all endpoints

### Updated Files
- **[HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md)**
  - New architecture diagram showing full round-trip
  - 3-step quick start workflow
  - Python client with complete example
  - Bash/cURL workflow examples
  
- **[QUICKSTART.md](QUICKSTART.md)**
  - New usage examples for anonymization + de-anonymization
  - Three operating modes explained
  - Python and cURL complete workflows

- **[INDEX.md](INDEX.md)**
  - Links to new API reference
  - Harness integration guide

---

## 🔧 Implementation Details

### How It Works

1. **Request arrives:** User question with IPs, hostnames, PII
2. **Entity detection:** Classifier identifies entity types and positions
3. **Mapping creation:** Creates variables: `[IP_0]`, `[HOSTNAME_0]`, etc.
4. **Text masking:** Replaces entities with variables in original text
5. **Mapping storage:** Stores mapping with UUID `request_id` in-memory
6. **Response:** Returns masked_text, request_id, mapping, entities

For de-anonymization:
1. **Request arrives:** LLM response + request_id
2. **Mapping retrieval:** Looks up stored mapping using request_id
3. **Text restoration:** Replaces all `[VAR_N]` with original values
4. **Response:** Returns restored text with original values

### Mapping Lifecycle

- **Storage:** In-memory dictionary (snap process memory)
- **Lifetime:** Until snap restarts or mapping explicitly deleted
- **Cleanup:** Call `DELETE /v1/mappings/{request_id}` to clean up after use
- **Future:** Can be extended to Redis/file-based for persistence

### Variable Naming Convention

```
Entity Type    → Variable Format      → Example
IP             → [IP_N]               → [IP_0], [IP_1]
CIDR           → [CIDR_N]             → [CIDR_0]
HOSTNAME       → [HOSTNAME_N]         → [HOSTNAME_0], [HOSTNAME_1]
EMAIL          → [EMAIL_N]            → [EMAIL_0]
PERSON         → [PERSON_N]           → [PERSON_0]
PHONE          → [PHONE_N]            → [PHONE_0]

Where N = 0, 1, 2, ... (counts per entity type)
```

---

## ✅ No Code Required in Harness

**KEY ADVANTAGE:** With the new endpoints, your harness only needs to:

```python
# 1. Call anonymize
response = requests.post("snap/v1/anonymize", {"text": user_input})
request_id = response["request_id"]
masked_text = response["masked_text"]

# 2. Send masked_text to LLM
llm_response = llm.generate(masked_text)

# 3. Call deanonymize
result = requests.post("snap/v1/deanonymize", {
    "text": llm_response,
    "request_id": request_id
})
final_answer = result["text"]
```

**No mapping management, no variable tracking, no de-anonymization logic in your code.**
The snap handles it all!

---

## 🚀 Ready to Use

### Start the Snap

```bash
sudo snap start privacy-filter
sleep 2
```

### Test Anonymization

```bash
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.100 on prod-db-01"}'
```

### Full Example with cURL

```bash
# Step 1: Anonymize
ANON=$(curl -s -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.100 on host prod-db-01"}')

REQUEST_ID=$(echo $ANON | jq -r '.request_id')
MASKED=$(echo $ANON | jq -r '.masked_text')

echo "Masked text: $MASKED"

# Step 2: Simulate LLM response
LLM_RESPONSE="Configure $MASKED for high availability"

# Step 3: De-anonymize
curl -s -X POST http://localhost:9090/v1/deanonymize \
  -H "Content-Type: application/json" \
  -d "{\"text\": \"$LLM_RESPONSE\", \"request_id\": \"$REQUEST_ID\"}" | jq '.text'

# Output: Configure Deploy to 192.168.1.100 on host prod-db-01 for high availability
```

---

## 📖 Learn More

- **API Details:** [SNAP_API_REFERENCE.md](SNAP_API_REFERENCE.md)
- **Harness Integration:** [HARNESS_INTEGRATION.md](HARNESS_INTEGRATION.md)
- **Quick Examples:** [QUICKSTART.md](QUICKSTART.md)
- **Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md)

---

## 🎓 Key Benefits for Your DevOps Use Case

✅ **Privacy Maintained:** LLM never sees real IPs, hostnames, or server names  
✅ **Actionable Advice:** You get responses about your actual infrastructure  
✅ **No Harness Code:** Snap handles all masking/de-anonymization  
✅ **Easy Integration:** Simple 3-step REST API calls  
✅ **Audit Trail:** Request IDs let you track what was anonymized  
✅ **Network Aware:** Detects IPs, CIDRs, hostnames out of the box  

---

**You're ready to integrate!** 🚀
