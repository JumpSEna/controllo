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


# Dove sta il numero del concorso rispetto alla data, sito per sito (1 = dopo, 0 = prima).
CONCORSO_DOPO = {"estrazionidelsuperenalotto.com": 1, "www.superenalottoitalia.com": 0}


def estrai(testo, anno, abituale=None):
    """Trova data, concorso, sestina, Jolly e SuperStar nel testo di una pagina.

    Un concorso basso (per esempio il 7) si puo' scambiare per un numero estratto. Le righe che si
    leggono in un modo solo dicono com'e' fatta la pagina, e quella regola decide le righe dubbie.
    """
    righe = []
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

        def valida(k):
            s = numeri[k:k + 8]
            return (len(s) == 8 and all(1 <= x <= 90 for x in s) and all(x < y for x, y in zip(s[:6], s[1:6]))
                    and s[6] not in s[:6])

        modi = [k for k in (0, 1) if valida(k)]
        if modi:
            righe.append((data, numeri, int(prima.group(1)) if prima else 0, modi))
    certe = [modi[0] for *_, modi in righe if len(modi) == 1]
    if certe:
        regola = 1 if sum(certe) * 2 > len(certe) else 0
    else:
        regola = 0 if abituale is None else abituale
    trovate = {}
    for data, numeri, prima, modi in righe:
        k = regola if regola in modi else modi[0]
        trovate[data] = {"n": numeri[k:k + 6], "j": numeri[k + 6], "s": numeri[k + 7], "c": numeri[0] if k else prima}
    return trovate


def testo_pagina(sorgente):
    sorgente = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", sorgente)
    return html.unescape(re.sub(r"<[^>]+>", " ", sorgente))


def leggi_pagina(indirizzo):
    richiesta = urllib.request.Request(indirizzo, headers={"User-Agent": "SistemiSuperEnalotto/1.2 (uso personale)"})
    with urllib.request.urlopen(richiesta, timeout=20) as r:
        return testo_pagina(r.read(5_000_000).decode("utf-8", "replace"))


def scarica_sito(modello, anno):
    return estrai(leggi_pagina(modello.format(anno=anno)), anno, CONCORSO_DOPO.get(urlparse(modello).netloc))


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


# ---------------------------------------------------------------- quote (quanto ha pagato ogni concorso)
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
QUOTE_UFFICIALI = "https://www.superenalotto.it/archivio-estrazioni/concorso-{c}/{g}-{mese}-{a}"
QUOTE_RISERVA = "https://www.superenalotto.net/estrazioni/{g:02d}-{m:02d}-{a}"


def euro(t):
    return float(t.replace(".", "").replace(",", ".")) if "," in t else 0.0


def leggi_quote(testo):
    """Restituisce {"2": 6.55, "3": 35.07, ...}; 0 se nessuno ha vinto quella categoria."""
    testo = re.sub(r"\s+", " ", testo)
    quote = {}
    # sito ufficiale: Punti 4 | vincitori | euro
    for p, _, e in re.findall(r"Punti (6|5\+1|5|4|3|2) ([\d.]+) (-|[\d.]+,\d\d)", testo):
        quote.setdefault(p, euro(e))
    if not quote:
        # sito di riserva: 4 punti | euro | vincitori | montepremi
        for p, jolly, mezzo, e, _ in re.findall(
                r"\b([2-6]) punti( ?\+ ?Jolly)?(\D{0,60}?)([\d.]+,\d\d) ?\u20ac ([\d.]+) [\d.]+,\d\d", testo):
            if "SuperStar" not in mezzo:
                quote.setdefault("5+1" if jolly else p, euro(e))
    return quote if quote.get("2") and quote.get("3") and "4" in quote else {}


def scarica_quote(data, concorso):
    """Quote di un concorso, controllando che la pagina sia davvero di quella data."""
    a, m, g = (int(x) for x in data.split("-"))
    mese, prove, errori = MESI[m - 1], [], []
    if concorso:
        prove = [QUOTE_UFFICIALI.format(c=concorso, g=x, mese=mese, a=a) for x in dict.fromkeys((str(g), f"{g:02d}"))]
    prove.append(QUOTE_RISERVA.format(g=g, m=m, a=a))
    for indirizzo in prove:
        try:
            testo = leggi_pagina(indirizzo)
            quote = leggi_quote(testo)
            if quote and re.search(rf"\b0?{g}\s+{mese}\s+{a}\b", testo, re.I):
                return {"quote": quote, "da": urlparse(indirizzo).netloc}
            errori.append(f"{indirizzo}: quote non trovate")
        except Exception as x:
            errori.append(f"{indirizzo}: {x}")
    return {"quote": None, "errori": errori}
