# CHANGELOG - Privacy Filter Snap Anonymization & De-anonymization

## Version 1.1 - Anonymization + De-anonymization Support

### ✨ Major Features Added

#### 1. Full Anonymization Pipeline (NEW)
- **Endpoint:** `POST /v1/anonymize`
- **Functionality:**
  - Detects PII entities in input text
  - Creates reversible variable names (e.g., `[IP_0]`, `[HOSTNAME_0]`)
  - Masks text with variable placeholders
  - Returns mapping dictionary for later restoration
  - Generates unique `request_id` for tracking
- **Response includes:**
  - `masked_text`: Safe text for LLM
  - `request_id`: UUID to retrieve mapping later
  - `mapping`: Dictionary of `[VAR_N]: "original_value"`
  - `entities`: Same entity detections as token-classification

#### 2. De-anonymization Pipeline (NEW)
- **Endpoint:** `POST /v1/deanonymize`
- **Functionality:**
  - Takes LLM response with masked variables
  - Retrieves stored mapping using `request_id`
  - Replaces all variables with original values
  - Returns actionable response with real data
- **Response includes:**
  - `text`: Fully de-anonymized response
  - `mapping`: The mapping used for restoration
  - `request_id`: Reference to the mapping

#### 3. Mapping Management Endpoints (NEW)
- **`GET /v1/mappings/{request_id}`** - Retrieve stored mapping for audit
- **`DELETE /v1/mappings/{request_id}`** - Delete mapping after use
- **`GET /v1/mappings`** - List all stored mappings (debugging)

### 🎯 Use Case: DevOps Infrastructure Queries

**Before (Without De-anonymization):**
```
User:  "Deploy to 192.168.1.100 on prod-db-01"
 ↓
Snap:  "Deploy to [REDACTED] on [REDACTED]"
 ↓
LLM:   "Configure [REDACTED]"
 ↓
User:  ❌ Not actionable - don't know which server
```

**After (With De-anonymization):**
```
User:  "Deploy to 192.168.1.100 on prod-db-01"
 ↓
Snap:  "Deploy to [IP_0] on [HOSTNAME_0]"
 ↓
LLM:   "Configure [HOSTNAME_0] at [IP_0]"
 ↓
Snap:  "Configure prod-db-01 at 192.168.1.100"
 ↓
User:  ✅ Actionable - knows exact server to configure
```

### 📝 Documentation Added

**New Files:**
- `SNAP_API_REFERENCE.md` - Complete API documentation
  - All endpoints with request/response examples
  - Error handling guide
  - Testing examples (curl, Python)
  - Best practices and anti-patterns
  - 11K+ words of comprehensive reference

- `IMPLEMENTATION_SUMMARY.md` - Quick overview
  - What's new and why
  - For your DevOps use case
  - Key benefits
  - Ready-to-use examples

**Updated Files:**
- `HARNESS_INTEGRATION.md`
  - New architecture diagram showing full round-trip
  - 3-step quick start workflow
  - Python client with complete production-ready example
  - Bash/cURL workflow examples
  - Full integration patterns

- `QUICKSTART.md`
  - New usage examples for anonymization + de-anonymization
  - Three operating modes explained
  - Python and cURL complete workflows
  - Testing instructions

- `INDEX.md`
  - Links to new API reference
  - Reorganized to highlight integration guide
  - New "⭐ I want to integrate with my harness" section

### 🔧 Technical Implementation

#### Core Functions Added
1. `_extract_entities()` - Wrapper for entity detection
2. `_create_mapping()` - Generate `[VAR_N]: "value"` mappings
3. `_mask_text_with_mapping()` - Replace entities with variables

#### Key Design Decisions
- **In-memory storage:** Fast, no external dependencies
- **Reversible naming:** `[TYPE_COUNT]` format makes variables clear and trackable
- **Request IDs:** UUIDs for unique request tracking and mapping retrieval
- **Reverse entity processing:** Sorts by position (descending) to maintain string indices

