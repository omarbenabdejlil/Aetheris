<p align="center">
  <img src="docs/assets/aetheris.png" alt="Aetheris Engine Logo" width="180"/>
</p>

<h1 align="center">Aetheris Sentinel Platform (v1.3.0)</h1>

<p align="center">
  <strong>Unified AI-Native Telemetry & Threat Anomaly Engine</strong><br/>
  <em>Multi-Tenant Observability with Elasticsearch Data Streams, PostgreSQL RBAC Admission & Cryptographic Licensing</em>
</p>

<p align="center">
  <a href="#"><img src="https://img.shields.io/badge/Architecture-Zero--Trust-00C853.svg" alt="Architecture: Zero-Trust"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Storage-Elasticsearch%20DataStreams-purple.svg" alt="Storage"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Database-PostgreSQL%20Multi--Tenant-blue.svg" alt="Database"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Licensing-Cryptographic%20HMAC-gold.svg" alt="Licensing"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Packaging-Helm%20v3%20%7C%20Artifact%20Hub-orange.svg" alt="Packaging"/></a>
  <a href="#"><img src="https://img.shields.io/badge/Status-Production--Ready-brightgreen.svg" alt="Status"/></a>
</p>

---

## Sommaire

1. [Présentation Générale & Proposition de Valeur](#1-présentation-générale--proposition-de-valeur)
2. [Architecture Globale du Système](#2-architecture-globale-du-système)
3. [Format de Configuration Unifiée (`aetheris.yaml` + `.env`)](#3-format-de-configuration-unifiée-aetherisyaml--env)
4. [Bonnes Pratiques Elasticsearch : Data Streams & ILM](#4-bonnes-pratiques-elasticsearch--data-streams--ilm)
5. [Moteur de Licences Cryptographiques (Style Elastic)](#5-moteur-de-licences-cryptographiques-style-elastic)
6. [Portail Web Multi-Tenant (OpenStack Horizon Style)](#6-portail-web-multi-tenant-openstack-horizon-style)
7. [Démarrage Rapide & Démonstration Live (Attaque & Détection)](#7-démarrage-rapide--démonstration-live-attaque--détection)
8. [Déploiement chez les Clients (Helm DaemonSet, Sidecar, VM Linux)](#8-déploiement-chez-les-clients-helm-daemonset-sidecar-vm-linux)
9. [Déploiement Production dans les Règles de l'Art](#9-déploiement-production-dans-les-règles-de-lart)
10. [Publication Artifact Hub & Dépôt Public Helm](#10-publication-artifact-hub--dépôt-public-helm)

---

## 1. Présentation Générale & Proposition de Valeur

Traditionnellement, les outils de supervision sont fragmentés : logs dans un outil, métriques dans un autre, et règles de sécurité déclenchées *après* les incidents.

**Aetheris unifie l'ensemble de la chaîne :**
* **Agent Edge Durci (Anti-Reverse) :** Binaire Go statique compilé sans symboles (`-trimpath -ldflags="-s -w -buildid="`), protégeant le code propriétaire sur les machines clientes.
* **Corrélation Temps Réel :** Analyse croisée des métriques de performance (latences P95/P99) et des événements de sécurité (authentifications, brute-force, crash-loops).
* **Admission & Multi-Tenancy PostgreSQL :** Contrôle d'accès strict validant chaque nœud client avant indexation dans les flux.
* **Elasticsearch Data Streams (FinOps) :** Sharding optimisé (1 shard primaire par flux) et compression `best_compression` réduisant l'espace disque de 40%.
* **Licences Cryptographiques Scellées :** Format de licence professionnel avec signature HMAC inviolable et prolongation dynamique de la durée.
* **Alerting Multi-Canaux :** Notifications formatées directes vers **Microsoft Teams, Slack, Discord** et Webhooks génériques.

---

## 2. Architecture Globale du Système

```mermaid
flowchart TD
    subgraph Config["Couche Configuration Déclarative"]
        YAML["📄 aetheris.yaml\n(Topologie & Endpoints)"]
        ENV["🔒 .env\n(Secrets & Identifiants)"]
    end

    subgraph Edge["Infrastructure Client (Edge Non-Intrusif)"]
        APP["Applications Workloads"] -->|Stdout / Logs Applicatifs| AGENT["Aetheris Agent\n(Binaire Go Durci)"]
        SYS["Logs Système (/var/log/secure)"] -->|File Watcher| AGENT
        METRICS["Métriques Machine"] -->|Auditd & Procfs| AGENT
    end

    subgraph Transport["Couche Transport Sécurisée"]
        AGENT -->|HTTPS Batch POST + Token HMAC| INGEST["Ingestion API (/api/v1/telemetry/batch)"]
    end

    subgraph Aetheris_Core["Cœur Aetheris Platform"]
        YAML -.->|Paramètres| INGEST
        ENV -.->|Secrets| INGEST
        
        INGEST --> ADMISSION{"Contrôle d'Admission PG\n(Client & Licence Valides ?)"}
        ADMISSION -->|Non| DROP["🚫 Rejeté & Audité"]
        ADMISSION -->|Oui| BUFFER["Buffer Asynchrone en Mémoire"]
        
        BUFFER --> ANALYZER["Moteur d'Analyse Prédictif"]
        
        subgraph Detectors["Modules de Détection Temps Réel"]
            D1["Détecteur Brute Force\n(Token Bucket 30s)"]
            D2["Dérive de Latence\n(Médiane & P95/P99)"]
            D3["Pics d'Erreurs 5xx\n(Crash Loops & Panics)"]
        end

        ANALYZER --> D1
        ANALYZER --> D2
        ANALYZER --> D3

        D1 --> DISPATCHER["Routeur d'Alertes"]
        D2 --> DISPATCHER
        D3 --> DISPATCHER
        
        BUFFER -->|Bulk Async Non-Bloquant| ES_DS[("Elasticsearch Data Streams\n(logs-aetheris.*)\nILM Automatisé")]
        D1 -.->|Index Alert Event| ES_DS
        D2 -.->|Index Alert Event| ES_DS
        D3 -.->|Index Alert Event| ES_DS
    end

    subgraph Customer_Channels["Canaux de Notification Client"]
        DISPATCHER -->|Adaptive Cards| TEAMS["Microsoft Teams"]
        DISPATCHER -->|Interactive Blocks| SLACK["Slack"]
        DISPATCHER -->|Rich Embeds| DISCORD["Discord"]
        DISPATCHER -->|Payload JSON| WEBHOOK["SIEM / Webhook Générique"]
    end
```

---

## 3. Format de Configuration Unifiée (`aetheris.yaml` + `.env`)

Aetheris centralise tous les endpoints dans un fichier unique, clair et versionné :

```yaml
version: "1.1"

server:
  host: "0.0.0.0"
  port: 8088
  api_prefix: "/api/v1"

client:
  id: "conf-demo-corp"
  name: "Conference Demo Enterprise"

storage:
  postgres:
    enabled: true
    url: "postgresql://postgres:postgres@localhost:5432/aetheris_db"
  elasticsearch:
    enabled: true
    url: "https://es.ismailsaghraoui.com"
    verify_tls: false
    auth:
      type: "basic"
      username: "aetheris"
      password: "" # Chargé de manière sécurisée via .env (ELASTIC_PASSWORD)
    ilm:
      policy_name: "aetheris-ilm-policy"
      max_primary_shard_size: "30gb"
      max_age: "7d"
      max_docs: 20000000
    sharding:
      primary_shards: 1
      replicas: 1
      codec: "best_compression"

channels:
  teams:
    enabled: true
    webhook_url: "https://tender-nebula-77.webhook.cool"
  slack:
    enabled: true
    webhook_url: "https://tender-nebula-77.webhook.cool"
  discord:
    enabled: true
    webhook_url: "https://tender-nebula-77.webhook.cool"

detectors:
  brute_force:
    failure_threshold: 5
    window_seconds: 30
  latency_drift:
    baseline_window: 50
    anomaly_multiplier: 2.5
    min_threshold_ms: 500.0
  error_spike:
    error_threshold: 4
    window_seconds: 20
```

> **Sécurité Git :** Le fichier `.env` contenant les mots de passe réels est strictement ignoré par `.gitignore` :
> ```bash
> ELASTICSEARCH_URL=https://es.ismailsaghraoui.com
> ELASTIC_USER=aetheris
> ELASTIC_PASSWORD="mot_de_passe"
> ELASTIC_VERIFY_TLS=false
> POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/aetheris_db
> ```

---

## 4. Bonnes Pratiques Elasticsearch : Data Streams & ILM

Aetheris configure automatiquement le cluster avec les règles d'or recommandées par Elastic :

1. **Composable Index Template (`aetheris-telemetry-template`) :**
   * Capture : `logs-aetheris.*` (télémétrie brute) et `alerts-aetheris.*` (incidents corrélés).
   * Mode natif : `{ "data_stream": {} }` (append-only sans gestion d'alias manuelle).
   * **Règle de Sharding :** **1 seul primary shard** par flux client pour éviter l'anti-pattern de sur-sharding de la JVM.
   * **Algorithme de Compression :** `index.codec: best_compression` (DEFLATE).

2. **Cycle de Vie Automatisé (ILM Policy `aetheris-ilm-policy`) :**
   * **Phase Hot :** Écriture temps réel. Rollover dès que le shard atteint **30 Go**, **20 000 000 de documents** ou **7 jours**.
   * **Phase Warm (J+7) :** Force merge à **1 seul segment** (`max_num_segments: 1`) pour compacter la mémoire vive.
   * **Phase Cold (J+30) :** Réduction de la priorité mémoire.
   * **Phase Delete (J+90) :** Purge automatique sans intervention humaine.

---

## 5. Moteur de Licences Cryptographiques (Style Elastic)

Les licences Aetheris adoptent une architecture identique aux licences Enterprise d'Elasticsearch :

* **Format du Jeton Scellé :**
  ```text
  AETH-V1.<Base64URL_Payload>.<Signature_HMAC_SHA256>
  ```
* **Contenu du document de licence :**
  ```json
  {
    "uid": "aeth-lic-3db4f057-c959-4b16-9187-188503e88d28",
    "type": "enterprise",
    "issued_to": "client-banque",
    "organization": "Banque Populaire",
    "issuer": "Aetheris Sentinel Global Licensing Authority",
    "issue_date_in_millis": 1796123495913,
    "expiry_date_in_millis": 1827659495913,
    "max_nodes": 50,
    "features": ["threat_detection", "data_streams", "ilm_automation", "multi_channel_alerts", "predictive_ml"],
    "signature": "b0fe02872e084bb51b2923b7decb07de9aa9d1013b5dc51ea873e30b2d6e116c"
  }
  ```
* **Inviolabilité :** Toute modification de la date d'expiration ou de l'ID client invalide mathématiquement la signature HMAC.
* **Extension Dynamique :** L'administrateur peut prolonger n'importe quelle licence en 1 clic (`+30 Jours`, `+1 An`) depuis la console sans coupure de service.

---

## 6. Portail Web Multi-Tenant (OpenStack Horizon Style)

L'interface web accessible sur `http://localhost:8088/dashboard` s'adapte automatiquement selon le profil de l'utilisateur connecté :

### A. Vue Administrateur (`admin`)
* Vue globale de l'ingestion et de tous les flux clients.
* Tableau de bord complet des alertes corrélées.
* Statut en temps réel du cluster Elasticsearch et de la base PostgreSQL.
* Module de génération de licences et d'autorisation des nouveaux clients.

### B. Vue Portail Client Dédié (`client-<client_id>`)
* **Isolation Étanche :** Le client ne voit **que ses propres alertes de sécurité**.
* **Onglet « Ma Licence & Quota » :** Affiche le niveau de licence (`ENTERPRISE`), les jours restants, le quota d'agents autorisés et la signature officielle.
* Tous les outils d'administration et les données des autres clients lui sont strictement masqués.

---

## 7. Démarrage Rapide & Démonstration Live (Attaque & Détection)

### 1. Démarrer la base PostgreSQL locale
```bash
docker compose up -d
```

### 2. Démarrer le moteur Aetheris
```bash
cd /home/u268710/aetheris
python3 -m uvicorn app.main:app --app-dir engine --host 0.0.0.0 --port 8088
```

### 3. Exécuter la démonstration d'attaque & détection
Dans un second terminal :
```bash
cd /home/u268710/aetheris/demo
./simulate_attack.sh
```

Le script exécute en direct :
1. Une attaque par **Brute-Force d'identifiants** (5 échecs consécutifs &rarr; alerte `CRITICAL` immédiate).
2. Une **dégradation de performance** (latence anormale de 1850ms vs baseline de 85ms &rarr; alerte `HIGH`).
3. L'indexation instantanée dans les Data Streams Elasticsearch et la notification sur le webhook.

---

## 8. Déploiement chez les Clients (Helm DaemonSet, Sidecar, VM Linux)

### Mode 1 : Kubernetes DaemonSet (Recommandé - Collecte Cluster-Wide)
Déploie un agent par worker node pour intercepter tous les logs dans `/var/log/pods` sans toucher aux applications :

```bash
helm install aetheris-agent ./deploy/helm/aetheris-agent \
  --namespace aetheris-system \
  --create-namespace \
  --set aetheris.endpoint="https://api.aetheris.io/api/v1/telemetry/batch" \
  --set aetheris.clientId="client-nom-corp" \
  --set aetheris.apiKey="aeth_token_secret"
```

### Mode 2 : Kubernetes Sidecar (Isolé sur un Microservice)
Pour auditer un pod applicatif précis via un volume partagé :

```bash
helm install aetheris-agent ./deploy/helm/aetheris-agent \
  --namespace my-app-ns \
  --set mode=sidecar \
  --set sidecar.logPath="/var/log/app/access.log"
```

### Mode 3 : Machine Virtuelle Linux / Bare Metal (systemd)
Installation du binaire statique durci en une ligne de commande :

```bash
sudo ./deploy/vm/install.sh "client-nom-corp" "https://api.aetheris.io/api/v1/telemetry/batch" "/var/log/auth.log"
```

---

## 9. Déploiement Production dans les Règles de l'Art

```mermaid
flowchart LR
    subgraph Edge_Zone["1. Zone Edge (Clients)"]
        K8S_AGENT["Helm Agent\n(DaemonSet / Sidecar)"]
        VM_AGENT["Agent Systemd\n(Binaire Statique)"]
    end

    subgraph Ingress_Zone["2. Zone Ingress & WAF (DMZ)"]
        LB["Load Balancer Cloud\n(AWS ALB / Cloudflare WAF)"]
        INGRESS["Ingress Controller\n(Terminaison TLS 1.3)"]
    end

    subgraph Core_Zone["3. Zone Core Aetheris"]
        APP1["Pod Aetheris 1\n(Stateless API)"]
        APP2["Pod Aetheris 2\n(Stateless API)"]
    end

    subgraph Data_Zone["4. Zone Données & Persistance Privée"]
        PG[("PostgreSQL 15+ HA\n(Multi-Tenant Tenant-ID)")]
        ES[("Elasticsearch 8+/9+\nCluster Data Streams")]
    end

    K8S_AGENT -->|HTTPS 443| LB
    VM_AGENT -->|HTTPS 443| LB
    LB --> INGRESS
    INGRESS --> APP1
    INGRESS --> APP2
    APP1 --> PG
    APP2 --> PG
    APP1 --> ES
    APP2 --> ES
```

### Principes d'Ingénierie de Production :
* **Base de données Multi-Tenant avec Isolation par Tenant ID :** Une seule instance PostgreSQL gère tous les clients avec étanchéité logique (rentabilité FinOps et maintenance simplifiée).
* **Déploiement Complet via Helm Server :** Le dossier `deploy/helm/aetheris-server/` orchestre le moteur, PostgreSQL et l'Ingress TLS en une seule commande :
  ```bash
  helm install aetheris-server ./deploy/helm/aetheris-server \
    --namespace aetheris-core \
    --create-namespace \
    --set ingress.hosts[0].host="console.aetheris.io" \
    --set elasticsearch.url="https://es.ismailsaghraoui.com"
  ```
* **Sécurité Réseau Zero-Trust :** Seul le port 443 de l'Ingress est exposé publiquement ; PostgreSQL et Elasticsearch sont isolés dans des réseaux privés protégés.

---

## 10. Publication Artifact Hub & Dépôt Public Helm

Les charts Aetheris sont officiellement structurés et packagés pour être indexés sur **[Artifact Hub](https://artifacthub.io/)**.

### A. Structure des Métadonnées & Vérification
* **Fichier de vérification éditeur :** `artifacthub-repo.yml` contenant votre Repository ID Artifact Hub officiel.
* **Index du Dépôt Helm :** `docs/charts/index.yaml` pointant vers les archives GitHub Releases / raw.

### B. Packages Helm Disponibles

| Nom du Chart | Version | Rôle | Archive Packagée |
| :--- | :--- | :--- | :--- |
| **`aetheris-agent`** | `1.2.0` | Collecteur Edge client (DaemonSet / Sidecar) | [aetheris-agent-1.2.0.tgz](https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts/aetheris-agent-1.2.0.tgz) |
| **`aetheris-server`** | `1.3.0` | Plateforme centrale (Engine API, Web Console, PostgreSQL) | [aetheris-server-1.3.0.tgz](https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts/aetheris-server-1.3.0.tgz) |

### C. Ajout et Utilisation du Dépôt Helm Public

```bash
# 1. Ajouter le repository Helm officiel
helm repo add aetheris https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts
helm repo update

# 2. Rechercher les paquets disponibles
helm search repo aetheris

# 3. Installer l'agent sur n'importe quel cluster client
helm install my-agent aetheris/aetheris-agent \
  --namespace aetheris-system \
  --create-namespace \
  --set aetheris.endpoint="https://api.aetheris.io/api/v1/telemetry/batch" \
  --set aetheris.clientId="client-nom-corp"
```
EOF
