# Guide d'installation et de planification

Ce guide complète le README : installation pas à pas et lancement automatique chaque lundi.

## 1. Prérequis

- Python 3.9 ou plus
- Un environnement virtuel : `python3 -m venv venv && source venv/bin/activate`
- `pip install -r requirements.txt`

## 2. Variables d'environnement

Créez un fichier `.env` dans le dossier du projet :

```bash
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
GEMINI_API_KEY=AIza...
DISCORD_WEBHOOK=https://discord.com/api/webhooks/VOTRE_ID/VOTRE_TOKEN
GOOGLE_SHEET_ID=identifiant-de-votre-sheet
```

L'identifiant du Sheet est la partie de l'adresse située entre `/d/` et `/edit`.

### Obtenir le webhook Discord
1. Dans Discord, allez dans les paramètres du salon cible
2. Onglet "Intégrations" > "Webhooks" > "Nouveau Webhook"
3. Copiez l'URL et collez-la dans DISCORD_WEBHOOK

### Accès au Google Sheet
1. Dans Google Cloud, créez un compte de service et téléchargez sa clé JSON sous le nom `google_credentials.json`, dans le dossier du projet.
2. Partagez votre Sheet avec l'adresse `client_email` de ce fichier, en éditeur. Sans cela, l'agent s'arrête sur une erreur 403.

## 3. Test manuel

```bash
source venv/bin/activate
set -a && source .env && set +a
python3 agent.py --test
```

Le test n'écrit rien dans le Sheet. Il affiche une ligne par tirage avec son statut. Passez ensuite à `python3 agent.py`.

## 4. Planification automatique (tous les lundis à 9h)

### macOS / Linux (cron)

```bash
crontab -e
```

Ajoutez cette ligne en remplaçant le chemin par celui de votre dossier :

```
0 9 * * 1 cd /chemin/vers/llm_monitor && source venv/bin/activate && set -a && source .env && set +a && python3 agent.py >> logs.txt 2>&1
```

Sur Mac, l'ordinateur doit être allumé à l'heure prévue, car cron ne réveille pas une machine en veille.

### Windows (Planificateur de tâches)

1. Ouvrez le Planificateur de tâches
2. "Créer une tâche de base"
3. Déclencheur : Hebdomadaire, Lundi, 09:00
4. Action : Démarrer un programme
   - Programme : `python`
   - Arguments : `C:\chemin\vers\llm_monitor\agent.py`
   - Démarrer dans : `C:\chemin\vers\llm_monitor`
5. Dans l'onglet "Conditions", décochez "Démarrer seulement si l'ordinateur est branché"

Pour les variables d'environnement sous Windows, ajoutez-les dans
Panneau de configuration > Système > Variables d'environnement.

## 5. Fichiers générés

Chaque exécution complète enregistre un fichier `tirages_YYYYMMDD_HHMM.json` dans le dossier
(les réponses brutes de la semaine), utile comme archive locale. Ces fichiers ne sont pas publiés sur GitHub.
