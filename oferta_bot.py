"""Bot de ofertas: busca produtos na Shopee e posta no canal do Telegram."""
import datetime as dt
import hashlib
import html
import json
import math
import os
import random
import re
import time

import requests

URL = "https://open-api.affiliate.shopee.com.br/graphql"
APP_ID = os.environ.get("SHOPEE_APP_ID", "").strip()
SECRET = os.environ.get("SHOPEE_SECRET", "").strip()
TG_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TG_CANAL = os.environ.get("TG_CANAL", "").strip()
DRY = os.environ.get("DRY_RUN") == "1"
HIST = "historico_ofertas.json"
MAX_POSTS = 1          # ofertas por execução (o agendamento roda a cada 20 minutos)
BUSCAS_POR_RODADA = int(os.environ.get("BUSCAS", "15"))  # 0 = faz todas as buscas
DIAS_SEM_REPETIR = 7
MIN_VENDAS = 50
MIN_NOTA = 4.5

# categoria: (hashtag, [(busca, preço mínimo, preço máximo em R$, [palavras permitidas])])
# o 4º item é opcional: libera palavras que o filtro EXCLUIR normalmente bloqueia
CATEGORIAS = {
    "Eletrônicos": ("#eletronicos", [
        ("fone bluetooth", 60, 400), ("smartwatch", 80, 500),
        ("caixa de som bluetooth", 60, 500), ("power bank", 60, 300),
        ("fone de ouvido sem fio", 50, 400), ("fone bluetooth jbl", 80, 500),
        ("fone bluetooth lenovo", 40, 300), ("relógio inteligente", 80, 500),
        ("smartwatch amazfit", 150, 900), ("caixa de som jbl", 100, 800),
        ("caixa de som portátil", 50, 500), ("teclado mecânico", 80, 500),
        ("mouse gamer", 40, 300), ("mouse sem fio", 30, 200),
        ("controle de videogame", 60, 400), ("controle bluetooth celular", 60, 300),
        ("projetor", 150, 1000), ("projetor portátil", 150, 1000),
        ("câmera wifi", 50, 300), ("câmera de segurança wifi", 60, 350),
        ("microfone", 40, 400), ("microfone lapela sem fio", 40, 300),
        ("roteador wifi", 80, 500), ("roteador tp-link", 80, 500),
        ("webcam full hd", 60, 400), ("suporte para notebook", 30, 250),
        ("hub usb c", 40, 300), ("mouse pad gamer", 20, 150)]),
    "Casa": ("#casa", [
        ("jogo de panelas", 120, 900), ("faqueiro", 60, 400),
        ("frigideira antiaderente", 50, 300), ("air fryer", 200, 900),
        ("jogo de panelas antiaderente", 150, 900), ("jogo de panelas tramontina", 200, 1200),
        ("panela de pressão", 80, 500), ("panela de pressão elétrica", 250, 800),
        ("frigideira tramontina", 60, 300), ("air fryer mondial", 250, 800),
        ("air fryer philco", 250, 800), ("air fryer 12 litros", 300, 900),
        ("liquidificador", 80, 500), ("liquidificador portátil", 30, 200),
        ("cafeteira elétrica", 70, 500), ("cafeteira expresso", 150, 1200),
        ("sanduicheira", 60, 250), ("pote hermético", 30, 250),
        ("kit potes herméticos", 40, 250), ("organizador de cozinha", 30, 250),
        ("escorredor de louça", 35, 250), ("jogo de talheres", 60, 400),
        ("utensílios de cozinha silicone", 40, 250), ("jogo de facas", 50, 300)]),
    "Ventilação": ("#ventilacao", [
        ("ventilador de mesa", 70, 350), ("ventilador de coluna", 130, 600),
        ("ventilador de parede", 120, 450), ("climatizador de ar", 250, 1500),
        ("umidificador de ar", 40, 300), ("circulador de ar", 150, 600),
        ("piscina inflável", 80, 800), ("ventilador portátil recarregável", 30, 200),
        ("ventilador arno", 100, 500), ("ventilador mondial", 100, 500)]),
    "Carro": ("#carro", [
        ("kit limpeza automotiva", 40, 300), ("aspirador automotivo", 50, 300),
        ("cera automotiva", 25, 200), ("lavadora alta pressão", 150, 900),
        ("suporte de celular veicular", 20, 200), ("suporte de celular moto", 25, 200),
        ("capacete", 100, 600), ("capa de chuva moto", 30, 250, ["capa"]),
        ("capa de chuva motociclista", 40, 250, ["capa"]),
        ("compressor de ar portátil", 80, 500), ("compressor automotivo", 80, 500),
        ("aspirador de pó automotivo", 50, 300), ("acessórios para carro", 25, 300),
        ("acessórios para moto", 30, 400), ("kit ferramentas automotivo", 60, 500),
        ("macaco hidráulico", 80, 500), ("carregador veicular", 25, 200),
        ("câmera de ré", 60, 400)]),
    "Ferramentas": ("#ferramentas", [
        ("furadeira", 100, 600), ("parafusadeira", 100, 600),
        ("kit de ferramentas", 60, 500), ("jogo de chaves", 40, 300),
        ("parafusadeira 21v", 120, 600), ("furadeira de impacto", 100, 600),
        ("chave de impacto", 150, 800), ("jogo de soquetes", 50, 400),
        ("maleta de ferramentas", 80, 500), ("alicate", 30, 250),
        ("jogo de alicates", 50, 300), ("esmerilhadeira", 100, 600),
        ("serra elétrica", 100, 800), ("serra tico-tico", 100, 500),
        ("trena", 15, 120), ("trena a laser", 40, 300),
        ("parafusadeira bosch", 150, 900), ("furadeira black decker", 120, 600),
        ("kit de ferramentas tramontina", 80, 600)]),
    "Beleza": ("#beleza", [
        ("secador de cabelo", 60, 500), ("secador taiff", 120, 600),
        ("escova secadora", 80, 500), ("chapinha", 60, 500),
        ("prancha alisadora", 60, 500), ("máquina de cortar cabelo", 60, 400),
        ("máquina de cortar cabelo profissional", 80, 500), ("barbeador elétrico", 50, 400),
        ("barbeador philips", 100, 600), ("aparador de pelos", 30, 300),
        ("trimmer barba", 40, 300)]),
    "Organização": ("#organizacao", [
        ("sapateira", 50, 400), ("prateleira", 40, 400),
        ("mesa dobrável", 80, 500), ("cadeira dobrável", 60, 400),
        ("cadeira de escritório", 200, 900), ("luminária led", 25, 250),
        ("organizador multiuso", 25, 250), ("varal", 50, 400),
        ("varal de chão", 60, 350), ("espelho decorativo", 50, 500),
        ("espelho de corpo inteiro", 100, 600),
        ("decoração para casa", 30, 300, ["adesivo"])]),
    "Brinquedos": ("#brinquedos", [
        ("carrinho de controle remoto", 60, 500, ["brinquedo", "miniatura"]),
        ("carrinho controle remoto 4x4", 80, 500, ["brinquedo", "miniatura"]),
        ("bicicleta infantil", 250, 900), ("patinete", 100, 600),
        ("brinquedo educativo", 25, 250, ["brinquedo"]),
        ("brinquedos infantis", 25, 250, ["brinquedo", "miniatura"]),
        ("piscina infantil", 80, 600), ("mesa de pebolim", 150, 900),
        ("mesa de ping pong", 200, 1200), ("mesa de jogos", 100, 900)]),
    "Pets": ("#pets", [
        ("cama para cachorro", 40, 350, ["almofada", "espuma"]),
        ("cama para gato", 40, 300, ["almofada", "espuma"]),
        ("bebedouro automático pet", 40, 250), ("fonte bebedouro gato", 50, 300),
        ("comedouro automático", 80, 500), ("comedouro pet", 20, 200),
        ("brinquedo para cachorro", 15, 150, ["brinquedo"]),
        ("brinquedo para gato", 15, 150, ["brinquedo"]),
        ("caixa de transporte pet", 80, 400), ("arranhador para gatos", 40, 400),
        ("coleira peitoral cachorro", 20, 150)]),
}
# palavras inteiras que indicam acessório/peça solta (ex.: "capa", mas não "capacete")
EXCLUIR_RE = re.compile(
    r"\b(capa|case|película|adesivo|refil|reposição|peça|miniatura|brinquedo|almofada|espuma)\b")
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


