# Kubernetes & OpenStack Deployment Guide

## Overview

This guide covers deploying the Privacy Filter snap in Kubernetes (K8s) and OpenStack environments as part of a Harness → Privacy Filter → LLM pipeline.

**Important:** Read [DEANONYMIZATION_AND_REMAPPING.md](DEANONYMIZATION_AND_REMAPPING.md) FIRST to understand the critical difference between:
- **Masking** (one-way redaction with `[REDACTED]`)
- **De-anonymization** (reversible mapping with `[PERSON_1]` → restore original)

Your OpenStack/K8s deployment choice depends on which approach you need.

## Architecture for Cloud Deployments

### Option 1: Local Privacy Filter Pod (Recommended)

```
┌─────────────────┐
│   Harness Pod   │
│  (Application)  │
└────────┬────────┘
         │ Raw User Text
         ▼
┌─────────────────────────────────┐
│   Privacy Filter Pod            │
│  • Detects PII                  │
│  • Masks/Remaps entities        │
│  • Maintains mapping dictionary │
└────────┬────────────────────────┘
         │ Masked Text + Mapping (cached)
         ▼
┌─────────────────────────────────┐
│   LLM Pod (Local or Remote)     │
│  • Processes masked text        │
│  • Never sees original PII      │
│  • Returns masked references    │
└────────┬────────────────────────┘
         │ LLM Response with [PERSON_1] refs
         ▼
┌─────────────────────────────────┐
│   De-anonymization (Harness)    │
│  • Looks up [PERSON_1] in map   │
│  • Returns original values      │
│  • Safe for user display        │
└─────────────────────────────────┘
```

**Benefits:**
- PII never leaves the pod
- Mapping stays local
- Compliance-friendly (HIPAA, GDPR)
- Low latency

### Option 2: Central Privacy Filter Service

```
Harness Pod (K8s Node 1)
         │
         ├─────────────────────────┐
         │                         │
         ▼                         ▼
    Privacy Filter Service (K8s Node 2)
         │
         ▼
    LLM Service (Shared)
```

**Trade-offs:**
- Shared resource (cost efficient)
- Cross-pod communication (latency)
- Centralized mapping management
- Better for multi-tenant

## Kubernetes Deployment

### 1. Build & Push Snap to Registry

```bash
# Build snap
cd /path/to/privacy-filter-inference-snap
snapcraft

# Convert snap to OCI container image
# Option A: Use snapd container
docker run -v $(pwd):/workspace ubuntu:24.04 bash -c "
  apt update && apt install -y snapcraft
  cd /workspace && snapcraft
  # Convert to container format
"

# Option B: Create Dockerfile
cat > Dockerfile << 'EOF'
FROM ubuntu:24.04

# Install snapd
RUN apt-get update && apt-get install -y snapd curl

# Download and install snap
RUN curl -L https://github.com/openai/privacy-filter/releases/download/v1.0/privacy-filter.snap \
    -o privacy-filter.snap
RUN snap install --dangerous privacy-filter.snap

# Expose API port
EXPOSE 9090

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD curl -f http://localhost:9090/health || exit 1

# Start service
CMD ["/snap/bin/privacy-filter", "server"]
EOF

# Build image
docker build -t privacy-filter:latest .

# Push to registry (e.g., Docker Hub, ECR, GCR)
docker push your-registry/privacy-filter:latest
```

### 2. Kubernetes Deployment YAML

