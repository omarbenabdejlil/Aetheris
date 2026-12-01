

---

## 9. Artifact Hub & Public Helm Repository

Aetheris Helm Charts are officially structured and packaged for publication on **[Artifact Hub](https://artifacthub.io/)**.

### A. Repository Index & Structure
- **Chart Index URL :** `https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts/index.yaml`
- **Metadata Verification File :** `artifacthub-repo.yml` (lié à votre Repository ID Artifact Hub)

### B. Packaged Charts Available

| Chart | Version | Rôle | Lien Archive |
| :--- | :--- | :--- | :--- |
| **`aetheris-agent`** | `1.2.0` | Collecteur Edge client (DaemonSet / Sidecar) | [aetheris-agent-1.2.0.tgz](https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts/aetheris-agent-1.2.0.tgz) |
| **`aetheris-server`** | `1.3.0` | Plateforme centrale (Engine API, Web Console, PostgreSQL) | [aetheris-server-1.3.0.tgz](https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts/aetheris-server-1.3.0.tgz) |

### C. Installation directe via Helm Client

```bash
# 1. Ajouter le repository Helm Aetheris
helm repo add aetheris https://raw.githubusercontent.com/omarbenabdejlil/Aetheris/main/docs/charts
helm repo update

# 2. Rechercher les charts Aetheris
helm search repo aetheris

# 3. Déployer l'agent edge sur un cluster client
helm install my-agent aetheris/aetheris-agent \
  --namespace aetheris-system \
  --create-namespace \
  --set aetheris.endpoint="https://es.ismailsaghraoui.com/api/v1/telemetry/batch" \
  --set aetheris.clientId="client-nom-corp"
```
