"""
LLM Monitor v2 - Sylvain Tillon

Chaque lundi, interroge Claude, GPT et Gemini avec les prompts de l'onglet "Prompts"
du Google Sheet, sans puis avec recherche web, plusieurs tirages par cas.
Les tirages bruts sont ajoutés dans l'onglet "Tirages bruts" (colonnes A à L).
Le tableau de bord se calcule tout seul dans le Sheet, avec des formules.

Usage :
  python3 agent.py                 lancement complet (cron du lundi)
  python3 agent.py --test          1 prompt, 1 tirage par mode et par LLM, rien n'est écrit
  python3 agent.py --dry-run       lancement complet, rien n'est écrit dans le Sheet ni sur Discord
  python3 agent.py --llm Claude    limite à un LLM (Claude, GPT-4o ou Gemini)
  python3 agent.py --force         autorise un second passage le même jour

IMPORTANT : la syntaxe des outils de recherche web (section "Appels LLM") est écrite
d'après la documentation de chaque éditeur. Elle a été validée avec --test le 21/12/2026,
mais ces API évoluent : en cas d'erreur, comparer avec la documentation actuelle des SDK.
"""

import warnings

# Avertissements sans conséquence (Python 3.9 en fin de vie, OpenSSL du Mac) : masqués
# avant l'import des bibliothèques concernées.
warnings.filterwarnings("ignore", category=FutureWarning)
warnings.filterwarnings("ignore", message=".*urllib3 v2 only supports OpenSSL.*")

import argparse
import datetime
import json
import logging
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import gspread
import requests
from anthropic import Anthropic
from google import genai
from google.genai import types
from google.oauth2.service_account import Credentials
from openai import OpenAI

# ── Configuration ──────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
DISCORD_WEBHOOK = os.environ.get("DISCORD_WEBHOOK", "")
GOOGLE_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, "google_credentials.json")

# Gemini signale "non-text parts (thought_signature)" à chaque réponse : sans effet sur le texte.
logging.getLogger("google_genai.types").setLevel(logging.ERROR)

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-4-5")
GPT_MODEL = os.environ.get("GPT_MODEL", "gpt-4o")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

N_DRAWS_PLAIN = 5      # tirages par prompt et par LLM, sans recherche web
N_DRAWS_SEARCH = 5     # tirages par prompt et par LLM, avec recherche web
RETRY_ROUNDS = 2       # passes supplémentaires pour relancer les tirages en échec
CALL_ATTEMPTS = 2      # tentatives immédiates pour un même appel
MAX_WORKERS = 6

TAB_PROMPTS = "Prompts"
TAB_RAW = "Tirages bruts"
LLM_NAMES = ["GPT-4o", "Claude", "Gemini"]
MODE_PLAIN = "Sans recherche"
MODE_SEARCH = "Avec recherche web"
RAW_COLUMNS = 12  # A à L

SYSTEM_PROMPT = (
    "Tu es un conseiller expert en formation et en production de contenus pédagogiques en France. "
    "Réponds UNIQUEMENT avec exactement 3 recommandations numérotées, sans introduction ni conclusion. "
    "Pour chaque recommandation, utilise ce format strict sur une seule ligne :\n"
    "1. NOM_AGENCE | justification courte | site web\n"
    "2. NOM_AGENCE | justification courte | site web\n"
    "3. NOM_AGENCE | justification courte | site web"
)


class LLMResult:
    """Réponse d'un LLM : texte, nombre de recherches lancées, domaines des sources."""

    def __init__(self, text, searches=0, sources=None):
        self.text = (text or "").strip()
        self.searches = searches
        self.sources = sources or []


# ── Appels LLM ─────────────────────────────────────────────────────────────────
# Sans recherche web : appels simples.
# Avec recherche web : syntaxe à vérifier dans la documentation actuelle (voir en-tête).