```yaml
# File: k8s/privacy-filter-deployment.yaml

apiVersion: v1
kind: Namespace
metadata:
  name: privacy-system

---
apiVersion: v1
kind: ConfigMap
metadata:
  name: privacy-filter-config
  namespace: privacy-system
data:
  PRIVACY_FILTER_MODE: "remap"  # remap, mask_all, detect_only
  PRIVACY_FILTER_MIN_CONFIDENCE: "0.90"
  PRIVACY_FILTER_CACHE_TTL: "3600"  # 1 hour

---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: privacy-filter
  namespace: privacy-system
  labels:
    app: privacy-filter
    version: "1.0"
spec:
  replicas: 3  # Scale for HA
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 0
  selector:
    matchLabels:
      app: privacy-filter
  template:
    metadata:
      labels:
        app: privacy-filter
        version: "1.0"
    spec:
      # Node affinity (place on specific nodes if needed)
      affinity:
        podAntiAffinity:
          preferredDuringSchedulingIgnoredDuringExecution:
          - weight: 100
            podAffinityTerm:
              labelSelector:
                matchExpressions:
                - key: app
                  operator: In
                  values:
                  - privacy-filter
              topologyKey: kubernetes.io/hostname

      # Security context
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        fsGroup: 1000

      containers:
      - name: privacy-filter
        image: your-registry/privacy-filter:latest
        imagePullPolicy: Always

        # Environment variables
        env:
        - name: PRIVACY_FILTER_MODE
          valueFrom:
            configMapKeyRef:
              name: privacy-filter-config
              key: PRIVACY_FILTER_MODE
        - name: PRIVACY_FILTER_MIN_CONFIDENCE
          valueFrom:
            configMapKeyRef:
              name: privacy-filter-config
              key: PRIVACY_FILTER_MIN_CONFIDENCE
        - name: PRIVACY_FILTER_CACHE_TTL
          valueFrom:
            configMapKeyRef:
              name: privacy-filter-config
              key: PRIVACY_FILTER_CACHE_TTL

        # Port configuration
        ports:
        - containerPort: 9090
          name: api
          protocol: TCP

        # Resource limits
        resources:
          requests:
            memory: "2Gi"
            cpu: "1000m"
          limits:
            memory: "4Gi"
            cpu: "2000m"

        # Liveness probe
        livenessProbe:
          httpGet:
            path: /health
            port: 9090
          initialDelaySeconds: 30
          periodSeconds: 10
          timeoutSeconds: 5
          failureThreshold: 3

        # Readiness probe
        readinessProbe:
          httpGet:
            path: /v1/models
            port: 9090
          initialDelaySeconds: 20
          periodSeconds: 5
          timeoutSeconds: 3
          failureThreshold: 2

        # Security context
        securityContext:
          allowPrivilegeEscalation: false
          readOnlyRootFilesystem: true
          capabilities:
            drop:
            - ALL

        # Volume mounts (for cache/mappings)
        volumeMounts:
        - name: cache
          mountPath: /tmp/privacy-filter-cache
          readOnly: false

      # Volumes
      volumes:
      - name: cache
        emptyDir: {}

---
apiVersion: v1
kind: Service
metadata:
  name: privacy-filter
  namespace: privacy-system
  labels:
    app: privacy-filter
spec:
  type: ClusterIP  # Internal service
  ports:
  - port: 9090
    targetPort: 9090
    protocol: TCP
    name: api
  selector:
    app: privacy-filter

---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: privacy-filter-hpa
  namespace: privacy-system
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: privacy-filter
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80

---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: privacy-filter-pdb
  namespace: privacy-system
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app: privacy-filter
```

### 3. Access from Harness Pod

```yaml
# File: k8s/harness-deployment.yaml

apiVersion: apps/v1
kind: Deployment
metadata:
  name: harness
  namespace: default
spec:
  replicas: 2
  selector:
    matchLabels:
      app: harness
  template:
    metadata:
      labels:
        app: harness
    spec:
      containers:
      - name: harness
        image: your-registry/harness:latest
        env:
        # Privacy Filter service endpoint (K8s DNS)
        - name: PRIVACY_FILTER_URL
          value: "http://privacy-filter.privacy-system.svc.cluster.local:9090"
        - name: PRIVACY_FILTER_MODE
          value: "remap"  # With de-anonymization mapping
        - name: LLM_ENDPOINT
          value: "http://llm-service:5000"
        ports:
        - containerPort: 8000
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
```

## OpenStack Deployment

### 1. Create Heat Template

```yaml
# File: openstack/privacy-filter-stack.yaml

heat_template_version: 2021-04-16

description: Privacy Filter deployment for OpenStack

parameters:
  image_name:
    type: string
    default: Ubuntu-24.04-LTS
  flavor_name:
    type: string
    default: m1.large
  key_name:
    type: string
    description: SSH key pair name
  network:
    type: string
    description: Network name

resources:
  # Security group
  privacy_filter_sg:
    type: OS::Neutron::SecurityGroup
    properties:
      description: Privacy Filter security group
      rules:
      - remote_ip_prefix: 0.0.0.0/0
        protocol: tcp
        port_range_min: 9090
        port_range_max: 9090
      - remote_ip_prefix: 0.0.0.0/0
        protocol: tcp
        port_range_min: 22
        port_range_max: 22

  # Floating IP
  privacy_filter_ip:
    type: OS::Neutron::FloatingIP
    properties:
      floating_network: public

  # Port
  privacy_filter_port:
    type: OS::Neutron::Port
    properties:
      network: { get_param: network }
      security_groups:
      - { get_resource: privacy_filter_sg }

  # Instance
  privacy_filter_instance:
    type: OS::Nova::Server
    properties:
      name: privacy-filter-node
      image: { get_param: image_name }
      flavor: { get_param: flavor_name }
      key_name: { get_param: key_name }
      networks:
      - port: { get_resource: privacy_filter_port }
      user_data: |
        #!/bin/bash
        set -ex
        apt-get update
        apt-get install -y snapd curl python3-pip

        # Install Privacy Filter snap
        snap install privacy-filter --dangerous

        # Configure
        sudo privacy-filter set engine=generic-cpu
        sudo snap connect privacy-filter:hardware-observe

        # Enable service
        sudo snap start privacy-filter

        # Verify
        sleep 5
        curl http://localhost:9090/v1/models

  # Floating IP association
  privacy_filter_ip_assoc:
    type: OS::Neutron::FloatingIPAssociation
    properties:
      floatingip_id: { get_resource: privacy_filter_ip }
      port_id: { get_resource: privacy_filter_port }

outputs:
  privacy_filter_ip:
    description: Privacy Filter floating IP
    value: { get_attr: [privacy_filter_ip, floating_ip_address] }
  privacy_filter_url:
    description: Privacy Filter API endpoint
    value:
      str_replace:
        template: http://$IP:9090
        params:
          $IP: { get_attr: [privacy_filter_ip, floating_ip_address] }
```