def valido(n, pmin, pmax, permitir=()):
    preco = num(n.get("price"))
    nome = (n.get("productName") or "").lower()
    if not (pmin <= preco <= pmax) or not n.get("offerLink"):
        return False
    if set(EXCLUIR_RE.findall(nome)) - set(permitir):
        return False
    if "só a " in nome or "somente a " in nome:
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
    linhas += ["", f"🛒 {html.escape(n['offerLink'])}"]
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


def sortear(n):
    """Escolhe n buscas por rodada, revezando as categorias (0 = todas)."""
    if not n:
        return {c: list(b) for c, (t, b) in CATEGORIAS.items()}
    filas = {c: random.sample(b, len(b)) for c, (t, b) in CATEGORIAS.items()}
    plano = {c: [] for c in CATEGORIAS}
    ordem = list(CATEGORIAS)
    random.shuffle(ordem)
    total = 0
    while total < n and any(filas.values()):
        for c in ordem:
            if filas[c] and total < n:
                plano[c].append(filas[c].pop())
                total += 1
    return plano


def main():
    hoje = dt.date.today()
    try:
        hist = json.load(open(HIST, encoding="utf-8"))
    except FileNotFoundError:
        hist = {}
    candidatos = {}
    vistos = set()
    plano = sortear(BUSCAS_POR_RODADA)
    for cat, (tag, buscas) in CATEGORIAS.items():
        candidatos[cat] = []
        for busca in plano[cat]:
            palavra, pmin, pmax = busca[:3]
            permitir = busca[3] if len(busca) > 3 else ()
            try:
                nodes = buscar(palavra)
            except Exception as e:
                print("erro na busca", palavra, e)
                continue
            for n in nodes:
                if not valido(n, pmin, pmax, permitir) or uid(n) in vistos:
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
