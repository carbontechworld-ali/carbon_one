from django.http import JsonResponse, FileResponse, Http404
from django.db.models import Prefetch
from django.shortcuts import render, HttpResponse, redirect, get_object_or_404
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.contrib import messages
import requests
import os
from .models import File
from pathlib import Path
from landingai_ade import LandingAIADE
import re
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
import os, json
from openai import OpenAI

client = LandingAIADE(
    apikey="YXZmbmFjNHNlMm5ndXY2OWNqcHQyOmV3czNzQklXWHZCcGRZczFQUzEySXZvT3M3Sm93TFVZ",
    environment="production",
)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for dev only, restrict in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# 3) parse
def parse(uploaded_file):
    resp = client.parse(
        document=uploaded_file,
        model="dpt-2-latest",
    )
    return resp

def clean_anchor(text: str) -> str:
    return re.sub(r"^<a id='[^']+'></a>\s*", "", text.strip())

def html_table_to_rows(html: str):
    """
    html -> list of list of cells
    """
    # split rows
    raw = html.replace("</tr>", "\n").replace("</TD>", "</td>")
    # split cells to tabs
    raw = raw.replace("</td>", "\t")
    # drop tags
    raw = re.sub(r"<[^>]+>", "", raw)
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    rows = [ln.split("\t") for ln in lines]
    # strip spaces in cells
    rows = [[c.strip() for c in row if c.strip() != ""] for row in rows]
    # remove empty rows
    rows = [r for r in rows if r]
    return rows

def print_table(rows):
    res_text = ''
    # find max columns
    max_cols = max(len(r) for r in rows)
    # pad rows
    for r in rows:
        while len(r) < max_cols:
            r.append("")
    # col widths
    col_widths = [0] * max_cols
    for r in rows:
        for j, cell in enumerate(r):
            col_widths[j] = max(col_widths[j], len(cell))
    # print
    for r in rows:
        line = "  ".join(cell.ljust(col_widths[j]) for j, cell in enumerate(r))
        res_text += (line + "\n")
    return res_text

def clean_anchor(text: str) -> str:
    return re.sub(r"^<a id='[^']+'></a>\s*", "", text.strip())

def get_landing_result(resp):
    res_text = ''
    for i, ch in enumerate(resp.chunks, start=1):
        chunk_type = (getattr(ch, "type", "text") or "text").capitalize()

        text = clean_anchor(ch.markdown)
        #text += (f"{i} - {chunk_type}")
        if chunk_type.lower() == "table":
            rows = html_table_to_rows(text)
            res_text += print_table(rows)
        else:
            res_text += (text + '\n')
    print(res_text)
    return res_text.encode('raw_unicode_escape').decode('unicode_escape')

def source_text(resp):
    all_chunks = []
    for ch in resp.chunks:
        txt = ch.markdown or ""
        all_chunks.append(txt.strip())
    source_text = "\n\n".join([t for t in all_chunks if t])
    print(source_text)
    return source_text

# Create your views here.
def base(request):
    return render(request, "base.html")

def home(request):
    return render(request, "home.html")

@csrf_exempt
def AI_scan(request):
    if (request.method != "POST"):
        return JsonResponse({"error": "POST only"}, status=405)

    if ("file" not in request.FILES):
        return JsonResponse({"error": "No file provided"}, status=400)

    uploaded_file = request.FILES["file"]

    try:
        resp = parse((
                    uploaded_file.name,
                    uploaded_file.file,
                    uploaded_file.content_type,
                ))
        
    except requests.RequestException as e:
        return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({
        "result": get_landing_result(resp),  
        "resp_scan" : source_text(resp) 
    })

