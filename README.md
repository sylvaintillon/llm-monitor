# LLM Monitor

Un agent qui mesure chaque semaine la place d'une marque dans les recommandations de Claude, GPT et Gemini (GEO, Generative Engine Optimization). Il pose les mêmes questions aux trois LLM, sans puis avec recherche web, plusieurs fois chacune, et range les réponses dans un Google Sheet qui calcule un tableau de bord.

## Ce que fait l'agent

1. Il lit vos prompts dans l'onglet `Prompts` du Sheet (un prompt par ligne, avec la marque à suivre).
2. Il lance 5 tirages sans recherche web et 5 avec recherche web, pour chaque prompt et chaque LLM.
3. Un tirage en échec (erreur d'API, ou recherche web qui ne s'est pas déclenchée) est relancé automatiquement, deux fois au plus.
4. Il ajoute les tirages dans l'onglet `Tirages bruts` (colonnes A à L) et prévient sur Discord.
5. Le tableau de bord se met à jour tout seul, par formules.

## Le Sheet

| Onglet | Rôle |
|---|---|
| Tableau de bord | Position, présence et évolution par prompt et par LLM, avec choix de la semaine et de la période de comparaison (1 semaine, 4 semaines, 3 mois, 6 mois), plus les 3 marques les plus citées |
| Prompts | Votre configuration : prompts, marque suivie, variantes du nom (expression régulière) |
| Calculs, Marques, Synthèse hebdo | Formules de calcul, à ne pas modifier |
| Tirages bruts | Une ligne par tirage. L'agent écrit en A à L, les colonnes M à S sont des formules |

Définitions : la position est le rang moyen de la marque dans le top 3 quand elle est citée. La présence est la part des tirages valides où elle apparaît. Avec 5 tirages, un seul tirage pèse 20 points de présence, donc une variation de moins de 20 points est affichée « ≈ stable ».

Le format des colonnes de l'onglet `Tirages bruts` : Date (texte jj/mm/aaaa), Mode, Question, LLM, Tirage, Reco 1, Reco 2, Reco 3, Statut (OK, Sans recherche effective ou Erreur), Recherches lancées, Sources (domaines), Réponse brute. Ne mettez pas la colonne M (date calculée) au format date : les formules du tableau de bord comparent des numéros de série.

## Installation

1. Python 3.9 ou plus, puis `pip install -r requirements.txt` dans un environnement virtuel.
2. Copiez le Google Sheet modèle (onglets ci-dessus) et partagez-le, en éditeur, avec l'adresse `client_email` de votre compte de service Google Cloud.
3. Placez le fichier de clés du compte de service dans le dossier, sous le nom `google_credentials.json`.
4. Créez un fichier `.env` :

```
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
GEMINI_API_KEY=...
DISCORD_WEBHOOK=...
GOOGLE_SHEET_ID=...
```

Ne publiez jamais `.env` ni `google_credentials.json` (ils sont dans `.gitignore`).

## Lancement

```
source venv/bin/activate
set -a && source .env && set +a
python3 agent.py --test      # 1 prompt, 1 tirage par mode et par LLM, rien n'est écrit
python3 agent.py --dry-run   # lancement complet sans écriture
python3 agent.py             # lancement réel
```

Options : `--llm Claude` (un seul LLM, au choix Claude, GPT-4o ou Gemini), `--force` (second passage le même jour).

Exemple de cron, chaque lundi à 9 h :

```
0 9 * * 1 cd /chemin/vers/llm_monitor && source venv/bin/activate && set -a && source .env && set +a && python3 agent.py >> logs.txt 2>&1
```

## Points à vérifier

La recherche web s'appelle différemment chez chaque éditeur et ces appels évoluent. Lancez `--test` avant le premier vrai passage. Si une erreur apparaît, comparez avec la documentation actuelle de chaque SDK (outil `web_search` d'Anthropic, API Responses d'OpenAI, ancrage Google Search de Gemini). Chez OpenAI, la recherche est forcée par `tool_choice` : sans ce paramètre, GPT-4o répond souvent de mémoire.

Les modèles sont réglables par variables d'environnement : `CLAUDE_MODEL`, `GPT_MODEL`, `GEMINI_MODEL`.

## Coût

Un passage complet fait 9 prompts × 3 LLM × 10 tirages, soit 270 appels, dont 135 avec recherche web. Les appels avec recherche web coûtent davantage. Vérifiez les tarifs actuels de chaque éditeur avant de lancer.
