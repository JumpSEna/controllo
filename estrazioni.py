"""Lettura delle estrazioni dai siti. Usato dal programma e dall'aggiornamento automatico su GitHub."""
import datetime
import html
import re
import urllib.request
from urllib.parse import urlparse

# Siti da cui leggere le estrazioni: se uno cambia indirizzo si corregge qui.
SITI = [
    "https://estrazionidelsuperenalotto.com/estrazioni/{anno}",
    "https://www.superenalottoitalia.com/estrazioni/{anno}/",
]


def estrai(testo, anno):
    """Trova data, concorso, sestina, Jolly e SuperStar nel testo di una pagina."""
    trovate = {}
    date = list(re.finditer(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", testo))
    for i, m in enumerate(date):
        giorno, mese, a = (int(x) for x in m.groups())
        if a != anno:
            continue
        try:
            data = datetime.date(a, mese, giorno).isoformat()
        except ValueError:
            continue
        fine = date[i + 1].start() if i + 1 < len(date) else len(testo)
        numeri = [int(x) for x in re.findall(r"\d+", testo[m.end():fine])][:9]
        prima = re.search(r"(\d+)\D{0,12}$", testo[max(0, m.start() - 20):m.start()])

        def sestina(k):
            s = numeri[k:k + 6]
            return len(s) == 6 and all(1 <= x <= 90 for x in s) and all(x < y for x, y in zip(s, s[1:]))

        # concorso dopo la data (primo sito) oppure prima della data (secondo sito)
        inizio = 1 if sestina(1) and (not sestina(0) or not prima) else 0
        if not sestina(inizio):
            continue
        coda = numeri[inizio + 6:inizio + 8]
        if len(coda) < 2 or not all(1 <= x <= 90 for x in coda) or coda[0] in numeri[inizio:inizio + 6]:
            continue
        trovate[data] = {"n": numeri[inizio:inizio + 6], "j": coda[0], "s": coda[1],
                         "c": numeri[0] if inizio else (int(prima.group(1)) if prima else 0)}
    return trovate


def testo_pagina(sorgente):
    sorgente = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", sorgente)
    return html.unescape(re.sub(r"<[^>]+>", " ", sorgente))


def scarica_sito(modello, anno):
    richiesta = urllib.request.Request(modello.format(anno=anno), headers={"User-Agent": "SistemiSuperEnalotto/1.1 (uso personale)"})
    with urllib.request.urlopen(richiesta, timeout=20) as r:
        return estrai(testo_pagina(r.read(5_000_000).decode("utf-8", "replace")), anno)


def scarica_anno(anno, giorno=None):
    """Prova i siti in ordine; passa al successivo se manca il giorno richiesto."""
    tutte, errori = {}, []
    for modello in SITI:
        sito = urlparse(modello).netloc
        try:
            nuove = scarica_sito(modello, anno)
            for data, e in nuove.items():
                tutte.setdefault(data, {**e, "da": sito})
            if nuove and (not giorno or giorno in tutte):
                break
            if not nuove:
                errori.append(f"{sito}: nessuna estrazione riconosciuta")
        except Exception as x:  # rete assente, sito cambiato...
            errori.append(f"{sito}: {x}")
    return {"estrazioni": tutte, "errori": errori}
