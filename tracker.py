"""Alerta de menor preço (30 dias) no Mercado Livre, com aviso pelo Telegram."""
import datetime as dt
import json
import os

import requests

API = "https://api.mercadolibre.com"
HIST = "historico.json"
DIAS = 30        # janela de comparação
MIN_DIAS = 3     # mínimo de dias de histórico antes de avisar


def env(nome):
    v = os.getenv(nome)
    if not v:
        raise SystemExit(f"Falta a variável {nome}")
    return v


def token():
    r = requests.post(f"{API}/oauth/token", timeout=30, data={
        "grant_type": "client_credentials",
        "client_id": env("ML_CLIENT_ID"),
        "client_secret": env("ML_CLIENT_SECRET"),
    })
    r.raise_for_status()
    return r.json()["access_token"]


def menor_oferta(tk, termo, pmin, pmax):
    """Menor preço de item novo dentro da faixa informada."""
    r = requests.get(f"{API}/sites/MLB/search", timeout=30,
                     headers={"Authorization": f"Bearer {tk}"},
                     params={"q": termo, "sort": "price_asc", "limit": 50})
    print("ERRO", r.status_code, r.text[:500]) if r.status_code >= 400 else None
    r.raise_for_status()
    for it in r.json().get("results", []):
        if it.get("condition") != "new":
            continue
        if pmin <= it["price"] <= pmax:
            return {"p": it["price"], "t": it["title"], "l": it["permalink"]}
    return None


def avaliar(hist, hoje, preco):
    """True se `preco` é o menor dos últimos DIAS dias (sem contar hoje)."""
    corte = (hoje - dt.timedelta(days=DIAS)).isoformat()
    antes = [e["p"] for e in hist if corte <= e["d"] < hoje.isoformat()]
    return len(antes) >= MIN_DIAS and preco <= min(antes)


def avisar(texto):
    r = requests.post(
        f"https://api.telegram.org/bot{env('TG_TOKEN')}/sendMessage",
        timeout=30, json={"chat_id": env("TG_CHAT"), "text": texto})
    r.raise_for_status()


def ler_produtos():
    for linha in open("produtos.txt", encoding="utf-8"):
        linha = linha.strip()
        if not linha or linha.startswith("#"):
            continue
        partes = [x.strip() for x in linha.split(";")]
        termo = partes[0]
        pmin = float(partes[1]) if len(partes) > 1 and partes[1] else 0
        pmax = float(partes[2]) if len(partes) > 2 and partes[2] else 10**9
        yield termo, pmin, pmax


def main():
    hoje = dt.date.today()
    try:
        dados = json.load(open(HIST, encoding="utf-8"))
    except FileNotFoundError:
        dados = {}
    tk = token()
    for termo, pmin, pmax in ler_produtos():
        oferta = menor_oferta(tk, termo, pmin, pmax)
        if not oferta:
            print(f"Sem resultado: {termo}")
            continue
        hist = dados.setdefault(termo, [])
        alerta = avaliar(hist, hoje, oferta["p"])
        hist[:] = [e for e in hist if e["d"] != hoje.isoformat()]
        hist.append({"d": hoje.isoformat(), "p": oferta["p"]})
        hist[:] = [e for e in hist if e["d"] >= (hoje - dt.timedelta(days=90)).isoformat()]
        print(f"{termo}: R$ {oferta['p']:.2f} {'(ALERTA)' if alerta else ''}")
        if alerta:
            avisar(f"Menor preço dos últimos {DIAS} dias!\n{oferta['t']}\n"
                   f"R$ {oferta['p']:.2f}\n{oferta['l']}")
    json.dump(dados, open(HIST, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
