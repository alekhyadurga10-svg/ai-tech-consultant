import os
from fastapi import FastAPI
from pydantic import BaseModel
from anthropic import AsyncAnthropic
from scraper import load_store, save_store, sync_knowledge

app = FastAPI(title="Task 1 - Knowledge Brain API")
client = AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

class QueryRequest(BaseModel):
    question: str
    top_k: int = 4

class QueryResponse(BaseModel):
    answer: str
    sources: list[str]
    needs_human_review: bool

class ExpertAnswerRequest(BaseModel):
    task_index: int
    expert_answer: str

def retrieve_relevant(question: str, top_k: int = 4) -> list[dict]:
    store = load_store()
    words = {w.lower() for w in question.split() if len(w) > 2}
    scored = []
    for page in store["pages"].values():
        haystack = f"{page['title']} {page['text']} {' '.join(i['alt'] for i in page.get('images', []))}".lower()
        score = sum(1 for w in words if w in haystack)
        if score > 0:
            scored.append((score, page))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in scored[:top_k]]

@app.post("/ingest")
async def ingest_endpoint(limit: int = 30):
    return await sync_knowledge(limit=limit)

@app.post("/query", response_model=QueryResponse)
async def query_endpoint(req: QueryRequest):
    matches = retrieve_relevant(req.question, req.top_k)
    if not matches:
        store = load_store()
        store["human_tasks"].append({"question": req.question, "status": "open"})
        save_store(store)
        return QueryResponse(
            answer="I do not have enough information in the documentation to answer this confidently. I have logged a task for a human expert.",
            sources=[],
            needs_human_review=True,
        )

    context = "\n\n".join(
        f"Title: {m['title']}\nURL: {m['url']}\nImages: {m.get('images', [])}\nContent: {m['text'][:1500]}"
        for m in matches
    )

    msg = await client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=500,
        system="Answer ONLY using the provided help center articles and screenshot descriptions. If the answer is not clearly present, reply with exactly: UNKNOWN",
        messages=[{"role": "user", "content": f"Context:\n{context}\n\nQuestion: {req.question}"}],
    )
    reply = msg.content[0].text.strip()

    if "UNKNOWN" in reply:
        store = load_store()
        store["human_tasks"].append({"question": req.question, "status": "open"})
        save_store(store)
        return QueryResponse(
            answer="I could not confirm this from the help center. A human expert task has been created.",
            sources=[m["url"] for m in matches],
            needs_human_review=True,
        )

    return QueryResponse(
        answer=reply,
        sources=[m["url"] for m in matches],
        needs_human_review=False,
    )

@app.post("/resolve-task")
async def resolve_task(req: ExpertAnswerRequest):
    store = load_store()
    task = store["human_tasks"][req.task_index]
    task["status"] = "resolved"
    custom_url = f"custom://expert-qa/{req.task_index}"
    store["pages"][custom_url] = {
        "url": custom_url,
        "title": f"Expert Q&A: {task['question']}",
        "text": f"Question: {task['question']}\nAnswer: {req.expert_answer}",
        "images": [],
        "hash": str(req.task_index),
    }
    save_store(store)
    return {"status": "learned", "url": custom_url}
    