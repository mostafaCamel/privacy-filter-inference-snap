# De-anonymization & Remapping: Critical Architecture Decision

## ⚠️ IMPORTANT: This is a Critical Design Question

Before deploying Privacy Filter in production, you MUST understand the difference between:

1. **Masking** (one-way redaction)
2. **De-anonymization** (reversible remapping)

Your choice fundamentally affects how you implement the Harness → Privacy Filter → LLM → Harness pipeline.

## The Problem with Default Masking

### Default Behavior (Current Implementation)

```
Input:  "My name is John Smith and email is john@example.com"
         ↓
Privacy Filter detects: 
  - "John Smith" (person)
  - "john@example.com" (email)
         ↓
Masks with [REDACTED]:
"My name is [REDACTED] and email is [REDACTED]"
         ↓
LLM Response:
"I found [REDACTED] contacted [REDACTED]"
         ↓
⚠️ PROBLEM: You've lost the original values!
   Can't restore "John Smith" or "john@example.com" in the final answer
```

**Result:** The LLM's answer contains generic `[REDACTED]` tokens instead of meaningful information.

## The Solution: De-anonymization with Remapping

### Remapping Approach (Recommended)

```
Input:  "My name is John Smith and email is john@example.com"
         ↓
Privacy Filter detects entities:
  - "John Smith" at position 11-22 (person)
  - "john@example.com" at position 36-52 (email)
         ↓
Creates mapping dictionary:
  {
    "PERSON_1": "John Smith",
    "EMAIL_1": "john@example.com"
  }
         ↓
Masks with variables:
"My name is [PERSON_1] and email is [EMAIL_1]"
         ↓
LLM processes masked text:
"My name is [PERSON_1] and email is [EMAIL_1]"
         ↓
LLM generates response:
"I found [PERSON_1] with email [EMAIL_1]"
         ↓
De-anonymization (reverse mapping):
"I found John Smith with email john@example.com"
         ↓
✅ User gets meaningful answer with real values
```

## Architecture Comparison

### Approach 1: Masking (One-Way)

```
Harness
   │
   ├─ Input: "John Smith called 555-1234"
   │
   ▼
Privacy Filter
   ├─ Detect: person="John Smith", phone="555-1234"
   ├─ Mask with [REDACTED]
   └─ Output: "John [REDACTED] called [REDACTED]"
   │
   ▼
LLM
   ├─ Input: "John [REDACTED] called [REDACTED]"
   ├─ Process safely
   └─ Response: "[REDACTED] needs follow-up"
   │
   ▼
Harness
   └─ ⚠️ Problem: Generic response, no actionable info

Usage:
- Data sanitization (audit logs, compliance)
- NO need to know original values
- Perfect for: "Remove all PII from text"
```

**Code Example (Masking):**

```python
def mask_only_pipeline(user_input: str) -> str:
    """Simple masking - one way, no recovery"""
    entities = pf_client.detect_pii(user_input)
    
    # Replace with [REDACTED]
    masked = user_input
    for entity in sorted(entities, key=lambda x: x['start'], reverse=True):
        start, end = entity['start'], entity['end']
        masked = masked[:start] + "[REDACTED]" + masked[end:]
    
    return masked  # LLM gets this
    
# Usage
user_query = "My name is John Smith, call me at 555-1234"
safe_for_llm = mask_only_pipeline(user_query)
# Result: "My name is [REDACTED], call me at [REDACTED]"
# LLM can't use this effectively for personalization
```

### Approach 2: De-anonymization with Remapping (Reversible)

```
Harness
   │
   ├─ Input: "John Smith called 555-1234"
   │
   ▼
Privacy Filter
   ├─ Detect: person="John Smith", phone="555-1234"
   ├─ Create mapping:
   │  {
   │    "PERSON_0": "John Smith",
   │    "PHONE_0": "555-1234"
   │  }
   ├─ Mask with variables
   └─ Output: "[PERSON_0] called [PHONE_0]"
   │
   ▼
Cache/Store Mapping (Local or Redis)
   │
   ├─ Key: request_id
   ├─ Value: {mapping dict}
   └─ TTL: 1 hour
   │
   ▼
LLM
   ├─ Input: "[PERSON_0] called [PHONE_0]"
   ├─ Process safely
   └─ Response: "Will call [PERSON_0] back"
   │
   ▼
De-anonymization (Harness)
   ├─ Lookup mapping for [PERSON_0]
   ├─ Replace [PERSON_0] → "John Smith"
   └─ Final: "Will call John Smith back"
   │
   ▼
Harness User
   └─ ✅ Gets meaningful, personalized response

Usage:
- Interactive conversation (chatbot)
- Personalized responses needed
- Original values must be restored
- Perfect for: "Talk to this person safely, then tell them the answer"
```

