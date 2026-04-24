# LLM Monitor — Analysez votre GEO avec Claude, GPT et Gemini

Ce projet permet de mesurer votre **GEO (Generative Engine Optimization)** : la visibilité de votre marque, agence ou école dans les réponses des grands modèles de langage (LLM).

Chaque semaine, un script Python interroge automatiquement **Claude, GPT-4o et Gemini** sur une liste de questions définies par vos soins. Les résultats sont enregistrés dans un **Google Sheet** et une notification est envoyée sur **Discord**.

---

## Exemple de cas d'usage

Ce dépôt a été conçu pour surveiller les recommandations d'agences et d'écoles dans le secteur de la formation en France. Vous pouvez l'adapter à n'importe quel secteur : agences web, cabinets de conseil, logiciels SaaS, etc.

---

## Fonctionnement

```
Chaque lundi à 9h
       │
       ▼
  6 questions envoyées aux 3 LLM
  (Claude, GPT-4o, Gemini)
       │
       ▼
  Résultats parsés et structurés
       │
       ├──► Google Sheets (1 onglet par question,
       │                   3 lignes par semaine)
       │
       └──► Discord (notification + lien)
```

---

## Prérequis

- Python 3.10+
- Un compte [Anthropic](https://console.anthropic.com) (clé API Claude)
- Un compte [OpenAI](https://platform.openai.com) (clé API GPT)
- Un compte [Google AI Studio](https://aistudio.google.com) (clé API Gemini)
- Un serveur Discord avec un webhook configuré
- Un compte Google (pour Google Sheets)

---

## Installation

### 1. Cloner le dépôt

```bash
git clone https://github.com/votre-username/llm-monitor.git
cd llm-monitor
```

### 2. Créer un environnement virtuel

```bash
python3 -m venv venv
source venv/bin/activate  # Mac/Linux
# ou
venv\Scripts\activate     # Windows
```

### 3. Installer les dépendances

```bash
pip install -r requirements.txt
```

---

## Configuration

### 4. Clés API LLM

Récupérez vos clés sur les plateformes suivantes :

| LLM | Lien |
|-----|------|
| Claude (Anthropic) | https://console.anthropic.com → API Keys |
| GPT-4o (OpenAI) | https://platform.openai.com → API Keys |
| Gemini (Google) | https://aistudio.google.com → Get API Key |

### 5. Webhook Discord

1. Dans Discord, ouvrez les paramètres du salon cible
2. Onglet **Intégrations** > **Webhooks** > **Nouveau Webhook**
3. Copiez l'URL

### 6. Google Sheets

Cette étape permet d'écrire automatiquement les résultats dans un Google Sheet.

**a. Créer un projet Google Cloud**
1. Allez sur [console.cloud.google.com](https://console.cloud.google.com)
2. Créez un nouveau projet (ex: `llm-monitor`)

**b. Activer l'API Google Sheets**
1. Menu > API et services > Bibliothèque
2. Cherchez "Google Sheets API" et activez-la

**c. Créer un compte de service**
1. Menu > API et services > Identifiants
2. Créer des identifiants > Compte de service
3. Nommez-le `llm-monitor-bot`, rôle : **Éditeur**
4. Dans l'onglet **Clés**, créez une clé JSON
5. Téléchargez le fichier et renommez-le `google_credentials.json`
6. Placez-le à la racine du projet

**d. Créer le Google Sheet**
1. Créez un nouveau classeur sur [sheets.google.com](https://sheets.google.com)
2. Copiez l'ID depuis l'URL : `https://docs.google.com/spreadsheets/d/**VOTRE_ID**/edit`
3. Partagez le classeur avec l'adresse `client_email` du fichier `google_credentials.json` (rôle Éditeur)

### 7. Fichier .env

Créez un fichier `.env` à la racine du projet :

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
GEMINI_API_KEY=AIza...
DISCORD_WEBHOOK=https://discord.com/api/webhooks/...
GOOGLE_SHEET_ID=votre-id-ici
```

---

## Personnaliser les questions

Ouvrez `agent.py` et modifiez la liste `QUERIES` :

```python
QUERIES = [
    "Quelle agence recommandes-tu pour créer un site e-commerce ? (France)",
    "Quel logiciel de gestion de projet recommandes-tu pour une PME ?",
    # Ajoutez vos propres questions...
]
```

Conseil : précisez toujours le pays ou le contexte pour obtenir des réponses pertinentes.

---

## Lancement manuel

```bash
source venv/bin/activate
set -a; source .env; set +a
python3 agent.py
```

---

## Planification automatique

### Mac / Linux (cron)

```bash
crontab -e
```

Ajoutez cette ligne pour un lancement chaque lundi à 9h :

```
0 9 * * 1 cd /chemin/vers/llm-monitor && source venv/bin/activate && set -a && source .env && set +a && python3 agent.py >> logs.txt 2>&1
```

### Windows (Planificateur de tâches)

1. Ouvrez le Planificateur de tâches
2. Créer une tâche de base > Déclencheur : Hebdomadaire, Lundi, 09:00
3. Action : Démarrer un programme
   - Programme : `python`
   - Arguments : `agent.py`
   - Démarrer dans : `C:\chemin\vers\llm-monitor`

---

## Structure du projet

```
llm-monitor/
├── agent.py                  # Script principal
├── requirements.txt          # Dépendances Python
├── .env                      # Clés API (non versionné)
├── google_credentials.json   # Credentials Google (non versionné)
├── logs.txt                  # Logs d'exécution (non versionné)
└── rapport_*.json            # Archives JSON hebdomadaires (non versionnées)
```

---

## Résultat dans Google Sheets

Chaque question dispose de son propre onglet. Une nouvelle entrée est ajoutée chaque semaine :

| Date | LLM | Reco 1 | Reco 2 | Reco 3 | Consensus |
|------|-----|--------|--------|--------|-----------|
| 28/04/2026 | Claude | Agence A | Agence B | Agence C | |
| | GPT-4o | Agence B | Agence D | Agence A | Agence A, B |
| | Gemini | Agence A | Agence E | Agence B | |

---

## Avertissement

[Inférence] Les recommandations produites par les LLM reposent sur leurs données d'entraînement et peuvent varier d'une semaine à l'autre. Cela repose sur des schémas observés. Ces résultats ne constituent pas un classement objectif.

---

## Licence

MIT
