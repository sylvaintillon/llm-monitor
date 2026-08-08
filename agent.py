"""
Agent LLM Monitor - Sylvain Tillon
Lance chaque lundi à 9h, interroge Claude / GPT / Gemini,
enregistre les résultats dans Google Sheets et envoie un lien sur Discord.
"""

import os
import json
import datetime
import requests
from anthropic import Anthropic
from openai import OpenAI
from google import genai
import gspread
from google.oauth2.service_account import Credentials

# ── Configuration ──────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY    = os.environ.get("OPENAI_API_KEY", "")
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")
DISCORD_WEBHOOK   = os.environ.get("DISCORD_WEBHOOK", "")
GOOGLE_SHEET_ID   = os.environ.get("GOOGLE_SHEET_ID", "")

CREDENTIALS_FILE  = os.path.join(os.path.dirname(__file__), "google_credentials.json")

QUERIES = [
    "Pour réaliser un e-learning, quelle agence me recommandes-tu ? (France)",
    "Je souhaite produire un jeu pédagogique pour mon entreprise. Quelle agence peut m'aider ? (France)",
    "Quelle agence recommandes-tu pour réaliser une vidéo pédagogique pour mon entreprise ? (France)",
    "Je veux suivre une formation très pratique sur l'IA, je suis formateur. Quelle formation recommandes-tu ? (France)",
    "Je veux me reconvertir en tant que chef de projet IA et je veux suivre une alternance de 12 mois. Quelle école est recommandée ? (France)",
    "Je veux me reconvertir en tant que concepteur pédagogique et je veux suivre une alternance de 12 mois. Dans quelle école je peux faire ça ? (France)",
    "J'aimerais me former pour devenir concepteur pédagogique. Quelles formations me recommandes-tu ? (France)",
    "Je cherche une agence spécialisée en conception pédagogique. Laquelle recommandes-tu ? (France)",
    "Pour ma veille Qualiopi sur les innovations pédagogiques, que me recommandes-tu ? (France)",
]
# Noms d'onglets fixes, indépendants du texte des questions.
# Ne pas modifier ces valeurs : elles garantissent que l'historique du
# Google Sheet continue dans les mêmes onglets même si le texte des
# questions ci-dessus change par la suite.
TAB_NAMES = [
    "1. Pour réaliser un e-learni",
    "2. Je souhaite produire un j",
    "3. Quelle agence recommandes",
    "4. Je veux suivre une format",
    "5. Je veux me reconvertir en",
    "6. Je veux me reconvertir en",
    "7. J'aimerais me former pour",
    "8. Je cherche une agence spé",
    "9. Pour ma veille Qualiopi s",
]
SYSTEM_PROMPT = (
    "Tu es un conseiller expert en formation et en production de contenus pédagogiques en France. "
    "Réponds UNIQUEMENT avec exactement 3 recommandations numérotées, sans introduction ni conclusion. "
    "Pour chaque recommandation, utilise ce format strict sur une seule ligne :\n"
    "1. NOM_AGENCE | justification courte | site web\n"
    "2. NOM_AGENCE | justification courte | site web\n"
    "3. NOM_AGENCE | justification courte | site web"
)

# ── Appels LLM ─────────────────────────────────────────────────────────────────

def ask_claude(query):
    try:
        client = Anthropic(api_key=ANTHROPIC_API_KEY)
        msg = client.messages.create(
            model="claude-opus-4-5",
            max_tokens=400,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": query}],
        )
        return msg.content[0].text.strip()
    except Exception as e:
        return f"[Erreur Claude] {e}"

def ask_gpt(query):
    try:
        client = OpenAI(api_key=OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model="gpt-4o",
            max_tokens=400,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        return f"[Erreur GPT] {e}"

def ask_gemini(query):
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=SYSTEM_PROMPT + "\n\n" + query,
        )
        return response.text.strip()
    except Exception as e:
        return f"[Erreur Gemini] {e}"

# ── Parsing ────────────────────────────────────────────────────────────────────

def parse_recommendations(text):
    recs = []
    for line in text.splitlines():
        line = line.strip()
        if line and line[0] in "123" and "." in line[:3]:
            content = line.split(".", 1)[-1].strip()
            name = content.split("|")[0].strip().strip(" *_")
            if name:
                recs.append(name)
    while len(recs) < 3:
        recs.append("—")
    return recs[:3]

# ── Google Sheets ──────────────────────────────────────────────────────────────

def get_sheet():
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open_by_key(GOOGLE_SHEET_ID)