**Code Example (De-anonymization):**

```python
import uuid
import redis
import re
from typing import Dict, Tuple

class DeanonymizingPrivacyFilter:
    """Privacy Filter with reversible remapping"""
    
    def __init__(self, pf_client, redis_client=None, ttl=3600):
        self.pf = pf_client
        self.redis = redis_client or redis.Redis(host='localhost', port=6379)
        self.ttl = ttl  # 1 hour default
        self.entity_counters = {}  # Track entity numbering
    
    def process_with_remapping(self, text: str) -> Tuple[str, str, Dict]:
        """
        Process text with reversible remapping
        
        Returns:
        - masked_text: Safe text for LLM (with [PERSON_0], [EMAIL_1], etc.)
        - request_id: Unique ID to retrieve mapping later
        - mapping: The mapping dict for display
        """
        # Generate unique request ID
        request_id = str(uuid.uuid4())
        
        # Detect PII
        entities = self.pf.detect_pii(text)
        
        # Create mapping dictionary
        mapping = {}
        entity_counts = {}
        
        for entity in entities:
            entity_type = entity['entity']  # e.g., 'private_person'
            
            # Clean entity type
            clean_type = entity_type.replace('private_', '').upper()
            
            # Count entities of this type
            if clean_type not in entity_counts:
                entity_counts[clean_type] = 0
            else:
                entity_counts[clean_type] += 1
            
            # Create variable name: PERSON_0, EMAIL_1, etc.
            var_name = f"[{clean_type}_{entity_counts[clean_type]}]"
            
            # Store mapping
            mapping[var_name] = entity['word']
        
        # Apply masking with variables
        masked_text = text
        for entity in sorted(entities, key=lambda x: x['start'], reverse=True):
            entity_type = entity['entity'].replace('private_', '').upper()
            count = entity_counts.get(entity_type, 0)
            var_name = f"[{entity_type}_{count}]"
            
            start, end = entity['start'], entity['end']
            masked_text = masked_text[:start] + var_name + masked_text[end:]
        
        # Store mapping in Redis (or local cache)
        self.redis.setex(
            f"pf_mapping:{request_id}",
            self.ttl,
            json.dumps(mapping)
        )
        
        return masked_text, request_id, mapping
    
    def deanonymize_llm_response(self, response: str, request_id: str) -> str:
        """
        Replace variables in LLM response with original values
        
        Args:
        - response: LLM output containing [PERSON_0], [EMAIL_1], etc.
        - request_id: ID returned from process_with_remapping
        
        Returns:
        - Deanonymized response with original values
        """
        # Retrieve mapping
        mapping_json = self.redis.get(f"pf_mapping:{request_id}")
        if not mapping_json:
            # Mapping expired or not found
            # Return as-is (safe, but not personalized)
            return response
        
        mapping = json.loads(mapping_json)
        
        # Replace all variables with original values
        deanonymized = response
        for var_name, original_value in mapping.items():
            deanonymized = deanonymized.replace(var_name, original_value)
        
        return deanonymized
    
    def get_mapping(self, request_id: str) -> Dict:
        """Retrieve mapping (for audit/logging)"""
        mapping_json = self.redis.get(f"pf_mapping:{request_id}")
        return json.loads(mapping_json) if mapping_json else {}

# Usage Example
pf = DeanonymizingPrivacyFilter(pf_client)

# User input
user_query = "Hi, my name is John Smith. Can you call me at 555-1234?"

# Process with remapping
masked_query, request_id, mapping = pf.process_with_remapping(user_query)
print(f"Masked: {masked_query}")
# Output: "Hi, my name is [PERSON_0]. Can you call me at [PHONE_0]?"

# Send to LLM
llm_response = llm_client.generate(masked_query)
# LLM Output: "Of course, [PERSON_0]. I'll call [PHONE_0] tomorrow."

# De-anonymize for user
user_facing_response = pf.deanonymize_llm_response(llm_response, request_id)
print(f"User sees: {user_facing_response}")
# Output: "Of course, John Smith. I'll call 555-1234 tomorrow."
```

## Decision Matrix: Which Approach?

| Requirement | Masking | De-anonymization |
|-------------|---------|------------------|
| **Hide PII from LLM** | ✅ Yes | ✅ Yes |
| **Never send raw PII externally** | ✅ Yes | ✅ Yes |
| **Personalized responses** | ❌ No | ✅ Yes |
| **User needs original values back** | ❌ No | ✅ Yes |
| **Compliance (HIPAA/GDPR)** | ✅ Yes | ✅ Yes |
| **Audit logs need context** | ⚠️ Generic | ✅ Full context |
| **Complexity** | ⭐ Simple | ⭐⭐⭐ Medium |
| **Storage overhead** | None | Medium (mappings) |
| **Latency impact** | None | +2-5ms (cache lookup) |

