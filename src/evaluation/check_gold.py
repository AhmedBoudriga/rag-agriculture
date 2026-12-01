"""Contrôle automatique des passages de référence (gold) de data/eval/questions.csv.

Pour chaque question avec réponse, mesure quelle part des mots caractéristiques de la
réponse de référence se retrouve (a) dans les passages cités, (b) dans les passages
voisins (chevauchement). Ce n'est qu'une aide : les réponses sont des paraphrases.

Usage : python -m src.evaluation.check_gold [--qid q028] [--show]
  ABSENT   : la réponse est peu présente dans le passage cité -> mauvais passage ou paraphrase libre
  AJOUTER ?: un passage voisin contient autant de la réponse -> probablement à ajouter
"""
import argparse
import collections
import csv
import json
import re

from src.evaluation.find import plie

RE_MOT = re.compile(r"[^\W\d_]{4,}")
RE_PHRASE = re.compile(r"(?<=[.!?؟])\s+")


def meilleure_phrase(texte, ref):
    """Phrase du texte qui contient le plus de mots de la réponse de référence."""
    best = max(RE_PHRASE.split(texte), key=lambda s: len(ref & set(map(plie, RE_MOT.findall(s)))))
    return best.strip()


def mots_utiles(texte, df, n_pass, seuil=0.05):
    """Mots d'au moins 4 lettres, sans accents, présents dans moins de 5 % des passages
    (écarte les mots vides sans liste de mots vides, pour le français comme l'arabe)."""
    return {w for w in map(plie, RE_MOT.findall(texte)) if df[w] / n_pass < seuil}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default="data/eval/questions.csv")
    ap.add_argument("--passages", default="data/processed/passages.jsonl")
    ap.add_argument("--qid", default="")
    ap.add_argument("--show", action="store_true", help="montre la meilleure phrase de chaque voisin signalé")
    a = ap.parse_args()

    P = [json.loads(l) for l in open(a.passages, encoding="utf-8")]
    idx = {c["chunk_id"]: i for i, c in enumerate(P)}
    mots_p = [set(map(plie, RE_MOT.findall(c["text"]))) for c in P]
    df = collections.Counter(w for s in mots_p for w in s)
    n = len(P)
    rows = [r for r in csv.DictReader(open(a.file, encoding="utf-8", newline=""))
            if r["type"] == "answerable" and (not a.qid or r["qid"] == a.qid)]

    nb_absent = nb_ajout = 0
    for r in rows:
        ref = mots_utiles(r["reference_answer"], df, n)
        gold = [g.strip() for g in r["gold_chunk_ids"].split(";") if g.strip()]
        if not ref or any(g not in idx for g in gold):
            print(f"{r['qid']}: contrôle impossible (réponse trop courte ou passage inconnu)")
            continue
        union = set().union(*(mots_p[idx[g]] for g in gold))
        cov_g = len(ref & union) / len(ref)
        verdict, detail = [], []
        if cov_g < 0.4:
            verdict.append(f"ABSENT (couverture {cov_g:.0%})")
            nb_absent += 1
        voisins = set()
        for g in gold:
            i = idx[g]
            for j in (i - 1, i + 1):
                if 0 <= j < n and P[j]["doc_id"] == P[i]["doc_id"] and P[j]["chunk_id"] not in gold:
                    voisins.add(j)
        for j in sorted(voisins):
            cov_n = len(ref & mots_p[j]) / len(ref)
            if cov_n >= 0.5 and cov_n >= cov_g - 0.15:
                verdict.append(f"AJOUTER ? {P[j]['chunk_id']} ({cov_n:.0%})")
                nb_ajout += 1
                if a.show:
                    bn = meilleure_phrase(P[j]["text"], ref)
                    dans_gold = any(bn in P[idx[g]]["text"] for g in gold)
                    detail.append(f"   {P[j]['chunk_id']} : « {bn[:230]} »\n   -> cette phrase est "
                                  + ("AUSSI dans le passage cité (chevauchement : ajoutez le voisin)"
                                     if dans_gold else "SEULEMENT dans le voisin (la réponse continue : ajoutez-le si elle en fait partie)"))
        if verdict or a.qid:
            print(f"{r['qid']}: couverture gold {cov_g:.0%} | " + " | ".join(verdict or ["ok"]))
            for d in detail:
                print(d)
    print(f"\n{len(rows)} questions contrôlées : {nb_absent} réponse(s) peu présente(s), {nb_ajout} voisin(s) à examiner")


if __name__ == "__main__":
    main()
