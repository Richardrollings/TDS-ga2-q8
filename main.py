from fastapi import FastAPI
from pydantic import BaseModel
import ollama
import json
import re

app = FastAPI()


class InvoiceRequest(BaseModel):
    text: str


class InvoiceResponse(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


@app.post("/extract", response_model=InvoiceResponse)
def extract(req: InvoiceRequest):

    if not req.text.strip():
        return InvoiceResponse(
            vendor="",
            amount=0,
            currency="USD",
            date=""
        )

    prompt = f"""
Extract the invoice information.

Return ONLY valid JSON.

Schema:

{{
    "vendor":"",
    "amount":0,
    "currency":"",
    "date":"YYYY-MM-DD"
}}

Invoice:

{req.text}
"""

    response = ollama.chat(
        model="llama3.2",
        messages=[
            {
                "role": "user",
                "content": prompt
            }
        ]
    )

    content = response["message"]["content"]

    # Find JSON if model adds extra text
    match = re.search(r"\{.*\}", content, re.S)

    if match:
        content = match.group()

    try:
        data = json.loads(content)
    except:
        data = {
            "vendor": "",
            "amount": 0,
            "currency": "USD",
            "date": ""
        }

    return InvoiceResponse(
        vendor=str(data.get("vendor", "")),
        amount=float(data.get("amount", 0)),
        currency=str(data.get("currency", "USD")).upper(),
        date=str(data.get("date", "")),
    )
