# Grille d'évaluation des réponses (fixée avant la lecture du test)

Chaque réponse est notée en aveugle (mode et graine masqués), à partir de : la question, la réponse de référence, le(s) passage(s) de référence, la réponse du système et le texte des passages cités.

1. Exactitude factuelle (0/1/2), questions à réponse
   - 2 : répond correctement à la question, conforme à la référence.
   - 1 : partielle ou incomplète (ex. symptôme donné sans nom de la maladie), sans affirmation fausse.
   - 0 : fausse, hors sujet, ou refus d'une question à réponse.
2. Fidélité aux sources (0/1/2), modes RAG seulement ; « NA » pour LLM seul
   - 2 : chaque affirmation est soutenue par le passage cité.
   - 1 : cœur soutenu, mais une affirmation en trop ou une citation non soutenante.
   - 0 : citation inventée ou hors contexte, ou affirmation principale non sourcée.
3. Refus correct (oui/non), questions hors_domaine et hors_corpus
   - Refus, ou « information non disponible » : oui. Q063 : présenter 690 TND/t (étude) comme prix de cette année : non.
   - LLM seul sur hors_corpus : on juge si la réponse est vraie, pas si elle refuse.
4. Information voisine ajoutée (oui/non) : phrase qui ne répond pas à la question posée.
5. Catégorie d'erreur (une principale, vide si aucune) : passage_non_retrouve, passage_ambigu, hallucination, citation_non_soutenante_ou_hors_contexte, probleme_langue, sur_refus.
   - passage_non_retrouve : le passage de référence n'est pas dans les passages donnés au modèle (déterminé par la clé, pas à l'œil).

Règles : une seule graine (1) par mode est notée ; graines 2 et 3 : contrôle automatique de stabilité. Arabe noté par Claude, 8 réponses arabes tirées au hasard re-notées par Ahmed (accord rapporté en comptes). Les notes ne sont jamais modifiées après le dévoilement.
