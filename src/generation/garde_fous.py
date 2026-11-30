"""Garde-fous deterministes appliques apres la generation (tous les modes, y compris llm_seul).

Rappel de prudence : ajoute « a verifier aupres d'un technicien » quand la reponse nomme un produit
de traitement ou donne une dose chiffree, jamais apres un refus. Le modele n'en est plus charge :
un petit modele ne respecte pas cette consigne de facon fiable.
"""
import re
import unicodedata

PRUDENCE = {
    "fr": "À vérifier auprès d'un technicien agricole.",
    "ar": "يُرجى التحقق من ذلك لدى تقني فلاحي.",
}
REFUS = [r"je ne peux pas repondre", r"لا استطيع الاجابه"]
PRUDENCE_PRESENTE = [r"technicien agricole", r"تقني فلاحي"]
DOSE = re.compile(r"\d[\d.,]*\s*(kg|g|l|ml|cl|cc|لتر|مل|كغ|غ)\s*/\s*\w+", re.IGNORECASE)
MOTS_PRODUIT = [
    "fongicide", "insecticide", "herbicide", "pesticide", "acaricide", "matiere active",
    "produit phytosanitaire", "bouillie", "mancoz", "cuivre", "pyrethrinoide",
    "مبيد", "مبيدات", "مبيد فطري", "مبيد حشري",
]


def simplifier(texte):
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي")):
        t = t.replace(a, b)
    return t


def est_refus(texte):
    s = simplifier(texte)
    return any(re.search(m, s) for m in REFUS)


def prudence_presente(texte):
    s = simplifier(texte)
    return any(re.search(m, s) for m in PRUDENCE_PRESENTE)


def mentionne_produit_ou_dose(texte):
    s = simplifier(texte)
    return bool(DOSE.search(texte)) or any(m in s for m in MOTS_PRODUIT)


def appliquer_garde_fous(texte, langue):
    """Retourne (reponse_finale, prudence_ajoutee)."""
    if est_refus(texte) or prudence_presente(texte) or not mentionne_produit_ou_dose(texte):
        return texte, False
    return f"{texte}\n{PRUDENCE[langue]}", True