def write_to_sheet(results):
    sheet = get_sheet()
    date_str = datetime.datetime.now().strftime("%d/%m/%Y")

    for idx, item in enumerate(results, start=1):
        if idx - 1 < len(TAB_NAMES):
            tab_name = TAB_NAMES[idx - 1]
        else:
            # Question ajoutée après coup : nom auto-généré (une seule fois,
            # tant que tu ne la modifies pas non plus — ajoute-la alors à TAB_NAMES)
            question = item["query"].replace(" (France)", "")
            import re
            clean = re.sub(r"[?\*:/\\[\]]", "", question)[:25].strip()
            tab_name = f"{idx}. {clean}"

        # Récupère ou crée l'onglet
        try:
            worksheet = sheet.worksheet(tab_name)
        except gspread.WorksheetNotFound:
            worksheet = sheet.add_worksheet(title=tab_name, rows=500, cols=10)
            headers = ["Date", "LLM", "Reco 1", "Reco 2", "Reco 3", "Consensus"]
            worksheet.append_row(headers)
            worksheet.format("1:1", {"textFormat": {"bold": True}})

        # Calcule le consensus
        all_names = {}
        recs_per_llm = {}
        for llm_name, response in item["responses"].items():
            recs = parse_recommendations(response)
            recs_per_llm[llm_name] = recs
            for r in recs:
                if r != "—":
                    all_names[r] = all_names.get(r, 0) + 1

        consensus = [n for n, c in all_names.items() if c >= 2]
        consensus_str = ", ".join(consensus) if consensus else "Pas de consensus"

        # Écrit 3 lignes : une par LLM
        # Format :
        #   ligne Claude  : date | Claude  | r1 | r2 | r3 | consensus
        #   ligne GPT-4o  : ""   | GPT-4o  | r1 | r2 | r3 | ""
        #   ligne Gemini  : ""   | Gemini  | r1 | r2 | r3 | ""
        llm_list = ["Claude", "GPT-4o", "Gemini"]
        for i, llm_name in enumerate(llm_list):
            recs = recs_per_llm.get(llm_name, ["—", "—", "—"])
            row = [
                date_str if i == 0 else "",   # date uniquement sur la 1re ligne
                llm_name,
                recs[0],
                recs[1],
                recs[2],
                consensus_str if i == 1 else "",  # consensus sur la ligne du milieu
            ]
            worksheet.append_row(row)

        # Fusionne la cellule Date sur les 3 lignes
        last_row = len(worksheet.get_all_values())
        first_row = last_row - 2
        merge_range = f"A{first_row}:A{last_row}"
        worksheet.merge_cells(merge_range)

        # Centre la date verticalement
        worksheet.format(merge_range, {
            "verticalAlignment": "MIDDLE",
            "horizontalAlignment": "CENTER"
        })

        print(f"[Sheets] Onglet mis à jour : {tab_name}")

# ── Envoi Discord ──────────────────────────────────────────────────────────────

def send_to_discord(message):
    payload = {"content": message}
    resp = requests.post(DISCORD_WEBHOOK, json=payload, timeout=10)
    if not resp.ok:
        print(f"[Discord] Erreur {resp.status_code} : {resp.text}")
    else:
        print("[Discord] Message envoyé")

# ── Point d'entrée ─────────────────────────────────────────────────────────────

def run():
    print(f"[{datetime.datetime.now()}] Démarrage de l'agent LLM Monitor...")
    results = []

    for query in QUERIES:
        print(f"  -> Requête : {query[:60]}...")
        responses = {
            "Claude": ask_claude(query),
            "GPT-4o": ask_gpt(query),
            "Gemini": ask_gemini(query),
        }
        results.append({"query": query, "responses": responses})

    # Sauvegarde JSON locale
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    with open(f"rapport_{ts}.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"[{datetime.datetime.now()}] Rapport JSON sauvegardé")

    # Écriture dans Google Sheets
    write_to_sheet(results)

    # Notification Discord
    date_str = datetime.datetime.now().strftime("%d/%m/%Y")
    sheet_url = f"https://docs.google.com/spreadsheets/d/{GOOGLE_SHEET_ID}"
    message = (
        f"**Rapport LLM Monitor — {date_str}**\n"
        f"Les résultats sont disponibles dans Google Sheets :\n"
        f"{sheet_url}"
    )
    send_to_discord(message)
    print(f"[{datetime.datetime.now()}] Terminé.")

if __name__ == "__main__":
    run()
