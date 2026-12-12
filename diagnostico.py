"""Teste 2: procura onde o preço aparece nas consultas que o app consegue fazer."""
import json
import os

import requests

API = "https://api.mercadolibre.com"


def get(rotulo, url, tk, **params):
    r = requests.get(url, headers={"Authorization": f"Bearer {tk}"},
                     params=params, timeout=30)
    print(f"[{r.status_code}] {rotulo}")
    return r


r = requests.post(f"{API}/oauth/token", timeout=30, data={
    "grant_type": "client_credentials",
    "client_id": os.environ["ML_CLIENT_ID"],
    "client_secret": os.environ["ML_CLIENT_SECRET"],
})
tk = r.json()["access_token"]
print("token:", r.status_code)

r = get("busca de produtos", f"{API}/products/search", tk,
        status="active", site_id="MLB", q="fone bluetooth jbl")
achados = r.json().get("results", [])[:3]

for prod in achados:
    d = get("detalhe " + prod["id"], f"{API}/products/{prod['id']}", tk).json()
    print("   campos:", sorted(d.keys()))
    bb = d.get("buy_box_winner")
    print("   buy_box_winner:", json.dumps(bb, ensure_ascii=False)[:400] if bb else "ausente")
    if bb and bb.get("item_id"):
        g = get("item " + bb["item_id"], f"{API}/items/{bb['item_id']}", tk)
        print("   ", g.text[:200])
    print()