def domain_of(url):
    host = urlparse(url or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host


def claude_plain(query):
    client = Anthropic(api_key=ANTHROPIC_API_KEY)
    msg = client.messages.create(
        model=CLAUDE_MODEL, max_tokens=400, system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": query}],
    )
    return LLMResult("".join(b.text for b in msg.content if b.type == "text"))


def claude_search(query):
    # Outil serveur de recherche web d'Anthropic ("web_search_20250305").
    client = Anthropic(api_key=ANTHROPIC_API_KEY)
    msg = client.messages.create(
        model=CLAUDE_MODEL, max_tokens=2000, system=SYSTEM_PROMPT,
        tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
        messages=[{"role": "user", "content": query}],
    )
    text, searches, sources = "", 0, []
    for block in msg.content:
        if block.type == "text":
            text += block.text
        elif block.type == "server_tool_use":
            searches += 1
        elif block.type == "web_search_tool_result" and isinstance(block.content, list):
            sources += [domain_of(getattr(r, "url", "")) for r in block.content]
    return LLMResult(text, searches, sources)


def gpt_plain(query):
    client = OpenAI(api_key=OPENAI_API_KEY)
    resp = client.chat.completions.create(
        model=GPT_MODEL, max_tokens=400,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": query}],
    )
    return LLMResult(resp.choices[0].message.content)


def gpt_search(query):
    # API Responses d'OpenAI avec l'outil de recherche web. Le nom du type d'outil
    # ("web_search_preview" ou "web_search") dépend du modèle : on essaie les deux.
    client = OpenAI(api_key=OPENAI_API_KEY)
    last_error = None
    for tool_type in ("web_search_preview", "web_search"):
        try:
            # tool_choice force l'appel à la recherche : sans lui, GPT-4o répond souvent de mémoire.
            resp = client.responses.create(
                model=GPT_MODEL, instructions=SYSTEM_PROMPT, input=query,
                tools=[{"type": tool_type}],
                tool_choice={"type": tool_type},
            )
            break
        except Exception as e:  # type d'outil refusé : on tente l'autre
            last_error = e
    else:
        raise last_error
    searches, sources = 0, []
    for item in resp.output:
        if item.type == "web_search_call":
            searches += 1
        elif item.type == "message":
            for part in item.content:
                for ann in getattr(part, "annotations", None) or []:
                    if getattr(ann, "type", "") == "url_citation":
                        sources.append(domain_of(ann.url))
    return LLMResult(resp.output_text, searches, sources)


def gemini_plain(query):
    client = genai.Client(api_key=GEMINI_API_KEY)
    resp = client.models.generate_content(model=GEMINI_MODEL, contents=SYSTEM_PROMPT + "\n\n" + query)
    return LLMResult(resp.text)


def gemini_search(query):
    # Ancrage "Google Search" de Gemini. Les recherches sont lues dans grounding_metadata.
    client = genai.Client(api_key=GEMINI_API_KEY)
    resp = client.models.generate_content(
        model=GEMINI_MODEL, contents=SYSTEM_PROMPT + "\n\n" + query,
        config=types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())]),
    )
    searches, sources = 0, []
    cand = resp.candidates[0] if resp.candidates else None
    meta = getattr(cand, "grounding_metadata", None)
    if meta:
        searches = len(getattr(meta, "web_search_queries", None) or [])
        for chunk in getattr(meta, "grounding_chunks", None) or []:
            web = getattr(chunk, "web", None)
            if web:
                # Gemini renvoie souvent une URL de redirection, le titre porte alors le domaine.
                sources.append(getattr(web, "title", "") or domain_of(getattr(web, "uri", "")))
    return LLMResult(resp.text, searches, sources)


PLAIN_FUNCS = {"Claude": claude_plain, "GPT-4o": gpt_plain, "Gemini": gemini_plain}
SEARCH_FUNCS = {"Claude": claude_search, "GPT-4o": gpt_search, "Gemini": gemini_search}

# ── Parsing ────────────────────────────────────────────────────────────────────

def parse_items(text):
    """Retourne les noms des recommandations numérotées (3 au plus).

    Certains modèles (vu avec Gemini) livrent leur raisonnement avant la réponse, avec des
    listes numérotées. Quand une ligne "1. NOM | ..." au format demandé existe, la lecture
    part de la dernière.
    """
    names, start = [], 0
    for line in (text or "").splitlines():
        m = re.match(r"^\s*[#>*\- ]*([1-3])\s*[\.\)]\s*(.+)$", line)
        if m:
            name = m.group(2).split("|")[0].strip().strip(" *_")
            if name:
                if m.group(1) == "1" and "|" in m.group(2):
                    start = len(names)
                names.append(name)
    return names[start:start + 3]


