from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sow_generator import SOWDocument, generate_sow, render_sow_markdown

app = FastAPI(title="Meeting-to-SOW Generator", version="1.0.0")


class SOWRequest(BaseModel):
    transcript: str
    client_name: str = "Client"


class SOWResponse(BaseModel):
    sow: SOWDocument
    markdown: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/generate-sow", response_model=SOWResponse)
def create_sow(req: SOWRequest):
    if not req.transcript.strip():
        raise HTTPException(status_code=400, detail="Transcript cannot be empty.")
    try:
        sow = generate_sow(transcript=req.transcript, client_name=req.client_name)
        md = render_sow_markdown(sow)
        return SOWResponse(sow=sow, markdown=md)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))