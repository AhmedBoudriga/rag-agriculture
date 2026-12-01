"""Analyse des passages identiques (lecture seule sur le corpus) et ecriture d'une table d'equivalence.

Usage : python scripts/analyse_doublons.py
Ecrit docs/passages_equivalents.json : chunk_id -> identifiant canonique (premiere occurrence).
Le corpus (passages.jsonl) et les questions ne sont PAS modifies.
"""
import collections
import csv
import hashlib
import json
import re


def norm(texte):
    return re.sub(r"\W+", " ", texte.lower()).strip()


passages = [json.loads(l) for l in open("data/processed/passages.jsonl", encoding="utf-8")]
groupes = collections.OrderedDict()
for p in passages:
    groupes.setdefault(hashlib.md5(norm(p["text"]).encode()).hexdigest(), []).append(p)

canon = {p["chunk_id"]: g[0]["chunk_id"] for g in groupes.values() for p in g}
json.dump(canon, open("docs/passages_equivalents.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
dups = [g for g in groupes.values() if len(g) > 1]

print(f"{len(passages)} passages, {len(groupes)} contenus distincts, "
      f"{len(dups)} groupes identiques ({sum(len(g) for g in dups)} passages concernes)")

print("\n--- Documents et decalages de pages entre copies ---")
paires = collections.Counter()
decalages = collections.Counter()
for g in dups:
    docs = tuple(sorted({p["doc_id"] for p in g}))
    paires[(docs, len(g))] += 1
    if len(docs) == 1:
        pages = sorted({p["page"] for p in g})
        decalages[(docs[0], pages[-1] - pages[0])] += 1
for (docs, n), k in paires.most_common():
    print(f"  {', '.join(docs)} : {k} groupes de {n} copies")
for (doc, d), k in decalages.most_common(5):
    print(f"  decalage de pages {d} dans {doc} : {k} groupes")

print("\n--- Mots par document, bruts et uniques ---")
bruts, uniques = collections.Counter(), collections.Counter()
for g in groupes.values():
    for p in g:
        bruts[p["doc_id"]] += p["n_words"]
    uniques[g[0]["doc_id"]] += g[0]["n_words"]
tb, tu = sum(bruts.values()), sum(uniques.values())
for doc in bruts:
    print(f"  {doc:12} {bruts[doc]:7} mots ({100 * bruts[doc] / tb:3.0f} %)  ->  {uniques[doc]:7} uniques ({100 * uniques[doc] / tu:3.0f} %)")
print(f"  total {tb} mots, {tu} uniques")

with open("data/eval/questions.csv", encoding="utf-8", newline="") as f:
    questions = list(csv.DictReader(f))
gold = {q["qid"]: [g for g in q["gold_chunk_ids"].split(";") if g] for q in questions}
dans_groupe = {c for g in dups for c in (p["chunk_id"] for p in g)}
copie = {c for g in dups for c in (p["chunk_id"] for p in g[1:])}
print("\n--- Questions dont une reference est dupliquee ---")
print(f"  references dupliquees : {sum(any(c in dans_groupe for c in v) for v in gold.values())} questions sur {len(gold)}")
print(f"  references sur la COPIE (pas la premiere occurrence) : "
      f"{[q for q, v in gold.items() if any(c in copie for c in v)]}")

print("\n--- Recherche dev (hybrid_w0.7) : echecs dus aux doublons ---")
with open("results/retrieval_dev_par_question.csv", encoding="utf-8", newline="") as f:
    lignes = [r for r in csv.DictReader(f) if r["methode"] == "hybrid_w0.7" and r["type"] == "answerable"]
paires_dans_top5 = 0
dus_doublons = []
for r in lignes:
    top = [c for c in r["top5"].split(";") if c]
    classes = [canon[c] for c in top]
    if len(set(classes)) < len(classes):
        paires_dans_top5 += 1
    exact = set(gold[r["qid"]]) & set(top)
    equiv = {canon[c] for c in gold[r["qid"]]} & set(classes)
    if equiv and not exact:
        dus_doublons.append(r["qid"])
print(f"  listes top 5 contenant des copies identiques : {paires_dans_top5} sur {len(lignes)}")
print(f"  questions ratees a tort (une copie du bon passage est dans le top 5) : {dus_doublons}")
