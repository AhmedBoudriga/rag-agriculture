"""Detection de la langue d'une question (arabe ou francais) par la proportion de lettres arabes."""


def detecter_langue(texte):
    lettres = [c for c in texte if c.isalpha()]
    if not lettres:
        return "fr"
    arabes = sum(1 for c in lettres if "\u0600" <= c <= "\u06ff")
    return "ar" if arabes / len(lettres) > 0.5 else "fr"


def nom_langue(code):
    return {"ar": "arabe", "fr": "français"}[code]
