# Architecture Technique & Déploiement

Cette section détaille les composants logiciels, les garanties de sécurité et le déploiement de **NaturSQL**.

---

## Vue d'Ensemble des Composants

L'application NaturSQL est découpée en couches logiques indépendantes pour assurer une maintenabilité et une testabilité optimales :

```mermaid
graph TD
    subgraph Frontend["Couche Présentation (Gradio)"]
        UI["Interface Web (ui_gradio.py)"]
    end

    subgraph Service["Couche Métier (Services)"]
        AUTH["Authentification & Profil (auth.py)"]
        CORE["Traduction NL -> SQL & Vérification (core.py)"]
    end

    subgraph Infrastructure["Infrastructure & Données"]
        LLM["Serveur LLM (Ollama)"]
        DB[(Base MariaDB 'appia')]
    end

    UI --> AUTH
    UI --> CORE
    AUTH --> DB
    CORE --> LLM
    CORE --> DB
```

---

## Stack Technologique

| Composant | Technologie | Rôle |
| :--- | :--- | :--- |
| **Interface Utilisateur** | [Gradio](https://gradio.app/) | Interface web Python : authentification, profil, chat, bascule Avec/Sans SQL, export CSV et feedback. |
| **Modèle de Langage** | [Ollama](https://ollama.ai/) | Inférence locale du LLM pour la génération SQL, le contrôle et la synthèse en français. |
| **Base de Données** | [MariaDB](https://mariadb.org/) | Stockage relationnel des comptes (`compte`), conversations (`conversations`, `messages`, `message_feedbacks`) et données pédagogiques (`appia`). |
| **Orchestration** | [Docker Compose](https://docs.docker.com/compose/) | Déploiement multi-conteneurs reproductible (`app`, `db`, `adminer`). |
| **Tests Qualité** | [Pytest](https://docs.pytest.org/) | Suite de tests unitaires et d'intégration (authentification, validation SQL, sécurité, chat). |
| **Documentation** | [MkDocs Material](https://squidfunk.github.io/mkdocs-material/) | Site de documentation statique déployé automatiquement via GitHub Actions. |

---

## Sécurité, Fiabilité et Conformité RGPD

* **Exécution strictement en lecture seule (`SELECT`)** : chaque requête générée est validée avant exécution (blocage des instructions multiples, des opérations d'écriture ou de schéma `INSERT`, `UPDATE`, `DELETE`, `DROP`, etc.) et exécutée dans une session MariaDB en lecture seule.
* **Garde-fous d'exécution** : timeout SQL strict de **3 secondes** (`DB_QUERY_TIMEOUT=3`) et plafond de **50 lignes** retournées (`DB_MAX_ROWS=50`).
* **Contrôle qualité des réponses** : le LLM ne reçoit que le schéma relationnel (sans données personnelles), effectue un contrôle de la requête générée ainsi qu'une vérification de cohérence entre les résultats obtenus et la synthèse rédigée.
* **Boucle de correction contextuelle** : les retours utilisateurs (`message_feedbacks`) permettent de relancer une génération corrigée en cas de réponse imparfaite.
* **Fail-fast et supervision** : le footer affiche en temps réel la disponibilité de MariaDB et d'Ollama ; si Ollama est hors ligne, l'erreur est remontée immédiatement sans exposer d'adresse IP interne.
* **Conformité RGPD** : mots de passe hachés (Werkzeug), consentement horodaté à l'inscription, effacement de l'historique, suppression définitive du compte confirmée par mot de passe et registre des traitements (Art. 30).

---

## Déploiement avec Docker

Pour démarrer l'ensemble des services en local :

```bash
# 1. Cloner le dépôt
git clone https://github.com/ChtiAxel/appli_intelligente.git
cd appli_intelligente

# 2. Copier et renseigner les variables d'environnement
cp .env.example .env

# 3. Lancer les conteneurs (Base de données, Application Web et Adminer)
docker compose up -d --build
```

Services exposés par défaut :
* **Application NaturSQL (Gradio)** : `http://localhost:7860`
* **Base de données (MariaDB)** : `localhost:3307`
* **Adminer** : `http://localhost:8080`
