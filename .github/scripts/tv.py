#!/usr/bin/env python3
"""Génère tv.json (programme TV des chaînes françaises) à partir du flux XMLTV de xmltvfr.fr.

Utilisé par la tâche GitHub .github/workflows/tv.yml. Bibliothèque standard uniquement.
Usage : python3 tv.py [fichier_xmltv_local] (sans argument : téléchargement)
"""
import gzip, io, json, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime

URL = "https://xmltvfr.fr/xmltv/xmltv_fr.xml.gz"   # ~400 chaînes reçues en France
OUT = "tv.json"
AVANT, APRES = 6 * 3600, 34 * 3600                  # fenêtre gardée autour de l'heure de génération

# Ordre officiel de la TNT gratuite (numéros 1 à 25)
TNT = ["TF1.fr", "France2.fr", "France3.fr", "France4.fr", "France5.fr", "M6.fr", "Arte.fr",
       "LaChaineParlementaire.fr", "W9.fr", "TMC.fr", "NT1.fr", "Gulli.fr", "BFMTV.fr", "CNews.fr",
       "LCI.fr", "FranceInfo.fr", "CStar.fr", "T18.fr", "NOVO19.fr", "TF1SeriesFilms.fr",
       "LEquipe21.fr", "6ter.fr", "Numero23.fr", "RMCDecouverte.fr", "Cherie25.fr"]
CANAL = re.compile(r"canal\s?\+|canalplus|canal\s?j\b|cin[ée]\s?\+|cineplus|planete|polar\s?\+|"
                   r"comedie\s?\+|^seasons|piwi|teletoon|infosport|\bocs\b", re.I)


def ts(s):
    """'20261202211000 +0100' -> secondes epoch."""
    s = s.strip()
    fmt = "%Y%m%d%H%M%S %z" if " " in s else "%Y%m%d%H%M%S"
    return int(datetime.strptime(s, fmt).timestamp())


def ouvrir(src):
    if src:
        data = open(src, "rb").read()
    else:
        req = urllib.request.Request(URL, headers={"User-Agent": "MonCine-tv/1.0 (GitHub Action)"})
        data = urllib.request.urlopen(req, timeout=180).read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return io.BytesIO(data)


def main():
    now = int(time.time())
    lo, hi = now - AVANT, now + APRES
    chans, progs = {}, {}
    for _, el in ET.iterparse(ouvrir(sys.argv[1] if len(sys.argv) > 1 else None)):
        if el.tag == "channel":
            ic = el.find("icon")
            chans[el.get("id")] = {"n": (el.findtext("display-name") or el.get("id")).strip(),
                                   "i": ic.get("src") if ic is not None else ""}
            el.clear()
        elif el.tag == "programme":
            try:
                a, b = ts(el.get("start")), ts(el.get("stop") or el.get("start"))
            except (TypeError, ValueError):
                el.clear(); continue
            if b > lo and a < hi and (el.findtext("category") or "").strip() != "Pas de diffusion":
                p = [a, b, (el.findtext("title") or "").strip(), (el.findtext("category") or "").strip()]
                sub = (el.findtext("sub-title") or "").strip()
                ep = ""
                for e in el.findall("episode-num"):
                    if e.get("system") == "onscreen":
                        ep = (e.text or "").strip()
                yr = (el.findtext("date") or "").strip()[:4]
                p += [sub[:80], ep, yr]
                while p and p[-1] == "":
                    p.pop()
                progs.setdefault(el.get("channel"), []).append(p)
            el.clear()

    def groupe(cid):
        if cid in TNT:
            return 0
        return 1 if CANAL.search(cid) or CANAL.search(chans[cid]["n"]) else 2

    ids = [c for c in chans if progs.get(c)]
    def rang(c):  # dans Canal+ : Canal+ d'abord, les « Live » à la fin
        n = chans[c]["n"].lower()
        return 0 if c == "CanalPlus.fr" else 2 if "live" in n else 1

    def nat(n):  # tri naturel (Live 2 avant Live 10)
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n.lower())]

    ids.sort(key=lambda c: (groupe(c), TNT.index(c) if c in TNT else 0,
                            rang(c) if groupe(c) == 1 else 0, nat(chans[c]["n"])))
    out = {"g": now, "src": "xmltvfr.fr",
           "c": [[c, chans[c]["n"], chans[c]["i"], groupe(c)] for c in ids],
           "p": {c: sorted(progs[c]) for c in ids}}
    if not ids:
        sys.exit("Aucun programme trouvé : tv.json non modifié")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(ids)} chaînes, {sum(len(v) for v in progs.values())} programmes")


if __name__ == "__main__":
    main()
