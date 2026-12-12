"""Teste: mostra quais consultas o Mercado Livre aceita para este app."""
import os

import requests

API = "https://api.mercadolibre.com"


def get(rotulo, url, tk=None, **params):
    h = {"Authorization": f"Bearer {tk}"} if tk else {}
    try:
        r = requests.get(url, headers=h, params=params, timeout=30)
        print(f"[{r.status_code}] {rotulo}\n    {r.text[:300]}\n")
        return r
    except Exception as e:
        print(f"[falhou] {rotulo}: {e}\n")


r = requests.post(f"{API}/oauth/token", timeout=30, data={
    "grant_type": "client_credentials",
    "client_id": os.environ["ML_CLIENT_ID"],
    "client_secret": os.environ["ML_CLIENT_SECRET"],
})
print("token:", r.status_code)
tk = r.json().get("access_token") if r.ok else None

q = "fone bluetooth jbl"
get("busca de anúncios COM token", f"{API}/sites/MLB/search", tk, q=q, limit=3)
get("busca de anúncios SEM token", f"{API}/sites/MLB/search", None, q=q, limit=3)
p = get("busca de produtos (catálogo) COM token", f"{API}/products/search", tk,
        status="active", site_id="MLB", q=q)
try:
    pid = p.json()["results"][0]["id"]
    get("detalhe do produto", f"{API}/products/{pid}", tk)
    get("ofertas do produto", f"{API}/products/{pid}/items", tk)
except Exception as e:
    print("sem produto para detalhar:", e)
