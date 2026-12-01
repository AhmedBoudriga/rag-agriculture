"""Etape 6 : generation de reponses avec Ollama.

Usage (depuis la racine du projet, venv active) :
  python -m src.generation.generate --split dev --mode hybrid_w0.7 --qids q003,q007,q009
  python -m src.generation.generate --split dev --mode llm_seul --limit 5

Modes :
  llm_seul     le modele repond sans passages (baseline de la proposition)
  <methode>    RAG avec les passages de results/retrieval_<split>_par_question.csv
               (bm25_plain, dense, hybrid_rrf, hybrid_w0.7, ...)

Sortie : results/generation/<split>_<mode>_<etiquette>.jsonl
Une ligne par question et par graine, avec modele, parametres, passages, duree et reponse.
La reprise est automatique : les couples (question, graine) deja presents sont ignores.

Robustesse : chaque appel est tente 2 fois (attente de 10 s entre les essais) ; apres 3 echecs
consecutifs (questions differentes), le run s'arrete proprement et peut etre relance (reprise).
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time

import requests
import yaml

from src.generation.langue import detecter_langue, nom_langue
from src.generation.garde_fous import appliquer_garde_fous

OLLAMA = "http://localhost:11434"
ESSAIS = 2               # nombre de tentatives par appel
ATTENTE_S = 10           # attente entre deux tentatives
ECHECS_MAX = 3           # arret apres autant d'echecs consecutifs

# Passages identiques (ecrite par scripts/analyse_doublons.py) : le contexte donne au modele est dedoublonne
EQUIV = {}
if os.path.exists("docs/passages_equivalents.json"):
    with open("docs/passages_equivalents.json", encoding="utf-8") as f:
        EQUIV = json.load(f)


def dedupliquer(ids, k):
    """Garde la premiere occurrence de chaque contenu, dans l'ordre du classement.
    Retourne (liste d'au plus k passages, nombre de doublons retires parmi les candidats)."""
    vus, uniques = set(), []
    for c in ids:
        classe = EQUIV.get(c, c)
        if classe not in vus:
            vus.add(classe)
            uniques.append(c)
    return uniques[:k], len(ids) - len(uniques)


def charger_config(chemin="configs/config.yaml"):
    with open(chemin, encoding="utf-8") as f:
        return yaml.safe_load(f)


def sha256_fichier(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def empreinte_prompts(version):
    h = hashlib.sha256()
    for nom in (f"{version}.txt", f"{version}_sans_contexte.txt"):
        with open(os.path.join("configs", "prompts", nom), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def lire_questions(split):
    with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["split"] == split]


def lire_passages():
    passages = {}
    with open("data/processed/passages.jsonl", encoding="utf-8") as f:
        for ligne in f:
            p = json.loads(ligne)
            passages[p["chunk_id"]] = p["text"]
    return passages


def lire_retrieval(split, mode, suffixe=""):
    chemin = f"results/retrieval_{split}{suffixe}_par_question.csv"
    if not os.path.exists(chemin):
        sys.exit(f"Fichier de recherche absent : {chemin}\n"
                 f"Il doit contenir une ligne par question et par methode (colonnes qid, methode, top5).")
    tops = {}
    with open(chemin, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["methode"] == mode:
                tops[r["qid"]] = [c for c in r["top5"].split(";") if c]
    if not tops:
        sys.exit(f"Methode inconnue dans {chemin} : {mode}")
    return tops


def construire_prompt(version, question, ids, passages):
    langue = nom_langue(detecter_langue(question))
    if ids is None:                                   # mode llm_seul
        modele = open(f"configs/prompts/{version}_sans_contexte.txt", encoding="utf-8").read()
        return modele.replace("{question}", question).replace("{langue}", langue)
    modele = open(f"configs/prompts/{version}.txt", encoding="utf-8").read()
    contexte = "\n\n".join(f"[{c}]\n{passages[c]}" for c in ids)
    return (modele.replace("{contexte}", contexte).replace("{question}", question)
            .replace("{langue}", langue))


def verifier_ollama(modele):
    try:
        noms = [m["name"] for m in requests.get(f"{OLLAMA}/api/tags", timeout=5).json()["models"]]
    except Exception:
        sys.exit("Ollama ne repond pas. Lancer : ollama serve (ou verifier le service).")
    if modele not in noms:
        sys.exit(f"Modele {modele} absent. Modeles installes : {', '.join(noms)}")


def appeler(modele, prompt, temperature, seed, num_ctx, num_predict, timeout):
    corps = {
        "model": modele,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": temperature, "seed": seed,
                    "num_ctx": num_ctx, "num_predict": num_predict},
    }
    r = requests.post(f"{OLLAMA}/api/chat", json=corps, timeout=timeout)
    r.raise_for_status()
    return r.json()


def appeler_avec_reprise(*args):
    """Tente l'appel ESSAIS fois (attente ATTENTE_S entre les essais).
    Retourne la reponse JSON, ou leve la derniere exception si tous les essais echouent."""
    derniere = None
    for essai in range(1, ESSAIS + 1):
        try:
            return appeler(*args)
        except requests.RequestException as e:
            derniere = e
            if essai < ESSAIS:
                print(f"    essai {essai}/{ESSAIS} echoue ({type(e).__name__}), nouvelle tentative dans {ATTENTE_S} s")
                time.sleep(ATTENTE_S)
    raise derniere


def deja_faits(chemin):
    faits = set()
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            for ligne in f:
                r = json.loads(ligne)
                faits.add((r["qid"], r["seed"]))
    return faits


def main():
    cfg = charger_config()["generation"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--mode", default=cfg["retriever"])
    ap.add_argument("--qids", default="")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--seeds", default=str(cfg["seed"]), help="graines separees par des virgules")
    ap.add_argument("--temperature", type=float, default=cfg["temperature"])
    ap.add_argument("--tag", default="")
    ap.add_argument("--allow-test", action="store_true")
    ap.add_argument("--equiv", action="store_true",
                    help="lit results/retrieval_<split>_equiv_par_question.csv (classement dedoublonne)")
    args = ap.parse_args()

    # Garde-fous sur le jeu de test
    if args.split == "test":
        if not args.allow_test:
            sys.exit("Split test : ajouter --allow-test (le test n'est utilise qu'une fois, en fin de projet).")
        gel = "docs/generation_freeze.json"
        if not os.path.exists(gel):
            sys.exit(f"Split test refuse : {gel} absent (geler le prompt et le modele avant le test).")
        ref = json.load(open(gel, encoding="utf-8"))
        if ref.get("prompt_sha256") != empreinte_prompts(cfg["prompt_version"]) or ref.get("model") != cfg["model"]:
            sys.exit("Split test refuse : prompt ou modele different du gel.")

    # Integrite des questions
    if os.path.exists("docs/eval_questions.sha256"):
        attendu = open("docs/eval_questions.sha256").read().split()[0]
        if sha256_fichier("data/eval/questions.csv") != attendu:
            msg = "ATTENTION : data/eval/questions.csv ne correspond plus a docs/eval_questions.sha256"
            if args.split == "test":
                sys.exit(msg)
            print(msg)

    verifier_ollama(cfg["model"])
    questions = lire_questions(args.split)
    if args.qids:
        voulus = set(args.qids.split(","))
        questions = [q for q in questions if q["qid"] in voulus]
    if args.limit:
        questions = questions[:args.limit]
    if not questions:
        sys.exit("Aucune question selectionnee.")

    passages = lire_passages()
    tops = None if args.mode == "llm_seul" else lire_retrieval(args.split, args.mode, "_equiv" if args.equiv else "")
    seeds = [int(s) for s in args.seeds.split(",")]
    etiquette = args.tag or f"T{args.temperature}"
    os.makedirs("results/generation", exist_ok=True)
    sortie = f"results/generation/{args.split}_{args.mode}_{etiquette}.jsonl"
    faits = deja_faits(sortie)

    k = cfg["top_k_passages"]
    total = len(questions) * len(seeds)
    n = tronques = coupees = 0
    echecs = echecs_consecutifs = 0
    duree_totale = 0.0
    arret = False
    print(f"{len(questions)} questions x {len(seeds)} graine(s) | mode {args.mode} | modele {cfg['model']} "
          f"| T={args.temperature} | sortie {sortie}")
    with open(sortie, "a", encoding="utf-8") as out:
        for q in questions:
            if arret:
                break
            retires = 0
            if tops is None:
                ids = None
            elif q["qid"] in tops:
                ids, retires = dedupliquer(tops[q["qid"]], k)
            else:
                print(f"{q['qid']} : absente du fichier de recherche, ignoree")
                continue
            prompt = construire_prompt(cfg["prompt_version"], q["question"], ids, passages)
            for seed in seeds:
                if (q["qid"], seed) in faits:
                    continue
                debut = time.time()
                try:
                    r = appeler_avec_reprise(cfg["model"], prompt, args.temperature, seed,
                                             cfg["num_ctx"], cfg["num_predict"], cfg["timeout_s"])
                except requests.RequestException as e:
                    echecs += 1
                    echecs_consecutifs += 1
                    print(f"{q['qid']} seed {seed} : ECHEC apres {ESSAIS} essais ({type(e).__name__}: {e}) "
                          f"[{echecs_consecutifs}/{ECHECS_MAX} consecutifs]")
                    if echecs_consecutifs >= ECHECS_MAX:
                        arret = True
                        break
                    continue
                echecs_consecutifs = 0
                duree = time.time() - debut
                tokens_prompt = r.get("prompt_eval_count", 0)
                tronque = tokens_prompt >= cfg["num_ctx"] - cfg["num_predict"]
                coupee = r.get("done_reason") == "length"
                texte_modele = r["message"]["content"].strip()
                reponse_finale, ajoutee = appliquer_garde_fous(texte_modele, detecter_langue(q["question"]))
                ligne = {
                    "qid": q["qid"], "split": args.split, "langue": q["langue"], "type": q["type"],
                    "mode": args.mode, "seed": seed, "temperature": args.temperature,
                    "model": cfg["model"], "prompt_version": cfg["prompt_version"],
                    "num_ctx": cfg["num_ctx"], "passages": ids or [], "doublons_retires": retires,
                    "prompt_tokens": tokens_prompt, "gen_tokens": r.get("eval_count", 0),
                    "contexte_risque_tronque": tronque, "reponse_coupee": coupee,
                    "duree_s": round(duree, 1), "reponse_modele": texte_modele,
                    "prudence_ajoutee": ajoutee, "reponse": reponse_finale,
                }
                out.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                out.flush()
                n += 1
                tronques += tronque
                coupees += coupee
                duree_totale += duree
                print(f"[{n}/{total}] {q['qid']} seed {seed} : {duree:.0f} s, "
                      f"{tokens_prompt} jetons de prompt, {ligne['gen_tokens']} generes"
                      + ("  CONTEXTE TRONQUE ?" if tronque else "") + ("  REPONSE COUPEE" if coupee else ""))
    if n:
        print(f"\n{n} reponses, {duree_totale / n:.0f} s en moyenne, "
              f"{tronques} contexte(s) a risque de troncature, {coupees} reponse(s) coupee(s)")
    if echecs:
        print(f"{echecs} echec(s) d'appel. Relancer la meme commande : les reponses deja ecrites sont reprises.")
    if arret:
        sys.exit(f"ARRET apres {ECHECS_MAX} echecs consecutifs (Ollama probablement tombe : free -h, "
                 f"sudo systemctl restart ollama).")


if __name__ == "__main__":
    main()
