"""Pour les refus de questions a reponse ou le passage de reference ETAIT dans le contexte :
affiche la question, la reponse de reference et le passage de reference, pour juger si le refus est justifie.

Usage : python -m scripts.show_overrefusals results/generation/dev_hybrid_w0.7_v3.jsonl
"""
import csv
import json
import sys

from src.generation.garde_fous import est_refus

with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
    questions = {r["qid"]: r for r in csv.DictReader(f)}
passages = {}
with open("data/processed/passages.jsonl", encoding="utf-8") as f:
    for ligne in f:
        p = json.loads(ligne)
        passages[p["chunk_id"]] = p["text"]

for ligne in open(sys.argv[1], encoding="utf-8"):
    r = json.loads(ligne)
    q = questions[r["qid"]]
    gold = [g for g in q["gold_chunk_ids"].split(";") if g]
    presents = [g for g in gold if g in r["passages"]]
    if r["type"] == "answerable" and est_refus(r["reponse"]) and presents:
        print(f"\n=== {r['qid']} [{r['langue']}] {q['question']}")
        print(f"REFERENCE : {q['reference_answer']}")
        for g in presents:
            print(f"--- passage de reference present dans le contexte : {g}")
            print(passages[g][:700])
