"""Bot de ofertas: busca produtos na Shopee e posta no canal do Telegram."""
import datetime as dt
import hashlib
import html
import json
import math
import os
import random
import time

import requests

URL = "https://open-api.affiliate.shopee.com.br/graphql"
APP_ID = os.environ.get("SHOPEE_APP_ID", "").strip()
SECRET = os.environ.get("SHOPEE_SECRET", "").strip()
TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CANAL = os.environ.get("TG_CANAL", "").strip()
DRY = os.environ.get("DRY_RUN") == "1"
HIST = "historico_ofertas.json"
MAX_POSTS = 3          # ofertas por execução
DIAS_SEM_REPETIR = 7
MIN_VENDAS = 50
MIN_NOTA = 4.5

# categoria: (hashtag, [(busca, preço mínimo, preço máximo em R$)])
CATEGORIAS = {
    "Eletrônicos": ("#eletronicos", [
        ("fone bluetooth", 60, 400), ("smartwatch", 80, 500),
        ("caixa de som bluetooth", 60, 500), ("power bank", 60, 300)]),
    "Casa": ("#casa", [
        ("jogo de panelas", 120, 900), ("faqueiro", 60, 400),
        ("frigideira antiaderente", 50, 300), ("air fryer", 200, 900)]),
    "Carro": ("#carro", [
        ("kit limpeza automotiva", 40, 300), ("aspirador automotivo", 50, 300),
        ("cera automotiva", 25, 200), ("lavadora alta pressão", 150, 900)]),
    "Ferramentas": ("#ferramentas", [
        ("furadeira", 100, 600), ("parafusadeira", 100, 600),
        ("kit de ferramentas", 60, 500), ("jogo de chaves", 40, 300)]),
}
EXCLUIR = ["capa", "case ", "película", "adesivo", "refil", "reposição", "peça",
           "miniatura", "brinquedo", "almofada", "espuma", "só a ", "somente a "]
CAMPOS = [
    "itemId productName price priceMin priceMax priceDiscountRate sales ratingStar imageUrl offerLink",
    "itemId productName price priceMin priceMax sales ratingStar imageUrl offerLink",
    "itemId productName price priceMin priceMax priceDiscountRate sales imageUrl offerLink",
    "itemId productName price priceMin priceMax priceDiscountRate ratingStar imageUrl offerLink",
]


def consulta(query):
    payload = json.dumps({"query": query}, separators=(",", ":"))
    ts = str(int(time.time()))
    sig = hashlib.sha256((APP_ID + ts + payload + SECRET).encode()).hexdigest()
    h = {"Content-Type": "application/json",
         "Authorization": f"SHA256 Credential={APP_ID}, Timestamp={ts}, Signature={sig}"}
    r = requests.post(URL, data=payload, headers=h, timeout=30)
    return r.json()


def buscar(palavra):
    for campos in CAMPOS:
        q = ('{ productOfferV2(keyword: %s, sortType: 2, page: 1, limit: 30) '
             '{ nodes { %s } } }' % (json.dumps(palavra, ensure_ascii=False), campos))
        for tentativa in range(3):
            d = consulta(q)
            erros = d.get("errors")
            if not erros:
                return d["data"]["productOfferV2"]["nodes"]
            codigo = (erros[0].get("extensions") or {}).get("code")
            print("aviso:", palavra, codigo, str(erros[0].get("message"))[:80])
            if codigo != 10000:
                break
            time.sleep(2)
    return []


