from fastapi import FastAPI, Depends
from .service import authenticate, list_notes
app = FastAPI()
@app.post("/api/account/login")
def login(user: str):
    return authenticate(user)
@app.get("/api/notes")
def notes(user=Depends(authenticate)):
    return list_notes(user)
