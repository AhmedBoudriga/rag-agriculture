"""Affiche une reponse generee avec ses references et les passages cites, pour la relire.

Usage : python scripts/show_answer.py <fichier.jsonl> <qid> [seed]
"""
import csv
import json
import re
import sys

chemin, qid = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else None

with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
    question = next(r for r in csv.DictReader(f) if r["qid"] == qid)
passages = {}
with open("data/processed/passages.jsonl", encoding="utf-8") as f:
    for ligne in f:
        p = json.loads(ligne)
        passages[p["chunk_id"]] = p["text"]
with open(chemin, encoding="utf-8") as f:
    reponses = [json.loads(l) for l in f]
reponses = [r for r in reponses if r["qid"] == qid and (seed is None or r["seed"] == seed)]
if not reponses:
    sys.exit("aucune reponse pour cette question")

gold = [g for g in question["gold_chunk_ids"].split(";") if g]
print(f"QUESTION {qid} [{question['type']}] : {question['question']}")
print(f"REFERENCE : {question['reference_answer']}")
print(f"PASSAGES DE REFERENCE : {', '.join(gold) or '(aucun)'}")
for r in reponses:
    cites = list(dict.fromkeys(re.findall(r"\[([a-z]+_[a-z]{2}_\d{3}_p\d+_c\d+)\]", r["reponse"])))
    print(f"\n=== REPONSE (seed {r['seed']}, prompt {r['prompt_version']}, {r['duree_s']} s)")
    print(r["reponse"])
    print("\nPassages donnes au modele :", ", ".join(r["passages"]) or "(aucun)")
    print("Passages cites :", ", ".join(cites) or "(aucun)")
    print("Cites hors des passages donnes :", [c for c in cites if c not in r["passages"]] or "aucun")
    print("Passage de reference parmi les passages donnes :", any(g in r["passages"] for g in gold))
    for c in cites:
        print(f"\n--- {c}" + ("  [REFERENCE]" if c in gold else ""))
        print(passages.get(c, "(passage inconnu)")[:900])