def num(x, padrao=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return padrao


def valido(n, pmin, pmax):
    preco = num(n.get("price"))
    nome = (n.get("productName") or "").lower()
    if not (pmin <= preco <= pmax) or not n.get("offerLink"):
        return False
    if any(p in nome for p in EXCLUIR):
        return False
    if "sales" not in n and "ratingStar" not in n:
        return False
    if "sales" in n and num(n["sales"]) < MIN_VENDAS:
        return False
    if num(n.get("ratingStar")) and num(n["ratingStar"]) < MIN_NOTA:
        return False
    return True


def pontos(n):
    return (num(n.get("priceDiscountRate")) + 10 * math.log10(num(n.get("sales")) + 1)
            + 10 * max(num(n.get("ratingStar"), 4) - 4, 0))


def uid(n):
    return str(n.get("itemId") or n["offerLink"])


def registrar(hist, n, hoje):
    item = hist.setdefault(uid(n), {"n": n["productName"], "h": []})
    item["h"] = [e for e in item["h"] if e["d"] != hoje.isoformat()]
    item["h"].append({"d": hoje.isoformat(), "p": num(n["price"])})
    item["h"] = item["h"][-45:]
    return item


def selo_menor_preco(item, preco, hoje):
    corte = (hoje - dt.timedelta(days=30)).isoformat()
    passado = [e for e in item["h"] if corte <= e["d"] < hoje.isoformat()]
    if len(passado) < 3 or preco > min(e["p"] for e in passado):
        return None
    dias = (hoje - min(dt.date.fromisoformat(e["d"]) for e in passado)).days
    return f"📉 Menor preço dos últimos {min(dias, 30)} dias que acompanhamos"


def pode_postar(item, preco, hoje):
    ult = item.get("post")
    if not ult:
        return True
    dias = (hoje - dt.date.fromisoformat(ult["d"])).days
    return dias >= DIAS_SEM_REPETIR or preco <= ult["p"] * 0.9


def curto(t, limite=100):
    t = (t or "").strip()
    return t if len(t) <= limite else t[:limite].rsplit(" ", 1)[0] + "…"


def formatar(n, tag, selo):
    nome = html.escape(curto(n["productName"]))
    linhas = [f"🔥 <b>{nome}</b>", "", f"💰 <b>R$ {num(n['price']):.2f}</b>".replace(".", ",", 1)]
    desc = num(n.get("priceDiscountRate"))
    if desc >= 5:
        linhas.append(f"🏷️ {desc:.0f}% OFF")
    if num(n.get("ratingStar")):
        linhas.append(f"⭐ {num(n['ratingStar']):.1f} | {int(num(n.get('sales')))} vendidos")
    if selo:
        linhas.append(selo)
    linhas += ["", f"🛒 {html.escape(n['offerLink'])}", "",
               f"{tag} · Link de afiliado. Preço e estoque podem mudar."]
    return "\n".join(linhas)


def enviar(n, texto):
    api = f"https://api.telegram.org/bot{TG_TOKEN}"
    botao = json.dumps({"inline_keyboard": [[{"text": "🛒 Ver oferta", "url": n["offerLink"]}]]})
    base = {"chat_id": TG_CANAL, "parse_mode": "HTML", "reply_markup": botao}
    if n.get("imageUrl"):
        r = requests.post(f"{api}/sendPhoto", timeout=30, data={
            **base, "photo": n["imageUrl"], "caption": texto[:1024]})
        if r.ok:
            return
        print("foto falhou, enviando só texto:", r.text[:150])
    r = requests.post(f"{api}/sendMessage", timeout=30, data={**base, "text": texto})
    r.raise_for_status()


def escolher(candidatos):
    """Revezamento entre categorias, melhores pontuações primeiro."""
    filas = {c: sorted(v, key=lambda x: -x[0]) for c, v in candidatos.items() if v}
    ordem = list(filas)
    random.shuffle(ordem)
    escolhidos = []
    while len(escolhidos) < MAX_POSTS and any(filas.values()):
        for c in ordem:
            if filas[c] and len(escolhidos) < MAX_POSTS:
                escolhidos.append((c, filas[c].pop(0)[1]))
    return escolhidos


def main():
    hoje = dt.date.today()
    try:
        hist = json.load(open(HIST, encoding="utf-8"))
    except FileNotFoundError:
        hist = {}
    candidatos = {}
    vistos = set()
    for cat, (tag, buscas) in CATEGORIAS.items():
        candidatos[cat] = []
        for palavra, pmin, pmax in buscas:
            try:
                nodes = buscar(palavra)
            except Exception as e:
                print("erro na busca", palavra, e)
                continue
            for n in nodes:
                if not valido(n, pmin, pmax) or uid(n) in vistos:
                    continue
                vistos.add(uid(n))
                item = registrar(hist, n, hoje)
                if pode_postar(item, num(n["price"]), hoje):
                    candidatos[cat].append((pontos(n), n))
            time.sleep(2)
    for cat, n in escolher(candidatos):
        item = hist[uid(n)]
        tag = CATEGORIAS[cat][0]
        selo = selo_menor_preco(item, num(n["price"]), hoje)
        texto = formatar(n, tag, selo)
        if DRY:
            print("---- (teste, não postado) ----\n" + texto + "\n")
        else:
            enviar(n, texto)
            item["post"] = {"d": hoje.isoformat(), "p": num(n["price"])}
            print("postado:", n["productName"][:60])
    corte = (hoje - dt.timedelta(days=45)).isoformat()
    hist = {k: v for k, v in hist.items() if v["h"] and v["h"][-1]["d"] >= corte}
    json.dump(hist, open(HIST, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