#### Entity Type Naming
```
IP Address     → [IP_N]        ([IP_0], [IP_1], ...)
CIDR           → [CIDR_N]      ([CIDR_0], ...)
Hostname       → [HOSTNAME_N]  ([HOSTNAME_0], ...)
Email          → [EMAIL_N]     ([EMAIL_0], ...)
Person         → [PERSON_N]    ([PERSON_0], ...)
Phone          → [PHONE_N]     ([PHONE_0], ...)
```

### ✅ Benefits for Your Use Case

**Privacy Protected:**
- LLM never sees real IPs, hostnames, server names
- PII masking happens before any external communication

**Actionable Results:**
- LLM responses include variables referencing your actual infrastructure
- De-anonymization produces advice you can immediately act on
- Maintains context about which servers/IPs are being discussed

**Zero Harness Complexity:**
- Snap handles all masking logic
- Snap handles all de-anonymization logic
- Snap handles all mapping storage
- Harness just: anonymize → LLM → deanonymize (3 API calls)

**Audit Trail:**
- Request IDs let you track transformations
- Mapping retrieval for compliance/logging
- Full traceability of what was anonymized/de-anonymized

### 📊 API Summary

| Endpoint | Method | Purpose | Added |
|----------|--------|---------|-------|
| `/v1/token-classification` | POST | Detect entities (raw) | Existing |
| `/v1/anonymize` | POST | Mask + create mapping | ✅ NEW |
| `/v1/deanonymize` | POST | Restore original values | ✅ NEW |
| `/v1/mappings/{request_id}` | GET | Retrieve mapping | ✅ NEW |
| `/v1/mappings/{request_id}` | DELETE | Delete mapping | ✅ NEW |
| `/v1/mappings` | GET | List all mappings | ✅ NEW |
| `/health` | GET | Health check | Existing |
| `/v1/models` | GET | List models | Existing |

### 🚀 Getting Started

#### Installation (No changes to build process)
```bash
bash download_model.sh
snapcraft
sudo snap install --dangerous *.snap
sudo snap install --dangerous *.comp
sudo snap start privacy-filter
```

#### Quick Test
```bash
curl -X POST http://localhost:9090/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{"text": "Deploy to 192.168.1.100 on prod-db-01"}'
```

#### Integration Pattern
```python
# 3 simple calls, no complexity
anon = requests.post("snap/v1/anonymize", {"text": user_input})
llm_response = llm.generate(anon["masked_text"])
result = requests.post("snap/v1/deanonymize", {
    "text": llm_response,
    "request_id": anon["request_id"]
})
print(result["text"])  # Actionable, with real values restored
```

### 📚 Learn More

- Complete API Reference: `SNAP_API_REFERENCE.md`
- Harness Integration: `HARNESS_INTEGRATION.md`
- Quick Examples: `QUICKSTART.md`
- Architecture: `ARCHITECTURE.md`
- This Summary: `IMPLEMENTATION_SUMMARY.md`

---

## Backward Compatibility

✅ All existing endpoints remain unchanged:
- `/v1/token-classification` works exactly as before
- `/health` endpoint unchanged
- `/v1/models` endpoint unchanged
- Existing integrations will continue to work

New endpoints are purely additive and do not affect existing functionality.

---

## Migration Path from Old Usage

**Old (Detection Only):**
```python
# Just detection, no masking
response = requests.post("snap/v1/token-classification", {"text": "..."})
# Had to implement masking yourself
```

**New (Complete Pipeline):**
```python
# Masking + de-anonymization handled by snap
anon = requests.post("snap/v1/anonymize", {"text": "..."})  # Everything included
result = requests.post("snap/v1/deanonymize", {
    "text": llm_response,
    "request_id": anon["request_id"]
})
```

You can keep using the old endpoint, or upgrade to the new endpoints for a complete solution.

---

## Future Enhancements (Potential)

- Redis-backed persistent mapping storage
- TTL configuration for mapping expiration
- Batch anonymization/de-anonymization
- Custom entity type definitions
- Confidence threshold filtering
- Entity redaction strategies (salt, hash, etc.)
- Streaming/chunked text processing
- Database backend for audit logs

---

**Status:** ✅ Ready for DevOps use  
**Testing:** Logic verified ✓  
**Documentation:** Complete ✓  
**Integration:** Simple 3-step pattern ✓  
