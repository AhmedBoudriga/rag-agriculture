"""Etape 7 : feuilles de notation en aveugle + cle de devoilement.

Usage (dev, pour tester) :
  python -m src.evaluation.blind_sheet --split dev --seed 42 \
    --files llm_seul=results/generation/dev_llm_seul_v3.jsonl \
            bm25_plain=results/generation/dev_bm25_plain_v3equiv.jsonl \
            hybrid_w0.7=results/generation/dev_hybrid_w0.7_v3equiv.jsonl
Usage (test, une seule fois, apres la generation finale) : --split test --seed 1 --files ... (fichiers test_*)

Sorties dans results/eval_humaine/<split>_ :
  feuille_ahmed.csv   francais + 8 reponses arabes tirees au hasard (double notation)
  feuille_claude.csv  toutes les reponses arabes
  cle.csv             devoilement (mode, graine, passage de reference dans le contexte) : NE PAS OUVRIR avant la fin de la notation
"""
import argparse
import csv
import json
import os
import random
import re
import sys

N_ARABE_DOUBLE = 8
GRAINE_MELANGE = 2026
COLS_NOTE = ["exactitude_0_1_2", "fidelite_0_1_2", "refus_correct_oui_non",
             "info_voisine_oui_non", "categorie_erreur", "commentaire"]
PAT = re.compile(r"\[([a-z]+_[a-z]+_\d+_p\d+_c\d+)\]")


def lire_passages():
    d = {}
    with open("data/processed/passages.jsonl", encoding="utf-8") as f:
        for ligne in f:
            p = json.loads(ligne)
            d[p["chunk_id"]] = p["text"]
    return d


def lire_questions(split):
    with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
        return {r["qid"]: r for r in csv.DictReader(f) if r["split"] == split}


def lire_generation(chemin, seed):
    reps = {}
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            r = json.loads(ligne)
            if r["seed"] == seed:
                reps[r["qid"]] = r          # la derniere ligne l'emporte
    return reps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["dev", "test"])
    ap.add_argument("--seed", type=int, required=True, help="graine de generation a noter (dev : 42, test : 1)")
    ap.add_argument("--files", nargs="+", required=True, help="mode=chemin.jsonl (un par mode)")
    ap.add_argument("--out", default="results/eval_humaine")
    args = ap.parse_args()

    equiv = {}
    if os.path.exists("docs/passages_equivalents.json"):
        equiv = json.load(open("docs/passages_equivalents.json", encoding="utf-8"))
    canon = lambda c: equiv.get(c, c)

    passages = lire_passages()
    questions = lire_questions(args.split)
    lignes = []
    for spec in args.files:
        mode, chemin = spec.split("=", 1)
        if not os.path.exists(chemin):
            sys.exit(f"Fichier absent : {chemin}")
        reps = lire_generation(chemin, args.seed)
        manquantes = sorted(set(questions) - set(reps))
        if manquantes:
            sys.exit(f"{mode} : {len(manquantes)} question(s) sans reponse pour la graine {args.seed} : {manquantes}")
        for qid, r in reps.items():
            if qid in questions:
                lignes.append((mode, questions[qid], r))

    rng = random.Random(GRAINE_MELANGE)
    rng.shuffle(lignes)

    sheet, cle = [], []
    for i, (mode, q, r) in enumerate(lignes, 1):
        rid = f"r{i:03d}"
        golds = [g for g in re.split(r"[;,\s]+", q["gold_chunk_ids"]) if g]
        cites = PAT.findall(r["reponse"])
        texte_gold = "\n\n".join(f"[{g}] {passages.get(g, '(inconnu)')}" for g in golds)
        texte_cites = "\n\n".join(f"[{c}] {passages.get(c, '(passage inconnu)')}" for c in dict.fromkeys(cites))
        sheet.append({
            "id": rid, "langue": q["langue"], "type": q["type"], "question": q["question"],
            "reponse_reference": q["reference_answer"], "passages_reference": texte_gold,
            "reponse_systeme": r["reponse"], "passages_cites": texte_cites,
            **{c: "" for c in COLS_NOTE},
        })
        ctx = {canon(c) for c in r["passages"]}
        cle.append({
            "id": rid, "qid": q["qid"], "mode": mode, "seed": r["seed"], "langue": q["langue"], "type": q["type"],
            "reference_dans_contexte": ("NA" if not r["passages"]
                                        else any(canon(g) in ctx for g in golds)),
            "citations_hors_contexte": sorted({c for c in cites if c not in r["passages"]}),
        })

    arabes = [s["id"] for s in sheet if s["langue"] == "ar" and s["type"] == "answerable"]
    double = set(random.Random(GRAINE_MELANGE + 1).sample(arabes, min(N_ARABE_DOUBLE, len(arabes))))
    ahmed = [s for s in sheet if s["langue"] != "ar" or s["id"] in double]
    claude = [s for s in sheet if s["langue"] == "ar"]

    os.makedirs(args.out, exist_ok=True)
    base = os.path.join(args.out, args.split)

    def ecrire(chemin, rows, enc):
        with open(chemin, "w", encoding=enc, newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    ecrire(f"{base}_feuille_ahmed.csv", ahmed, "utf-8-sig")
    ecrire(f"{base}_feuille_claude.csv", claude, "utf-8-sig")
    ecrire(f"{base}_cle.csv", cle, "utf-8")
    print(f"{len(sheet)} reponses ({len(args.files)} modes x {len(questions)} questions, graine {args.seed})")
    print(f"feuille_ahmed : {len(ahmed)} lignes dont {len(double)} arabes en double notation")
    print(f"feuille_claude : {len(claude)} lignes (tout l'arabe)")
    print(f"cle : {base}_cle.csv (ne pas ouvrir avant la fin de la notation)")


if __name__ == "__main__":
    main()