### 2. Deploy Stack

```bash
# Create stack
openstack stack create \
  --template privacy-filter-stack.yaml \
  --parameter image_name=Ubuntu-24.04-LTS \
  --parameter flavor_name=m1.large \
  --parameter key_name=my-key \
  --parameter network=private-network \
  privacy-filter-stack

# Monitor
openstack stack event list privacy-filter-stack --follow

# Get outputs
openstack stack output show privacy-filter-stack privacy_filter_url
```

## Deployment Architecture Considerations

### Multi-tenant Isolation

```yaml
# File: k8s/multi-tenant-namespaces.yaml

# Create namespace per tenant
apiVersion: v1
kind: Namespace
metadata:
  name: tenant-acme
  labels:
    tenant: acme

---
apiVersion: v1
kind: ResourceQuota
metadata:
  name: tenant-acme-quota
  namespace: tenant-acme
spec:
  hard:
    requests.memory: "10Gi"
    requests.cpu: "10"
    limits.memory: "20Gi"
    limits.cpu: "20"
    pods: "50"

---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: tenant-acme-isolation
  namespace: tenant-acme
spec:
  podSelector: {}
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - namespaceSelector:
        matchLabels:
          tenant: acme
  egress:
  - to:
    - namespaceSelector:
        matchLabels:
          tenant: acme
  - to:
    - namespaceSelector:
        matchLabels:
          name: privacy-system
    ports:
    - protocol: TCP
      port: 9090
```

### High Availability Setup

**For Kubernetes:**
- Multiple replicas (min 3)
- Pod anti-affinity (spread across nodes)
- PodDisruptionBudget (maintain availability during updates)
- Persistent Volume for mapping cache

**For OpenStack:**
- Instance HA with Pacemaker/Corosync
- Load balancer (Octavia) in front
- Shared storage for mappings (Cinder volumes)
- Auto-scaling groups

### State Management (Critical for De-anonymization)

```yaml
# File: k8s/state-management.yaml

apiVersion: v1
kind: ConfigMap
metadata:
  name: privacy-filter-mappings-storage
  namespace: privacy-system
data:
  storage_type: redis  # or postgresql
  redis_url: "redis://redis:6379"
  persistence_ttl: "86400"  # 24 hours

---
apiVersion: v1
kind: Service
metadata:
  name: redis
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
  name: redis
  namespace: privacy-system
spec:
  serviceName: redis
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
          storage: 10Gi
```

## Monitoring & Observability

### Prometheus Metrics

```bash
# Configure Privacy Filter to expose metrics
export PRIVACY_FILTER_METRICS_ENABLED=true
export PRIVACY_FILTER_METRICS_PORT=8001
```

```yaml
# File: k8s/prometheus-config.yaml

apiVersion: v1
kind: ConfigMap
metadata:
  name: prometheus-privacy-filter
  namespace: monitoring
data:
  privacy-filter-job.yaml: |
    - job_name: 'privacy-filter'
      static_configs:
      - targets: ['privacy-filter.privacy-system:8001']
      scrape_interval: 15s
      scrape_timeout: 10s
```

### Key Metrics to Monitor

```
# Detection performance
privacy_filter_detection_latency_ms
privacy_filter_entity_count
privacy_filter_confidence_score

# Masking performance
privacy_filter_masking_latency_ms
privacy_filter_masked_entities_total

# De-anonymization (if implemented)
privacy_filter_mapping_cache_size
privacy_filter_mapping_lookup_latency_ms
privacy_filter_deanonymization_latency_ms

# System health
privacy_filter_requests_total
privacy_filter_errors_total
privacy_filter_model_load_time_ms
```

### Logging