## Use Cases

### Use Masking When:
1. Data sanitization (audit logs, backups)
2. PII must be permanently removed
3. User never needs to see original values
4. Compliance requires erasure

**Example:**
```
"Remove all PII from customer support logs"
Input:  "Customer John Smith (555-1234) is angry about order #12345"
Output: "Customer [REDACTED] ([REDACTED]) is angry about order #12345"
```

### Use De-anonymization When:
1. Interactive conversation (chatbot, support bot)
2. User needs context in responses
3. Personalization improves UX
4. Assistant needs to reference user info in answer

**Example:**
```
"Help customer with their issue"
Input:  "My name is John Smith and I lost my password"
Masked: "[PERSON_0] and I lost my password"
LLM:    "I'll help you [PERSON_0]. Reset at..."
Output: "I'll help you John Smith. Reset at..."
```

## Implementation in Your OpenStack/K8s Environment

### For Kubernetes with Redis Cache

```yaml
# Store mapping in Redis (shared across pods)
---
apiVersion: v1
kind: Service
metadata:
  name: redis-cache
  namespace: privacy-system
spec:
  clusterIP: None
  selector:
    app: redis
  ports:
  - port: 6379

---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: redis-cache
  namespace: privacy-system
spec:
  serviceName: redis-cache
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
    spec:
      containers:
      - name: redis
        image: redis:7-alpine
        ports:
        - containerPort: 6379
        volumeMounts:
        - name: data
          mountPath: /data
  volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes: [ "ReadWriteOnce" ]
      resources:
        requests:
          storage: 50Gi
```

### In Your Harness Code

```python
# In your harness application

from deanonymizing_pf import DeanonymizingPrivacyFilter
import redis

# Initialize
redis_client = redis.Redis(
    host='redis-cache.privacy-system.svc.cluster.local',
    port=6379,
    decode_responses=True
)
pf = DeanonymizingPrivacyFilter(pf_client, redis_client, ttl=3600)

# Step 1: User input
user_input = get_user_query()  # "My name is John, call me at 555-1234"

# Step 2: Mask with remapping
masked_input, request_id, mapping = pf.process_with_remapping(user_input)

# Step 3: Send to LLM
llm_response = llm_client.generate(masked_input)

# Step 4: De-anonymize for user
final_response = pf.deanonymize_llm_response(llm_response, request_id)

# Step 5: Return to user
return final_response
```

## Critical Security Considerations

### Mapping Storage Security

```python
# ⚠️ CRITICAL: Secure your mappings!

# DO: Use Redis with ACL
redis_client = redis.Redis(
    host='redis-cache',
    port=6379,
    username='privacy-filter',
    password=os.environ['REDIS_PASSWORD'],
    ssl=True,
    decode_responses=True
)

# DO: Encrypt mapping keys
mapping_key = hashlib.sha256(
    f"{request_id}{user_id}".encode()
).hexdigest()

# DO: Set short TTL (1-24 hours)
redis_client.setex(mapping_key, 3600, json.dumps(mapping))

# DO: Audit access
logging.info(f"Mapping retrieved: {request_id} by {user_id}")

# DON'T: Store in plain text files
# DON'T: Use long TTLs (days)
# DON'T: Share mappings across users
```

### Compliance Checklist

- [ ] Mappings stored in encrypted cache (Redis with TLS)
- [ ] Access logged and auditable
- [ ] TTL set to minimum necessary (< 24 hours)
- [ ] Mappings isolated per request/session
- [ ] No persistent storage of mappings
- [ ] Regular cache cleanup (evict expired)
- [ ] Restricted access (service accounts only)
- [ ] Network isolation (no external access)

## Monitoring De-anonymization

```yaml
# Prometheus metrics
privacy_filter_deanonymization_latency_ms
privacy_filter_mapping_cache_hit_rate
privacy_filter_mapping_cache_size_bytes
privacy_filter_mapping_lookup_errors_total
privacy_filter_expired_mappings_total
```

## References

- [OWASP - Anonymization](https://owasp.org/www-community/attacks/Anonymization_attack)
- [GDPR Article 29 - Anonymization](https://ico.org.uk/about-the-ico/our-information/freedom-of-information/)
- [HIPAA De-identification](https://www.hhs.gov/hipaa/for-professionals/privacy/special-topics/de-identification/)

---

**Decision Required Before Production:**

Will your system use:
- [ ] **Masking** (one-way, [REDACTED])
- [ ] **De-anonymization** (reversible, [PERSON_0])

This choice affects:
1. User experience (personalization)
2. Architecture (cache requirements)
3. Latency (mapping lookups)
4. Compliance (data retention)
5. Cost (storage)

Choose based on your use case and document the choice in your deployment configuration.
