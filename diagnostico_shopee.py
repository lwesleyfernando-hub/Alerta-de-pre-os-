"""Teste: mostra o que a API de afiliados da Shopee devolve (sem imprimir chaves)."""
import hashlib
import json
import os
import time

import requests

URL = "https://open-api.affiliate.shopee.com.br/graphql"
RAW_ID = os.environ["SHOPEE_APP_ID"]
RAW_SECRET = os.environ["SHOPEE_SECRET"]
APP_ID = RAW_ID.strip()
SECRET = RAW_SECRET.strip()
print("tamanho do AppID:", len(APP_ID), "| tamanho da senha:", len(SECRET),
      "| espaços removidos:", len(RAW_ID) - len(APP_ID), "e", len(RAW_SECRET) - len(SECRET))


def consulta(query):
    payload = json.dumps({"query": query}, separators=(",", ":"))
    ts = str(int(time.time()))
    sig = hashlib.sha256((APP_ID + ts + payload + SECRET).encode()).hexdigest()
    h = {"Content-Type": "application/json",
         "Authorization": f"SHA256 Credential={APP_ID}, Timestamp={ts}, Signature={sig}"}
    r = requests.post(URL, data=payload, headers=h, timeout=30)
    print(f"[{r.status_code}]")
    try:
        return r.json()
    except Exception:
        print(r.text[:300])
        return {}


completa = """{ productOfferV2(keyword: "fone bluetooth", sortType: 4, page: 1, limit: 3) {
  nodes { productName price priceMin priceMax offerLink productLink shopName } } }"""
minima = """{ productOfferV2(keyword: "fone bluetooth", limit: 3) {
  nodes { productName price offerLink } } }"""

d = consulta(completa)
if d.get("errors"):
    print("erro na consulta completa:", json.dumps(d["errors"], ensure_ascii=False)[:400])
    d = consulta(minima)
    if d.get("errors"):
        print("erro na consulta mínima:", json.dumps(d["errors"], ensure_ascii=False)[:400])

try:
    for n in d["data"]["productOfferV2"]["nodes"]:
        print("-", n.get("productName", "")[:60], "| preço:", n.get("price"),
              "| min:", n.get("priceMin"), "| max:", n.get("priceMax"),
              "| link de afiliado:", "sim" if n.get("offerLink") else "não")
except Exception as e:
    print("sem produtos para mostrar:", e)