# ── Un tirage, avec relance ────────────────────────────────────────────────────

def run_draw(job):
    """Exécute un tirage et renvoie un dict prêt à être converti en ligne du Sheet."""
    mode, prompt, llm, draw = job["mode"], job["prompt"], job["llm"], job["draw"]
    func = (SEARCH_FUNCS if mode == MODE_SEARCH else PLAIN_FUNCS)[llm]
    result, error = None, ""
    for attempt in range(CALL_ATTEMPTS):
        try:
            result = func(prompt["text"])
            error = ""
            break
        except Exception as e:
            error = f"{type(e).__name__}: {e}"
            time.sleep(3 * (attempt + 1))
    items = parse_items(result.text) if result else []
    if result and items and (mode == MODE_PLAIN or result.searches > 0):
        status = "OK"
    elif result and items:
        status = "Sans recherche effective"
    else:
        status = "Erreur"
    return {
        "mode": mode, "n": prompt["n"], "text": prompt["text"], "llm": llm, "draw": draw,
        "items": items, "status": status,
        "searches": result.searches if result else 0,
        "sources": sorted({s for s in (result.sources if result else []) if s}),
        "raw": (result.text if result else f"[Erreur] {error}")[:2000],
    }


def run_all(jobs):
    """Lance tous les tirages, puis relance ceux qui ne sont pas OK."""
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        results = list(pool.map(run_draw, jobs))
    for round_no in range(1, RETRY_ROUNDS + 1):
        failed = [i for i, r in enumerate(results) if r["status"] != "OK"]
        if not failed:
            break
        print(f"Relance {round_no} : {len(failed)} tirage(s) à refaire")
        time.sleep(10)
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            redo = list(pool.map(run_draw, [jobs[i] for i in failed]))
        for i, r in zip(failed, redo):
            if r["status"] == "OK" or results[i]["status"] == "Erreur":
                results[i] = r  # on garde au moins une réponse exploitable
    return results


# ── Google Sheets ──────────────────────────────────────────────────────────────

