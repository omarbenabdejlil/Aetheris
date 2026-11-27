#!/usr/bin/env bash
# ==============================================================================
# Aetheris: Manual / Direct Elasticsearch Provisioning Script
# Useful for devops/CI pipelines to setup ILM & Data Stream templates with cURL
# ==============================================================================

set -e

ES_URL="${ELASTICSEARCH_URL:-http://localhost:9200}"
ES_AUTH="${ELASTIC_AUTH:-}" # format user:password

CURL_OPTS=(-k -s -H "Content-Type: application/json")
if [[ -n "$ES_AUTH" ]]; then
  CURL_OPTS+=(-u "$ES_AUTH")
fi

echo "Connecting to Elasticsearch on: ${ES_URL}"
curl "${CURL_OPTS[@]}" "${ES_URL}/" || (echo "Elasticsearch cluster unreachable"; exit 1)
echo ""

echo "[1/2] Creating Aetheris ILM Policy (Hot -> Warm -> Cold -> Delete)..."
curl "${CURL_OPTS[@]}" -X PUT "${ES_URL}/_ilm/policy/aetheris-ilm-policy" -d '{
  "policy": {
    "phases": {
      "hot": {
        "min_age": "0ms",
        "actions": {
          "rollover": {
            "max_primary_shard_size": "30gb",
            "max_age": "7d",
            "max_docs": 20000000
          },
          "set_priority": { "priority": 100 }
        }
      },
      "warm": {
        "min_age": "7d",
        "actions": {
          "forcemerge": { "max_num_segments": 1 },
          "set_priority": { "priority": 50 }
        }
      },
      "cold": {
        "min_age": "30d",
        "actions": { "set_priority": { "priority": 20 } }
      },
      "delete": {
        "min_age": "90d",
        "actions": { "delete": { "delete_searchable_snapshot": true } }
      }
    }
  }
}'
echo ""
echo "✅ ILM Policy configured."

echo "[2/2] Creating Composable Index Template for Data Streams..."
curl "${CURL_OPTS[@]}" -X PUT "${ES_URL}/_index_template/aetheris-telemetry-template" -d '{
  "index_patterns": ["logs-aetheris.*", "alerts-aetheris.*"],
  "data_stream": {},
  "priority": 500,
  "template": {
    "settings": {
      "index.lifecycle.name": "aetheris-ilm-policy",
      "index.number_of_shards": 1,
      "index.number_of_replicas": 1,
      "index.codec": "best_compression",
      "index.refresh_interval": "5s"
    },
    "mappings": {
      "properties": {
        "@timestamp": { "type": "date" },
        "client_id": { "type": "keyword" },
        "host": { "type": "keyword" },
        "source_ip": { "type": "ip" },
        "target_user": { "type": "keyword" },
        "endpoint": { "type": "keyword" },
        "status_code": { "type": "integer" },
        "duration_ms": { "type": "float" },
        "level": { "type": "keyword" },
        "severity": { "type": "keyword" },
        "category": { "type": "keyword" },
        "title": { "type": "text", "fields": { "keyword": { "type": "keyword", "ignore_above": 256 } } },
        "message": { "type": "text", "fields": { "keyword": { "type": "keyword", "ignore_above": 512 } } },
        "description": { "type": "text" },
        "remediation": { "type": "text" }
      }
    }
  }
}'
echo ""
echo "✅ Index Template configured for Data Streams."
echo "🎉 Elasticsearch is fully tuned and ready for Aetheris Data Streams!"
