from pathlib import Path
from typing import List, Optional
import os
from langsmith import traceable

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from contextlib import asynccontextmanager
from fastapi.params import Form
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from backend.ingestion.document_ingestion import DocumentIngestion
from backend.logger import GLOBAL_LOGGER as log
from backend.retrieval.retrieval import ConversationalRAG
from backend.utils.file_ops import FastAPIFileAdapter
from backend.utils.chat_history import init_chat_db, get_chat_history, save_chat_turn


load_dotenv()


FileUploadPath = os.getenv("File_Upload_Path")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_chat_db()
    yield

app = FastAPI(lifespan=lifespan)

BASE_DIR = Path(__file__).resolve().parents[2]

UI_DIR = BASE_DIR/"frontend"

app.mount(
    "/static",
    StaticFiles(directory=UI_DIR/"static"),
    name="static"
)


@app.on_event("startup")
def initialize_database() -> None:
    init_chat_db()


@app.get("/")
def greet():
    return FileResponse(UI_DIR/"index.html")


@app.post("/chat/ingestion")
def document_ingestion(files: List[UploadFile] = File(...),
                       chunk_size=Form(1000),
                       chunk_overlap=Form(200)
                       ):
    try:
        log.info("document ingestion started")

        wrapped = [FastAPIFileAdapter(file)
                   for file in files]  # [obj1,obj2,obj3]
        docingestion = DocumentIngestion()
        docingestion.insertvectordb(
            wrapped, FileUploadPath, int(chunk_size), int(chunk_overlap))
        log.info("Document Ingestion Complted Sucessfully")
        return {"Response": "Document ingestion completed suceeffully", "session_id": docingestion.session_id}

    except Exception as e:
        log.error(f"Documnet ingestion failed {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"indexing failed {str(e)}")


@app.post("/chat/query")
@traceable(name="POST /chat/query", run_type="chain")
def ChatQuery(question=Form(...), session_id: Optional[str] = Form(None)):
    try:
        log.info("calling chatquery method")
        cr = ConversationalRAG()
        # fetching history from database
        chat_history = get_chat_history(session_id, 30)
        answer = cr.Chat(question, chat_history)
        # insert chat history into database
        save_chat_turn(session_id, question, answer)

        log.info("completed chat method calling and got  the response successfully")
        return {"answer": answer}

    except Exception as e:
        log.error(f"chat query failed : {str(e)}")
        raise HTTPException(
            status_code=500, detail=f"chat query failed : {str(e)}")
