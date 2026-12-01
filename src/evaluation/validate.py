"""Valide data/eval/questions.csv et (option) attribue la séparation dev / test.

Usage :
    python -m src.evaluation.validate
    python -m src.evaluation.validate --assign-split      # une seule fois, graine 42
Colonnes : qid,split,langue,type,theme,question,gold_chunk_ids,reference_answer,notes
  langue : fr | ar      type : answerable | hors_domaine | hors_corpus
  theme  : maladie | ravageur | irrigation | fertilisation | calendrier | autre
  gold_chunk_ids : identifiants séparés par « ; » (vide pour hors_domaine / hors_corpus)
"""
import argparse
import collections
import csv
import json
import random
import re
import sys
from pathlib import Path

from src.evaluation.find import plie

COLS = ["qid", "split", "langue", "type", "theme", "question", "gold_chunk_ids", "reference_answer", "notes"]
TYPES = {"answerable", "hors_domaine", "hors_corpus"}
THEMES = {"maladie", "ravageur", "irrigation", "fertilisation", "calendrier", "autre",
          "protection", "plantation", "matériel", "adventices", "conduite", "économie"}
QUOTAS = {"oli_fr_002": 12, "ble_fr_002": 8, "ble_ar_001": 7, "oli_fr_001": 6, "oli_ar_001": 6,
          "ble_fr_003": 4, "ble_fr_004": 4, "ble_ar_002": 4, "oli_fr_003": 3, "ble_fr_005": 3}
RE_AR = re.compile(r"[\u0600-\u06FF]")
RE_MOT = re.compile(r"[^\W\d_]{4,}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="data/eval/questions.csv")
    ap.add_argument("--passages", default="data/processed/passages.jsonl")
    ap.add_argument("--assign-split", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    P = {}
    for l in open(a.passages, encoding="utf-8"):
        c = json.loads(l)
        P[c["chunk_id"]] = c
    with open(a.file, encoding="utf-8", newline="") as f:
        lect = csv.DictReader(f)
        manque = [c for c in COLS if c not in (lect.fieldnames or [])]
        if manque:
            sys.exit(f"ERREUR colonnes manquantes : {manque}")
        rows = list(lect)

    err, warn = [], []
    vus = set()
    for r in rows:
        q = r["qid"]
        if q in vus:
            err.append(f"{q}: qid en double")
        vus.add(q)
        if r["langue"] not in {"fr", "ar"}:
            err.append(f"{q}: langue invalide « {r['langue']} »")
        if r["type"] not in TYPES:
            err.append(f"{q}: type invalide « {r['type']} »")
        if r["theme"] not in THEMES:
            err.append(f"{q}: thème invalide « {r['theme']} »")
        if not r["question"].strip():
            err.append(f"{q}: question vide")
        a_ar = bool(RE_AR.search(r["question"]))
        if (r["langue"] == "ar") != a_ar:
            err.append(f"{q}: la langue déclarée ({r['langue']}) ne correspond pas à l'écriture de la question")
        gold = [g.strip() for g in r["gold_chunk_ids"].split(";") if g.strip()]
        if r["type"] == "answerable":
            if not gold:
                err.append(f"{q}: aucune référence")
            for g in gold:
                if g not in P:
                    err.append(f"{q}: passage inconnu « {g} »")
            if not r["reference_answer"].strip():
                err.append(f"{q}: réponse de référence vide")
            elif len(r["reference_answer"].split()) > 60:
                warn.append(f"{q}: réponse de référence longue (> 60 mots)")
            qm = {plie(w) for w in RE_MOT.findall(r["question"])}
            if qm and gold and all(g in P for g in gold):
                best = max(len(qm & {plie(w) for w in RE_MOT.findall(P[g]["text"])}) / len(qm) for g in gold)
                if best >= 0.8:
                    warn.append(f"{q}: {best:.0%} des mots de la question sont dans le passage (fuite lexicale ?)")
        elif gold:
            err.append(f"{q}: un type {r['type']} ne doit pas avoir de référence")
        if r["split"] not in {"", "dev", "test"}:
            err.append(f"{q}: split invalide « {r['split']} »")

    doc_de = lambda r: next((P[g.strip()]["doc_id"] for g in r["gold_chunk_ids"].split(";") if g.strip() in P), "hors")
    cpt = lambda f: collections.Counter(f(r) for r in rows)
    print(f"{len(rows)} questions")
    print("type   :", dict(cpt(lambda r: r["type"])))
    print("langue :", dict(cpt(lambda r: r["langue"])))
    print("thème  :", dict(cpt(lambda r: r["theme"])))
    print("split  :", dict(cpt(lambda r: r["split"] or "(non attribué)")))
    par_doc = cpt(lambda r: doc_de(r) if r["type"] == "answerable" else "hors")
    print("\ndocument      faites / quota")
    for d, qt in QUOTAS.items():
        print(f"  {d:12} {par_doc.get(d, 0):3} / {qt}")
    for w in warn:
        print("ATTENTION", w)
    for e in err:
        print("ERREUR", e)
    print(f"\n{len(err)} erreur(s), {len(warn)} avertissement(s)")
    if err:
        sys.exit(1)

    if a.assign_split:
        if any(r["split"] for r in rows):
            sys.exit("Séparation déjà attribuée : refus de la refaire (supprimez la colonne à la main pour l'annuler).")
        groupes = collections.defaultdict(list)
        for r in rows:
            groupes[(doc_de(r), r["langue"], r["type"])].append(r)
        rng = random.Random(a.seed)
        suivant = "dev"
        for cle in sorted(groupes):
            g = sorted(groupes[cle], key=lambda r: r["qid"])
            rng.shuffle(g)
            for r in g:
                r["split"] = suivant
                suivant = "test" if suivant == "dev" else "dev"
        with open(a.file, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            w.writeheader()
            w.writerows({c: r[c] for c in COLS} for r in rows)
        print("Séparation attribuée :", dict(cpt(lambda r: r["split"])))


if __name__ == "__main__":
    main()