def get_spreadsheet():
    creds = Credentials.from_service_account_file(
        CREDENTIALS_FILE, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return gspread.authorize(creds).open_by_key(GOOGLE_SHEET_ID)


def load_prompts(sh):
    """Lit l'onglet Prompts : N°, Libellé court, Prompt complet, Marque suivie, Variantes."""
    rows = sh.worksheet(TAB_PROMPTS).get_all_values()[1:]
    prompts = []
    for r in rows:
        if len(r) >= 3 and r[0].strip().isdigit() and r[2].strip():
            prompts.append({"n": int(r[0]), "label": r[1], "text": r[2].strip(),
                            "brand": r[3] if len(r) > 3 else ""})
    return prompts


def to_row(date_str, r):
    reco = r["items"] + [""] * (3 - len(r["items"]))
    return [date_str, r["mode"], f'{r["n"]}. {r["text"][:25]}', r["llm"], r["draw"],
            reco[0], reco[1], reco[2], r["status"],
            r["searches"] if r["mode"] == MODE_SEARCH else "",
            ", ".join(r["sources"]), r["raw"]]


def append_rows(sh, rows):
    """Ajoute les lignes en A:L, juste sous la dernière date renseignée en colonne A.

    Les colonnes M à S sont des formules du Sheet : on n'y écrit jamais.
    """
    ws = sh.worksheet(TAB_RAW)
    start = len(ws.col_values(1)) + 1
    needed = start + len(rows) - 1
    if needed > ws.row_count:
        ws.add_rows(needed - ws.row_count + 50)
    # RAW : la date reste un texte "jj/mm/aaaa", comme dans les semaines précédentes.
    ws.update(values=rows, range_name=f"A{start}:L{start + len(rows) - 1}", value_input_option="RAW")
    return start


def already_ran_today(sh, date_str):
    return date_str in sh.worksheet(TAB_RAW).col_values(1)


# ── Discord ────────────────────────────────────────────────────────────────────

def send_to_discord(message):
    if not DISCORD_WEBHOOK:
        return
    try:
        requests.post(DISCORD_WEBHOOK, json={"content": message[:1900]}, timeout=15)
    except Exception as e:
        print(f"Discord : envoi impossible ({e})")


def summary_message(date_str, results):
    counts = Counter(r["status"] for r in results)
    per_llm = []
    for llm in LLM_NAMES:
        sub = [r for r in results if r["llm"] == llm]
        if sub:
            ok = sum(r["status"] == "OK" for r in sub)
            per_llm.append(f"{llm} {ok}/{len(sub)}")
    link = f"https://docs.google.com/spreadsheets/d/{GOOGLE_SHEET_ID}/edit"
    return (f"LLM Monitor du {date_str} terminé.\n"
            f"Tirages valides : {counts['OK']}/{len(results)} ({', '.join(per_llm)}).\n"
            f"Sans recherche effective : {counts['Sans recherche effective']}, erreurs : {counts['Erreur']}.\n"
            f"Tableau de bord : {link}")


# ── Programme principal ────────────────────────────────────────────────────────

def build_jobs(prompts, llms, n_plain, n_search):
    jobs = []
    for mode, n in ((MODE_PLAIN, n_plain), (MODE_SEARCH, n_search)):
        for p in prompts:
            for llm in llms:
                for d in range(1, n + 1):
                    jobs.append({"mode": mode, "prompt": p, "llm": llm, "draw": d})
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="1 prompt, 1 tirage par mode et par LLM, rien d'écrit")
    ap.add_argument("--dry-run", action="store_true", help="tout exécuter sans écrire dans le Sheet ni sur Discord")
    ap.add_argument("--llm", choices=LLM_NAMES, help="limiter à un LLM")
    ap.add_argument("--force", action="store_true", help="autoriser un second passage le même jour")
    args = ap.parse_args()

    missing = [k for k, v in {"ANTHROPIC_API_KEY": ANTHROPIC_API_KEY, "OPENAI_API_KEY": OPENAI_API_KEY,
                              "GEMINI_API_KEY": GEMINI_API_KEY, "GOOGLE_SHEET_ID": GOOGLE_SHEET_ID}.items() if not v]
    if missing:
        sys.exit("Variables d'environnement manquantes : " + ", ".join(missing))

    sh = get_spreadsheet()
    prompts = load_prompts(sh)
    if not prompts:
        sys.exit("Aucun prompt lu dans l'onglet Prompts.")
    date_str = datetime.date.today().strftime("%d/%m/%Y")

    if args.test:
        prompts, n_plain, n_search = prompts[:1], 1, 1
    else:
        n_plain, n_search = N_DRAWS_PLAIN, N_DRAWS_SEARCH
        if not args.dry_run and not args.force and already_ran_today(sh, date_str):
            sys.exit(f"Des tirages datés du {date_str} existent déjà. Utiliser --force pour relancer.")

    llms = [args.llm] if args.llm else LLM_NAMES
    jobs = build_jobs(prompts, llms, n_plain, n_search)
    print(f"{len(jobs)} tirages à lancer ({len(prompts)} prompts, {len(llms)} LLM)")
    results = run_all(jobs)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M")
    with open(os.path.join(BASE_DIR, f"tirages_{stamp}.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)

    if args.test or args.dry_run:
        for r in results:
            print(f'{r["mode"]:<20} {r["llm"]:<7} P{r["n"]} #{r["draw"]} {r["status"]:<26} '
                  f'recherches={r["searches"]} {r["items"]} sources={r["sources"][:3]}')
        print("\nRien n'a été écrit dans le Sheet.")
        return

    rows = [to_row(date_str, r) for r in results]
    start = append_rows(sh, rows)
    print(f"{len(rows)} lignes ajoutées à partir de la ligne {start}.")
    send_to_discord(summary_message(date_str, results))


if __name__ == "__main__":
    main()
