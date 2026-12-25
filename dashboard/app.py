"""Local review dashboard. It records decisions; it never applies or merges a patch."""
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware
from dashboard import decisions, evidence, rollout
from dashboard.runs import Busy, Runner
import run_demo

WEB = Path(__file__).resolve().parent / 'web/dist'
Runtime = Literal['python', 'typescript', 'csharp']


class Decision(BaseModel):
    runtime: Runtime
    decision: Literal['approve', 'reject']
    reviewer: str = Field(max_length=120)
    reason: str = Field(default='', max_length=4000)
    acknowledged: bool = False
    meaning_checked: bool = False
    evidence: str | None = None
    active_seconds: float = Field(default=0, ge=0, le=86400)


class Undo(BaseModel):
    runtime: Runtime


class Start(BaseModel):
    case: str


def create(root, web=WEB):
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    app = FastAPI(title='Schema Sentinel', docs_url=None, redoc_url=None, openapi_url=None)
    runner = Runner(root)
    # Only this machine may talk to it: refuse rebinding hosts and writes sent by other sites.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost'])

    @app.middleware('http')
    async def same_origin(request: Request, proceed):
        origin = request.headers.get('origin')
        if request.method != 'GET' and origin and origin.split('://')[-1] != request.headers.get('host'):
            return JSONResponse(dict(detail='Requests from other sites are not accepted.'), status_code=403)
        return await proceed(request)

    def find(identity):
        folder = evidence.discover(root).get(identity)
        if folder is None:
            raise HTTPException(404, 'That change is no longer in the evidence folder.')
        return folder

    def with_review(item, folder):
        record = decisions.load(root, item['id'], folder)
        return dict(item, eligible=decisions.eligible(folder), evidence=decisions.manifest_digest(folder), review=record,
                    rollout=rollout.advice(folder))

    @app.get('/api/changes')
    def changes():
        return [with_review(evidence.summary(key, folder), folder) for key, folder in evidence.discover(root).items()]

    @app.get('/api/change')
    def change(id: str):
        folder = find(id)
        return with_review(evidence.detail(id, folder), folder)

    @app.get('/api/log', response_class=PlainTextResponse)
    def log(id: str):
        path = find(id) / 'run/proposal/validation.log'
        if not path.is_file():
            raise HTTPException(404, 'This run has no validation log.')
        return path.read_text(errors='replace')

    @app.post('/api/decision')
    def decide(id: str, body: Decision):
        folder = find(id)
        flagged = evidence.summary(id, folder)['meaning_flagged']
        try:
            return decisions.decide(root, id, folder, meaning_flagged=flagged, **body.model_dump())
        except decisions.DecisionError as error:
            raise HTTPException(409, str(error)) from error

    @app.post('/api/undo')
    def undo(id: str, body: Undo):
        return decisions.undo(root, id, find(id), body.runtime)

    @app.get('/api/cases')
    def cases():
        return sorted(run_demo.CASES)

    @app.get('/api/run')
    def run():
        return runner.status()

    @app.post('/api/run')
    def start(body: Start):
        try:
            return runner.start(body.case)
        except KeyError as error:
            raise HTTPException(404, 'Unknown change case.') from error
        except Busy as error:
            raise HTTPException(409, str(error)) from error

    if web.is_dir():
        app.mount('/assets', StaticFiles(directory=web / 'assets'), name='assets')

        @app.get('/{path:path}', include_in_schema=False)
        def page(path: str):
            if path.startswith('api/'):
                raise HTTPException(404, 'Not found.')
            return FileResponse(web / 'index.html')
    return app
