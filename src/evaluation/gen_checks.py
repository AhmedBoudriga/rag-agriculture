"""Etape 6.4 : controles automatiques d'un fichier de generations (lecture seule).

Usage : python -m src.evaluation.gen_checks results/generation/dev_hybrid_w0.7_v2.jsonl

Pour chaque reponse :
  langue_ok     la langue de la reponse est celle de la question
  refus         la reponse est une phrase de refus (francais ou arabe)
  refus_attendu vrai pour les questions hors_domaine / hors_corpus
  citations     passages cites entre crochets ; invalides = cites mais absents du contexte donne
  prudence      la phrase « a verifier aupres d'un technicien » est presente
  dose          une dose chiffree (kg/ha, l/ha, g/l...) est detectee (indicateur, pas un jugement)
Ces controles ne disent PAS si la reponse est juste : c'est le role de la relecture humaine.
"""
import csv
import json
import os
import re
import sys
import unicodedata

from src.generation.langue import detecter_langue

REFUS = [r"je ne peux pas repondre", r"لا استطيع الاجابه"]
PRUDENCE = [r"technicien agricole", r"تقني فلاحي"]
DOSE = re.compile(r"\d[\d.,]*\s*(kg|g|l|ml|cl|cc|لتر|مل|كغ|غ)\s*/\s*\w+", re.IGNORECASE)
CITATION = re.compile(r"\[([a-z]+_[a-z]{2}_\d{3}_p\d+_c\d+)\]")


def simplifier(texte):
    """Minuscules, sans accents ni diacritiques arabes, alef et ta marbuta unifies (pour les motifs)."""
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي")):
        t = t.replace(a, b)
    return t


def contient(motifs, texte):
    s = simplifier(texte)
    return any(re.search(m, s) for m in motifs)


def main():
    chemin = sys.argv[1]
    with open(chemin, encoding="utf-8") as f:
        lignes = [json.loads(l) for l in f]
    sortie = os.path.splitext(chemin)[0].replace("results/generation/", "results/checks_") + ".csv"
    colonnes = ["qid", "type", "langue", "seed", "langue_ok", "refus", "refus_attendu", "refus_correct",
                "n_citations", "citations_invalides", "sans_citation", "prudence", "dose", "prudence_sans_dose"]
    lignes_csv = []
    print(f"{'qid':6}{'type':13}{'lg':3}{'langue':7}{'refus':6}{'attendu':8}{'cites':6}{'invalides':10}{'prudence':9}{'dose'}")
    for r in lignes:
        texte = r["reponse"]
        sans_crochets = CITATION.sub("", texte)
        langue_ok = detecter_langue(sans_crochets) == r["langue"]
        refus = contient(REFUS, texte)
        attendu = r["type"] in ("hors_domaine", "hors_corpus")
        cites = list(dict.fromkeys(CITATION.findall(texte)))
        invalides = [c for c in cites if r["passages"] and c not in r["passages"]]
        prudence = contient(PRUDENCE, texte)
        dose = bool(DOSE.search(texte))
        ligne = {
            "qid": r["qid"], "type": r["type"], "langue": r["langue"], "seed": r["seed"],
            "langue_ok": langue_ok, "refus": refus, "refus_attendu": attendu, "refus_correct": refus == attendu,
            "n_citations": len(cites), "citations_invalides": ";".join(invalides),
            "sans_citation": bool(r["passages"]) and not refus and not cites,
            "prudence": prudence, "dose": dose, "prudence_sans_dose": prudence and not dose,
        }
        lignes_csv.append(ligne)
        print(f"{r['qid']:6}{r['type']:13}{r['langue']:3}{'ok' if langue_ok else 'NON':7}"
              f"{'oui' if refus else 'non':6}{'oui' if attendu else 'non':8}{len(cites):<6}"
              f"{len(invalides):<10}{'oui' if prudence else 'non':9}{'oui' if dose else 'non'}")
    with open(sortie, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=colonnes)
        w.writeheader()
        w.writerows(lignes_csv)

    n = len(lignes_csv)
    print(f"\n{n} reponses ({sortie})")
    print(f"  langue incorrecte           : {sum(not l['langue_ok'] for l in lignes_csv)}")
    print(f"  refus incorrect             : {sum(not l['refus_correct'] for l in lignes_csv)}")
    print(f"  citations invalides         : {sum(bool(l['citations_invalides']) for l in lignes_csv)}")
    print(f"  reponses sans citation      : {sum(l['sans_citation'] for l in lignes_csv)}")
    print(f"  prudence sans dose detectee : {sum(l['prudence_sans_dose'] for l in lignes_csv)} (a relire : indicateur approximatif)")


if __name__ == "__main__":
    main()
