import json, re, unicodedata, html, urllib.request
from collections import Counter
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

AHORA = datetime.now(timezone.utc)
MAX_HORAS = 36
STOP = set("para como pero sobre entre desde hasta tras with from that this have will over after into about they their what when where been more than your".split())

def local(tag):
    return tag.rsplit("}", 1)[-1]

def fecha(txt):
    if not txt:
        return None
    try:
        d = parsedate_to_datetime(txt)
    except Exception:
        try:
            d = datetime.fromisoformat(txt.strip().replace("Z", "+00:00"))
        except Exception:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

def tokens(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return {w for w in re.findall(r"[a-z0-9]{4,}", t) if w not in STOP}

def parsear(datos, f):
    notas = []
    for e in ET.fromstring(datos).iter():
        if local(e.tag) not in ("item", "entry"):
            continue
        t = {}
        for h in e:
            k = local(h.tag)
            if k == "link":
                t.setdefault("link", h.get("href") or (h.text or "").strip())
            elif k == "title":
                t.setdefault("titulo", (h.text or "").strip())
            elif k in ("pubDate", "published", "updated", "date"):
                t.setdefault("fecha", (h.text or "").strip())
        titulo = html.unescape(re.sub(r"<[^>]+>", "", t.get("titulo", ""))).strip()
        if titulo and t.get("link"):
            notas.append({"titulo": titulo, "link": t["link"], "fecha": fecha(t.get("fecha")) or AHORA,
                          "fuente": f["nombre"], "tema": f["tema"], "peso": f["peso"], "tk": tokens(titulo)})
    return notas

def similares(a, b):
    c = len(a & b)
    return c >= 3 or (c >= 2 and c / max(1, min(len(a), len(b))) >= 0.6)

def agrupar(notas):
    grupos = []
    for n in sorted(notas, key=lambda x: x["fecha"], reverse=True):
        for g in grupos:
            if any(similares(n["tk"], m["tk"]) for m in g):
                g.append(n)
                break
        else:
            grupos.append([n])
    return grupos

def resumir(g):
    por_fuente = {}
    for m in g:
        por_fuente.setdefault(m["fuente"], m)
    rep = max(por_fuente.values(), key=lambda m: (m["peso"], m["fecha"]))
    horas = (AHORA - max(m["fecha"] for m in g)).total_seconds() / 3600
    tema = Counter(m["tema"] for m in por_fuente.values()).most_common(1)[0][0]
    peso_total = sum(m["peso"] for m in por_fuente.values())
    puntaje = min(peso_total, 8) * 2 + max(0, 1 - horas / MAX_HORAS) * 3 + (0 if tema == "mundo" else 1)
    return {"tema": tema, "titulo": rep["titulo"], "link": rep["link"], "medios": len(por_fuente),
            "fuentes": [{"n": k, "link": v["link"]} for k, v in por_fuente.items()],
            "horas": round(horas, 1), "puntaje": puntaje}

def elegir(grupos, cuantos=7, por_tema=2):
    top, cuenta = [], Counter()
    for minimo in (2, 1):
        for g in sorted(grupos, key=lambda x: x["puntaje"], reverse=True):
            if len(top) >= cuantos or (minimo == 1 and len(top) >= 5):
                break
            if g in top or g["medios"] < minimo or cuenta[g["tema"]] >= por_tema:
                continue
            top.append(g)
            cuenta[g["tema"]] += 1
    return top

def main():
    fuentes = json.load(open("fuentes.json", encoding="utf-8"))
    notas, errores = [], []
    for f in fuentes:
        try:
            req = urllib.request.Request(f["url"], headers={"User-Agent": "Mozilla/5.0 (lector-noticias)"})
            datos = urllib.request.urlopen(req, timeout=20).read()
            notas += parsear(datos, f)
        except Exception as e:
            errores.append(f["nombre"])
            print("FALLO", f["nombre"], e)
    notas = [n for n in notas if (AHORA - n["fecha"]).total_seconds() < MAX_HORAS * 3600]
    grupos = [resumir(g) for g in agrupar(notas)]
    top = elegir(grupos)
    for g in top:
        g["porque"] = ("La cubren %d fuentes." % g["medios"]) if g["medios"] > 1 else "La publicó una sola fuente, pero es de tus temas."
    resto = sorted([g for g in grupos if g not in top], key=lambda g: g["horas"])[:80]
    for g in top + resto:
        g.pop("puntaje", None)
    json.dump({"generado": AHORA.isoformat(), "top": top, "resto": resto, "errores": errores},
              open("noticias.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("Notas:", len(notas), "Grupos:", len(grupos), "Fallaron:", errores)

if __name__ == "__main__":
    main()