```yaml
# File: k8s/fluentd-config.yaml

apiVersion: v1
kind: ConfigMap
metadata:
  name: fluentd-privacy-filter
  namespace: logging
data:
  privacy-filter.conf: |
    <source>
      @type tail
      path /var/log/privacy-filter/*.log
      pos_file /var/log/privacy-filter-pos.log
      tag privacy-filter
      <parse>
        @type json
        time_format %Y-%m-%dT%H:%M:%S.%NZ
      </parse>
    </source>

    <filter privacy-filter>
      @type record_transformer
      <record>
        hostname "#{Socket.gethostname}"
        timestamp ${Time.now.iso8601}
      </record>
    </filter>

    <match privacy-filter>
      @type elasticsearch
      @id output_elasticsearch
      @log_level info
      include_tag_key true
      host elasticsearch
      port 9200
      path /
      logstash_format true
      logstash_prefix privacy-filter
      logstash_dateformat %Y.%m.%d
    </match>
```

## Networking Considerations

### Cross-Pod Communication

```bash
# Test connectivity from harness to privacy-filter
kubectl run -it --rm debug \
  --image=busybox \
  --restart=Never -- \
  wget -O- http://privacy-filter.privacy-system.svc.cluster.local:9090/health
```

### Service Mesh Integration (Optional)

```yaml
# File: k8s/istio-config.yaml

apiVersion: networking.istio.io/v1alpha3
kind: VirtualService
metadata:
  name: privacy-filter
  namespace: privacy-system
spec:
  hosts:
  - privacy-filter
  http:
  - match:
    - uri:
        prefix: /v1/token-classification
    route:
    - destination:
        host: privacy-filter
        port:
          number: 9090
      weight: 100
    timeout: 30s
    retries:
      attempts: 3
      perTryTimeout: 10s

---
apiVersion: security.istio.io/v1beta1
kind: PeerAuthentication
metadata:
  name: privacy-filter-mtls
  namespace: privacy-system
spec:
  mtls:
    mode: STRICT
```

## Secrets Management

### Kubernetes Secrets

```bash
# Store sensitive config
kubectl create secret generic privacy-filter-secrets \
  --from-literal=api-key=$API_KEY \
  --from-literal=db-password=$DB_PASSWORD \
  -n privacy-system
```

```yaml
# Reference in deployment
env:
- name: API_KEY
  valueFrom:
    secretKeyRef:
      name: privacy-filter-secrets
      key: api-key
```

### OpenStack Barbican

```bash
# Store secrets in Barbican
openstack secret store \
  --name privacy-filter-api-key \
  --secret-type generic \
  --payload $API_KEY

# Retrieve in Heat template
parameters:
  api_key:
    type: string
    hidden: true
```

## Performance Tuning for Large-Scale Deployments

### Caching Strategy

```python
# Enable response caching for identical inputs
export PRIVACY_FILTER_CACHE_ENABLED=true
export PRIVACY_FILTER_CACHE_BACKEND=redis
export PRIVACY_FILTER_CACHE_TTL=3600  # 1 hour
```

### Batch Processing

```python
# Process multiple texts in batch for efficiency
POST /v1/batch-classify
Content-Type: application/json

{
  "texts": [
    "Text 1 with PII",
    "Text 2 with PII",
    "Text 3 with PII"
  ],
  "mode": "remap"
}
```

## Deployment Checklist for OpenStack/K8s

- [ ] Container image built and pushed to registry
- [ ] Namespace created with RBAC policies
- [ ] ConfigMap with environment variables configured
- [ ] ResourceQuota set for resource limits
- [ ] NetworkPolicy configured for isolation
- [ ] Deployment YAML with health checks
- [ ] HPA configured with appropriate thresholds
- [ ] PodDisruptionBudget created for HA
- [ ] Service created and exposed
- [ ] Redis/cache backend deployed for state
- [ ] Monitoring agents configured (Prometheus)
- [ ] Logging aggregation configured (ELK/Fluentd)
- [ ] Secrets stored in vault (Barbican/Kubernetes)
- [ ] Multi-tenant namespace isolation verified
- [ ] Load testing performed for expected QPS
- [ ] Disaster recovery procedure documented
- [ ] Backup strategy for mapping state

## References

- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [OpenStack Heat Orchestration](https://docs.openstack.org/heat/)
- [Istio Service Mesh](https://istio.io/)
- [Prometheus Monitoring](https://prometheus.io/)
- [Fluentd Logging](https://www.fluentd.org/)

---

**Critical:** Before deploying to production, read [DEANONYMIZATION_AND_REMAPPING.md](DEANONYMIZATION_AND_REMAPPING.md) to understand masking vs. de-anonymization requirements for your specific use case.