def doc_class(source_text):
    # ⚠️ put your own key here or in env
    OPENAI_API_KEY = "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"
    os.environ["OPENAI_API_KEY"] = OPENAI_API_KEY
    client = OpenAI(api_key=OPENAI_API_KEY)

    PROMPT_A = """
    You are a carbon-accounting document classifier for C3ARBON. You must handle any commercial or operational document (invoice, receipt, payment proof, fuel/POS slip, utility bill, rental bill, logistics/freight invoice, travel invoice/ticket, service/maintenance invoice, purchase/order-to-cash documents), including messy OCR and mixed languages. Your job is to interpret the document and map it to one standard carbon-accounting row.

    Document-level info (general and universal)
    - document_no: capture the document’s commercial identifier (invoice number, bill number, receipt number, document number, reference number, tax invoice number, faktur, nota, رقم الفاتورة, Nº factura, etc.) that makes the document traceable in the issuer’s system. If the only numbers present are clearly device/session/POS/terminal/pump/transaction lines (for example “TRAN# 171”, “Terminal 02”, “Pump 8”, “Shift 3”), and there is no indication that this is the real document ID, set document_no = null. If several identifiers appear, choose the most commercial / invoice-like one. If none is suitable, set document_no = null.
    - issuer_name: the organization/company/vendor/utility/fuel station/airline/freight/service provider that issued or charged. Prefer the header/company name.
    - issuance_date: the document/invoice/bill/issue date, regardless of label or language.
    - due_date: determine the due date using the following priority:
    1. If there is an explicit due date (e.g. “Due date: 04 July 2025”, “Payment due on 15/09/2024”, “Fällig am …”), use that.
    2. Else, if there is a payment term like “Pay within 30 days”, “Payment terms: 30 days”, “Net 30”, “Net 15”, “Terms: 45 days”, “Zahlbar innerhalb 30 Tagen”, and the invoice date / issue date is present, then calculate due_date = issuance_date + number_of_days_from_terms.
    3. Else, if there is only a billing period (e.g. “Billing period: 01.08.2018 – 31.08.2018”) but no explicit due date and no payment term, keep due_date = null.
    4. Else, if no due date and no terms → due_date = null.
    Always prefer an explicit due date over a calculated one.

    Scope classification (universal)
    Pick exactly one scope based on what the payment is actually for.
    - Scope 1: direct fuel/energy/emission activities owned or controlled by the organization (stationary combustion, mobile combustion, fugitive emissions, process emissions).
    - Scope 2: purchased energy (purchased electricity, purchased steam, purchased district heating, purchased district cooling).
    - Scope 3: all other value-chain goods, services, and activities. Choose the closest recognized Scope 3 sub-class such as purchased goods and services, capital goods, fuel and energy-related activities (not in Scope 1 or 2), upstream transport and distribution, downstream transport and distribution, waste generated in operations, business travel, employee commuting, upstream leased assets, downstream leased assets, processing of sold products, use of sold products, end-of-life treatment of sold products, franchises, investments.

    Very important tie-breaker for services and projects
    - If the document is a renovation, construction, repair, maintenance, installation, fit-out, demolition and disposal, plumbing or electrical work, contractor/service visit, or other project/service performed on an existing building/site/asset/customer location, classify it as Scope 3 and set sub_class = "Purchased Goods & Services".
    - Use sub_class = "Capital Goods" only if the document clearly indicates acquisition or creation of a new long-lived asset or CAPEX item (equipment, machinery, vehicles, IT hardware, plant upgrade that becomes an asset, construction of a new line or unit, explicit CAPEX PO).
    - This tie-breaker overrides weaker signals such as a large total amount or presence of materials.

    Activity and unit (universal, with normalization)
    - Extract the activity quantity and unit exactly as shown in the document. Do not reject unusual/custom units.
    - Accept all unit types: volume, mass, energy, distance, time, service, container, trip, pax, area, custom labels.
    - Then normalize common variants to a short label:
    - L, ltr, litre, liter → L
    - m3, m^3 → m3
    - Nm3 → Nm3
    - Sm3 → Sm3
    - gallon, gal, us gal → gal
    - barrel, bbl → bbl
    - kg, Kg, KG → kg
    - ton, tonne, metric ton, MT → ton
    - kWh, KWH, kwh → kWh
    - MWh → MWh
    - GJ → GJ
    - MJ → MJ
    - km, KM → km
    - ton-km, tonkm, t-km → ton-km
    - anything else → keep the document term, lower-case
    - If the document does not provide a clear physical quantity, set activity_value = 0 and activity_unit = null.

    Total amount paid (tax-inclusive)
    - Extract the final payable amount that the buyer must pay, already including VAT/tax/service/surcharges/shipping when present.
    - Prefer fields like: “Grand Total”, “Total Due”, “Amount Payable”, “Total (incl. VAT)”, “Balance Due”.
    - If several totals appear, choose the largest final one.
    - Detect the currency from symbol/text (IDR, SAR, USD, EUR, SGD, AED, GBP, MYR, etc.).

    EF calculation
    - If activity_value is not 0 and activity_unit is not null → ef_calculation = "physical-based".
    - Otherwise → ef_calculation = "spend-based".

    Confidence
    - high → fields and category are explicit and typical
    - medium → scope is clear but the sub-class is inferred
    - low → OCR is noisy or multiple interpretations are possible

    Return exactly this JSON, with fields in this order, nothing else:
    {
    "document_no": null,
    "issuer_name": null,
    "issuance_date": null,
    "due_date": null,
    "scope": "Scope 1 | Scope 2 | Scope 3",
    "sub_class": null,
    "activity_value": 0,
    "activity_unit": null,
    "amount_total_paid": 0,
    "amount_currency": null,
    "ef_calculation": "physical-based | spend-based",
    "confidence": "high | medium | low"
    }
    """

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": "You are a precise information extractor."},
            {"role": "user", "content": PROMPT_A},
            {"role": "user", "content": f"Document text:\n{source_text}"}
        ],
        temperature=0
    )

    res1 = response.choices[0].message.content.strip()[7:-3]
    res_json =json.loads(res1)
    print(res1)
    print(res_json)
    return res_json

@csrf_exempt
def AI_classify(request):
    if (request.method != "POST"):
        return JsonResponse({"error": "POST only"}, status=405)

    if ("file" not in request.POST):
        return JsonResponse({"error": "No file provided"}, status=400)

    uploaded_file = request.POST["file"]

    try:

        resp = doc_class(uploaded_file)
        
    except requests.RequestException as e:
        return JsonResponse({"error": str(e)}, status=500)

    return JsonResponse({
        "resp_class" : resp
    })

def scan(request):
    return render(request, 'scan.html')

def review(request):
    return render(request, 'review.html')

def classify(request):
    return render(request, 'classify.html')

def export(request):
    return render(request, 'export.html')