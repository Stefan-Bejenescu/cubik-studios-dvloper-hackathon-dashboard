from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="AI Backend")

class Prompt(BaseModel):
    prompt: str

@app.get("/")
def home():
    return {"status": "running"}

## TODO: Add more routes to extend the functionality of the backend.
