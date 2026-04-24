# Guide d'installation et de planification
# Agent LLM Monitor - Sylvain Tillon

## 1. Prérequis

- Python 3.10+
- pip

## 2. Installation des dépendances

```bash
cd llm_monitor
pip install -r requirements.txt
```

## 3. Variables d'environnement

Créez un fichier `.env` ou exportez ces variables dans votre shell :

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export OPENAI_API_KEY="sk-..."
export GEMINI_API_KEY="AIza..."
export DISCORD_WEBHOOK="https://discord.com/api/webhooks/VOTRE_ID/VOTRE_TOKEN"
```

### Obtenir le webhook Discord
1. Dans Discord, allez dans les paramètres du salon cible
2. Onglet "Intégrations" > "Webhooks" > "Nouveau Webhook"
3. Copiez l'URL et collez-la dans DISCORD_WEBHOOK

## 4. Test manuel

```bash
python agent.py
```

## 5. Planification automatique (tous les lundis à 8h)

### macOS / Linux (cron)

```bash
crontab -e
```

Ajoutez cette ligne :

```
0 8 * * 1 cd /chemin/vers/llm_monitor && /usr/bin/python3 agent.py >> logs.txt 2>&1
```

Remplacez `/chemin/vers/llm_monitor` par le chemin réel du dossier.
Vérifiez le chemin de python3 avec `which python3`.

Si vous utilisez un fichier `.env`, utilisez plutôt :

```
0 8 * * 1 cd /chemin/vers/llm_monitor && bash -c 'set -a; source .env; set +a; python3 agent.py' >> logs.txt 2>&1
```

### Windows (Planificateur de tâches)

1. Ouvrez le Planificateur de tâches
2. "Créer une tâche de base"
3. Déclencheur : Hebdomadaire, Lundi, 08:00
4. Action : Démarrer un programme
   - Programme : `python`
   - Arguments : `C:\chemin\vers\llm_monitor\agent.py`
   - Démarrer dans : `C:\chemin\vers\llm_monitor`
5. Dans l'onglet "Conditions", décochez "Démarrer seulement si l'ordinateur est branché"

Pour les variables d'environnement sous Windows, ajoutez-les dans
Panneau de configuration > Système > Variables d'environnement.

## 6. Fichiers générés

Chaque exécution crée un fichier `rapport_YYYYMMDD_HHMM.json` dans le dossier,
utile pour archiver et analyser l'évolution des recommandations dans le temps.
