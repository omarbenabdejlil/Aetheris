from typing import Dict, Any

def get_aetheris_ilm_policy() -> Dict[str, Any]:
    """
    Production-grade Index Lifecycle Management (ILM) Policy for Aetheris Data Streams:
    - Hot Phase: Fast NVMe storage, rollover when primary shard reaches 30GB or 7 days or 20M docs.
    - Warm Phase: Moved after 7 days, read-only, force merged to 1 segment to shrink disk footprint.
    - Cold Phase: Moved after 30 days to cost-efficient tier.
    - Delete Phase: Automatic cleanup after 90 days.
    """
    return {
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
                        "set_priority": {
                            "priority": 100
                        }
                    }
                },
                "warm": {
                    "min_age": "7d",
                    "actions": {
                        "forcemerge": {
                            "max_num_segments": 1
                        },
                        "set_priority": {
                            "priority": 50
                        }
                    }
                },
                "cold": {
                    "min_age": "30d",
                    "actions": {
                        "set_priority": {
                            "priority": 20
                        }
                    }
                },
                "delete": {
                    "min_age": "90d",
                    "actions": {
                        "delete": {
                            "delete_searchable_snapshot": True
                        }
                    }
                }
            }
        }
    }


def get_aetheris_index_template(ilm_policy_name: str = "aetheris-ilm-policy") -> Dict[str, Any]:
    """
    Index Template configured for Data Streams with ECS-compliant mappings:
    - index_patterns: logs-aetheris.*, alerts-aetheris.*
    - data_stream: {} enables automatic append-only routing
    - Sharding best practice: 1 primary shard for optimal Lucene segment consolidation
    - Compression: best_compression (DEFLATE algorithm) to save up to 40% disk space
    """
    return {
        "index_patterns": [
            "logs-aetheris.*",
            "alerts-aetheris.*"
        ],
        "data_stream": {},
        "priority": 500,
        "template": {
            "settings": {
                "index.lifecycle.name": ilm_policy_name,
                "index.number_of_shards": 1,
                "index.number_of_replicas": 1,
                "index.codec": "best_compression",
                "index.refresh_interval": "5s"
            },
            "mappings": {
                "properties": {
                    "@timestamp": {
                        "type": "date"
                    },
                    "client_id": {
                        "type": "keyword"
                    },
                    "host": {
                        "type": "keyword"
                    },
                    "source_ip": {
                        "type": "ip"
                    },
                    "target_user": {
                        "type": "keyword"
                    },
                    "endpoint": {
                        "type": "keyword"
                    },
                    "status_code": {
                        "type": "integer"
                    },
                    "duration_ms": {
                        "type": "float"
                    },
                    "level": {
                        "type": "keyword"
                    },
                    "severity": {
                        "type": "keyword"
                    },
                    "category": {
                        "type": "keyword"
                    },
                    "title": {
                        "type": "text",
                        "fields": {
                            "keyword": {
                                "type": "keyword",
                                "ignore_above": 256
                            }
                        }
                    },
                    "message": {
                        "type": "text",
                        "fields": {
                            "keyword": {
                                "type": "keyword",
                                "ignore_above": 512
                            }
                        }
                    },
                    "description": {
                        "type": "text"
                    },
                    "remediation": {
                        "type": "text"
                    },
                    "metadata": {
                        "type": "object",
                        "dynamic": True
                    }
                }
            }
        }
    }
