"""Recherche de passages par mot-clé (sans accents, sans diacritiques arabes, insensible à la casse).

Usage :
    python -m src.evaluation.find "œil de paon" [--doc oli_fr_001] [--n 8]
    python -m src.evaluation.find "fertilisation|engrais|fumure" --count
Le motif est une expression régulière (| = ou).
"""
import argparse
import collections
import json
import re
import unicodedata


def plie(t):
    t = unicodedata.normalize("NFKD", t.replace("œ", "oe").replace("Œ", "oe"))
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("motif")
    ap.add_argument("--doc", default="")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--count", action="store_true", help="compte par document seulement")
    ap.add_argument("--file", default="data/processed/passages.jsonl")
    a = ap.parse_args()
    rx = re.compile(plie(a.motif))
    trouves, par_doc = [], collections.Counter()
    for l in open(a.file, encoding="utf-8"):
        c = json.loads(l)
        if a.doc and c["doc_id"] != a.doc:
            continue
        t = plie(c["text"])
        ms = list(rx.finditer(t))
        if ms:
            par_doc[c["doc_id"]] += 1
            trouves.append((c, ms, t))
    print(f"« {a.motif} » : {len(trouves)} passages  " + "  ".join(f"{k}:{v}" for k, v in sorted(par_doc.items())))
    if a.count:
        return
    for c, ms, t in trouves[:a.n]:
        i = ms[0].start()
        print(f"\n[{c['chunk_id']}] ({len(ms)} occ.) ...{c['text'][max(0, i-90):i+160]}...")
    if len(trouves) > a.n:
        print(f"\n(+{len(trouves)-a.n} autres, utiliser --n ou --doc)")


if __name__ == "__main__":
    main()