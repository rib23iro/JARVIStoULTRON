"""De afspraak waaraan elke AI-module zich houdt.

Een AI-module meldt een object aan met:  jarvis.ai["ai_naam"] = object
Dat object heeft:
  label               naam voor op het scherm
  betaald             True als gebruik geld kost
  geschiedenis_tekens hoeveel gesprek er maximaal wordt meegestuurd
  await status()      None als hij klaar is voor gebruik, anders de reden in gewone taal
  antwoord(systeem, berichten)   geeft het antwoord in stukjes tekst terug
                      berichten: [{"role": "user" of "assistant", "content": "..."}]
Mag ook hebben:
  await kies(vraag, keuzes)   kiest een functie voor een agent. keuzes: {"naam": "omschrijving"}
                      geeft de naam terug, of None als het gewoon een gesprek is
Problemen worden gemeld met AIFout, met een tekst die de gebruiker begrijpt.
"""


class AIFout(Exception):
    pass


AFGEKAPT = " […]"  # het antwoord was langer dan toegestaan
