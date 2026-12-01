"""Etape 6.4 : synthese comparee de plusieurs fichiers de generations (lecture seule).

Usage : python -m src.evaluation.gen_summary results/generation/dev_*_v3.jsonl

Pour chaque fichier (un mode) : comptes, jamais de pourcentages (n petit).
Sur-refus : refus d'une question a reponse, separe selon que le passage de reference
etait present ou absent du contexte donne au modele (absent = defaut de recherche, pas de generation).
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict

from src.generation.garde_fous import est_refus
from src.generation.langue import detecter_langue

CITATION = re.compile(r"\[([a-z]+_[a-z]{2}_\d{3}_p\d+_c\d+)\]")

# Table d'equivalence des passages identiques (ecrite par scripts/analyse_doublons.py)
EQUIV = {}
if os.path.exists("docs/passages_equivalents.json"):
    with open("docs/passages_equivalents.json", encoding="utf-8") as f:
        EQUIV = json.load(f)


def canon(chunk_id):
    return EQUIV.get(chunk_id, chunk_id)


def main():
    with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
        gold = {r["qid"]: {g for g in r["gold_chunk_ids"].split(";") if g} for r in csv.DictReader(f)}

    for chemin in sys.argv[1:]:
        with open(chemin, encoding="utf-8") as f:
            lignes = [json.loads(l) for l in f]
        c = defaultdict(int)
        details = defaultdict(list)
        for r in lignes:
            texte = r["reponse"]
            refus = est_refus(texte)
            attendu = r["type"] in ("hors_domaine", "hors_corpus")
            cites = set(CITATION.findall(texte))
            c["n"] += 1
            c["duree"] += r["duree_s"]
            c["langue_ko"] += detecter_langue(CITATION.sub("", texte)) != r["langue"]
            c["prudence_ajoutee"] += bool(r.get("prudence_ajoutee"))
            if r["passages"]:
                c["cit_invalides"] += any(x not in r["passages"] for x in cites)
                c["sans_citation"] += (not refus) and not cites
            if attendu:
                c["hors_n"] += 1
                c["hors_refus_ok"] += refus
                if not refus:
                    details["a_refuser_mais_repond"].append(r["qid"])
            else:
                c["rep_n"] += 1
                present = (bool({canon(g) for g in gold[r["qid"]]} & {canon(p) for p in r["passages"]})
                           if r["passages"] else None)
                if refus:
                    c["rep_refus"] += 1
                    cle = "gold_present" if present else ("gold_absent" if present is False else "sans_passages")
                    c["refus_" + cle] += 1
                    details["sur_refus_" + cle].append(r["qid"])
        print(f"\n=== {chemin}")
        print(f"  {c['n']} reponses, {c['duree'] / c['n']:.0f} s en moyenne")
        print(f"  questions hors perimetre : {c['hors_refus_ok']} refus corrects sur {c['hors_n']}"
              + (f"   (repondent : {', '.join(details['a_refuser_mais_repond'])})" if details["a_refuser_mais_repond"] else ""))
        print(f"  questions a reponse      : {c['rep_refus']} refus sur {c['rep_n']}")
        for cle in ("gold_present", "gold_absent", "sans_passages"):
            if c["refus_" + cle]:
                print(f"      dont {cle:13} : {c['refus_' + cle]}   ({', '.join(details['sur_refus_' + cle])})")
        print(f"  langue incorrecte {c['langue_ko']} | citations invalides {c['cit_invalides']} | "
              f"sans citation {c['sans_citation']} | prudence ajoutee {c['prudence_ajoutee']}")


if __name__ == "__main__":
    main()
