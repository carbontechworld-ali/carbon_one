from pathlib import Path
from landingai_ade import LandingAIADE
import re
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
# 1) upload
#uploaded = files.upload()
#filename = list(uploaded.keys())[0]

# 2) connect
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
def parse(filename):
    resp = client.parse(
        document=Path(filename),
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
        print(line)

# 4) print like ADE UI
def print_ADE_UI(resp):
    for i, ch in enumerate(resp.chunks, start=1):
        chunk_type = (getattr(ch, "type", "text") or "text").capitalize()
        print(f"{i} - {chunk_type}")

        text = clean_anchor(ch.markdown)

        if chunk_type.lower() == "table":
            rows = html_table_to_rows(text)
            print_table(rows)
        else:
            print(text)

        print()  # blank line