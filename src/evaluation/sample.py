"""Tire des passages candidats (répartis sur tout le document) pour écrire des questions,
ou affiche un passage et ses voisins.

Usage :
    python -m src.evaluation.sample --doc ble_ar_002 --n 4 [--seed 42] [--min-words 60]
    python -m src.evaluation.sample --id oli_fr_001_p23_c1
Un passage déjà cité comme référence dans data/eval/questions.csv n'est pas reproposé.
Les passages en forme de tableau (plus de 25 % de chiffres) sont écartés du tirage.
"""
import argparse
import csv
import json
import random
from pathlib import Path


def charge(chemin="data/processed/passages.jsonl"):
    return [json.loads(l) for l in open(chemin, encoding="utf-8")]


def utilises(chemin="data/eval/questions.csv"):
    p = Path(chemin)
    if not p.exists():
        return set()
    with open(p, encoding="utf-8", newline="") as f:
        return {g.strip() for r in csv.DictReader(f) for g in r.get("gold_chunk_ids", "").split(";") if g.strip()}


def affiche(c):
    print(f"\n=== {c['chunk_id']}  ({c['n_words']} mots, {c['pays']}, {c['source']}) ===\n{c['text']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--doc", default="")
    ap.add_argument("--n", type=int, default=4, help="nombre de questions voulues")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--min-words", type=int, default=60)
    ap.add_argument("--id", default="")
    a = ap.parse_args()
    P = charge()
    if a.id:
        i = next(k for k, c in enumerate(P) if c["chunk_id"] == a.id)
        for c in P[max(0, i - 1):i + 2]:
            if c["doc_id"] == P[i]["doc_id"]:
                affiche(c)
        return
    deja = utilises()
    pool = [c for c in P if c["doc_id"] == a.doc and c["n_words"] >= a.min_words
            and c["chunk_id"] not in deja
            and sum(ch.isdigit() for ch in c["text"]) / max(1, len(c["text"])) <= 0.25]
    k = min(len(pool), 2 * a.n)
    rng = random.Random(f"{a.seed}-{a.doc}")
    pas = len(pool) / k
    debut = rng.random() * pas
    choix = [pool[int(debut + i * pas)] for i in range(k)]
    print(f"{a.doc} : {len(pool)} passages éligibles, {k} candidats proposés pour {a.n} questions "
          f"(ignorez ceux qui ne se prêtent pas à une question)")
    for c in choix:
        affiche(c)


if __name__ == "__main__":
    main()