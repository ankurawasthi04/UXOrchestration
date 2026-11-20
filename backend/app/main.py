from contextlib import asynccontextmanager
import json
import io
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import boto3
import httpx
import jwt
from fastapi import Depends, FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, Response, JSONResponse
from botocore.exceptions import ClientError
from redis import Redis
from rq import Queue
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Agent, AgentPromptVersion, Approval, Asset, AuditEvent, GeneratedFile, KnowledgeBase, KnowledgeChunk, KnowledgeDocument, LLMConfiguration, Project, RuleSet, RuleVersion, Run, RunEvent, RunStatus, UIMode
from app.schemas import AgentCreate, AgentUpdate, EventRead, LLMConfigurationUpdate, ProjectCreate, ProjectRead, ProjectUpdate, RunCreate, RunRead
from app.services.llm import ASSET_CATEGORIES, analyze_srs_with_llm, classify_assets_with_llm, encrypt_api_key, decrypt_api_key, test_llm_connection
from app.services.providers import PROVIDERS
from app.services.workflow import run_generation
from app.settings import settings
from app.services.codebase import inspect_archive as inspect_codebase_archive, save_archive as save_codebase_archive
from app.services.codebase import FRAMEWORK_LABELS

@asynccontextmanager
async def lifespan(app):
    from app.services.authorization import validate_deployment
    validate_deployment()
    from app.database import SessionLocal
    from app.services.standards import import_standards
    with SessionLocal() as db:
        import_standards(db)
    yield


app = FastAPI(lifespan=lifespan, title="UX Orchestration API", version="1.0.0", openapi_url="/api/v1/openapi.json", docs_url="/docs")
app.add_middleware(CORSMiddleware, allow_origins=settings.api_cors_origins.split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def authenticate_and_authorize(request, call_next):
    from app.services.authorization import authenticate,identity,roles_from,authorize_resource,require_project
    from app.database import SessionLocal
    from urllib.parse import urlsplit
    public={'/api/v1/auth/config','/api/v1/auth/login','/api/v1/auth/callback'}
    path=request.url.path
    if not path.startswith('/api/v1/') or path in public:
        return await call_next(request)
    try:
        claims,cookie_auth=authenticate(request);roles=roles_from(claims);identity(claims)
        mutating=request.method.upper() not in {'GET','HEAD','OPTIONS'}
        if cookie_auth and mutating:
            expected=urlsplit(settings.public_app_url)
            origin=urlsplit(request.headers.get('origin',''))
            if (origin.scheme,origin.netloc)!=(expected.scheme,expected.netloc):raise HTTPException(403,'Request origin is not authorized')
        admin_path=any(part in path for part in ('/rule-sets','/knowledge-bases','/agents','/workflows','/settings'))
        required={'admin'} if admin_path and mutating else ({'admin','builder'} if mutating and path!='/api/v1/auth/logout' else set())
        if required and not roles.intersection(required):raise HTTPException(403,'Insufficient role')
        if settings.auth_mode != 'local':
          with SessionLocal() as db:
            authorize_resource(db,path,claims,roles)
            if path=='/api/v1/runs' and request.method=='POST':
                try:project_id=uuid.UUID(str((await request.json()).get('project_id','')))
                except (ValueError,AttributeError):raise HTTPException(422,'project_id must be a UUID')
                require_project(db,project_id,claims,roles)
        request.state.user=claims;request.state.roles=roles
    except HTTPException as error:
        return JSONResponse({'detail':error.detail},status_code=error.status_code)
    return await call_next(request)

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/auth/me")
def auth_me(request: Request):
    return {"subject": request.state.user.get("sub"), "roles": sorted(request.state.roles)}


DEFAULT_AGENTS = [
    ("requirements", "Requirements Agent", "Extract requirements, pages, modules, roles, forms, APIs, and validation needs."),
    ("planner", "Planner Agent", "Plan the application structure, routes, page map, components, and data needs."),
    ("prompt-builder", "Prompt Builder Agent", "Compile source-linked, route-specific instructions for the design, generation, and review agents."),
    ("standard-ui", "Standard UI Agent", "Plan standard responsive UI, reusable components, and accessibility."),
    ("dbim-ui", "DBIM UI Agent", "Plan UI using retrieved DBIM knowledge, rules, and approved patterns."),
    ("generation", "Generation Agent", "Generate the application source files from the selected plan."),
    ("review", "Review Agent", "Review generated output for functional and user-experience issues."),
    ("compliance", "Compliance Agent", "Assess DBIM-specific compliance and report evidence-backed findings."),
    ("correction", "Correction Agent", "Apply targeted fixes for identified findings without broad regeneration."),
]


def ensure_default_agents(db: Session) -> Agent:
    root = db.query(Agent).filter_by(key="master-orchestrator").first()
    if root is None:
        root = Agent(key="master-orchestrator", name="Master Orchestrator", description="Routes the existing workflow and manages run state. This root is fixed and has no editable prompt configuration.", enabled=True, is_master=True, sort_order=0)
        db.add(root)
        db.commit()
        db.refresh(root)
    existing = {agent.key for agent in db.query(Agent).all()}
    for index, (key, name, description) in enumerate(DEFAULT_AGENTS, start=1):
        if key not in existing:
            db.add(Agent(key=key, name=name, description=description, parent_id=root.id, enabled=True, sort_order=index))
    db.commit()
    return root


def serialize_agent(agent: Agent):
    latest_prompt = max(agent.prompt_versions, key=lambda prompt: prompt.version, default=None)
    return {
        "id": str(agent.id),
        "key": agent.key,
        "name": agent.name,
        "description": agent.description,
        "parent_id": str(agent.parent_id) if agent.parent_id else None,
        "enabled": agent.enabled,
        "is_master": agent.is_master,
        "configurable": not agent.is_master,
        "sort_order": agent.sort_order,
        "updated_at": agent.updated_at.isoformat() if agent.updated_at else "",
        "prompt": {"version": latest_prompt.version, "format": latest_prompt.format, "content": latest_prompt.content} if latest_prompt else None,
        "prompt_versions": [{"version": prompt.version, "format": prompt.format, "content": prompt.content, "created_at": prompt.created_at.isoformat()} for prompt in sorted(agent.prompt_versions, key=lambda item: item.version, reverse=True)],
        "children": [serialize_agent(child) for child in sorted(agent.children, key=lambda item: (item.sort_order, item.name.lower()))],
    }


@app.get("/api/v1/agents")
def list_agents(db: Session = Depends(get_db)):
    ensure_default_agents(db)
    roots = db.query(Agent).filter(Agent.parent_id.is_(None)).order_by(Agent.sort_order, Agent.name).all()
    return [serialize_agent(agent) for agent in roots]


@app.post("/api/v1/agents", status_code=201)
def create_agent(payload: AgentCreate, request: Request, db: Session = Depends(get_db)):
    if db.query(Agent).filter_by(key=payload.key).first():
        raise HTTPException(status_code=409, detail="Agent key already exists")
    parent = db.get(Agent, payload.parent_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Parent agent not found")
    agent = Agent(key=payload.key, name=payload.name.strip(), description=payload.description, parent_id=parent.id, enabled=payload.enabled, sort_order=100)
    db.add(agent)
    db.flush()
    if payload.prompt_content:
        agent.prompt_versions.append(AgentPromptVersion(version=1, format=payload.prompt_format, content=payload.prompt_content, created_by=request.state.user.get("sub", "local-user")))
    db.add(AuditEvent(actor_id=request.state.user.get("sub", "unknown"), action="agent_created", resource_type="agent", resource_id=str(agent.id), details={"key": agent.key, "parent_id": str(parent.id)}))
    db.commit()
    db.refresh(agent)
    return serialize_agent(agent)


@app.put("/api/v1/agents/{agent_id}")
def update_agent(agent_id: uuid.UUID, payload: AgentUpdate, request: Request, db: Session = Depends(get_db)):
    agent = db.get(Agent, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    if agent.is_master or agent.key == "master-orchestrator":
        raise HTTPException(status_code=403, detail="Master Orchestrator configuration is locked")
    agent.name = payload.name.strip()
    agent.description = payload.description
    agent.enabled = payload.enabled
    if payload.prompt_content is not None:
        latest_version = max((version.version for version in agent.prompt_versions), default=0)
        agent.prompt_versions.append(AgentPromptVersion(version=latest_version + 1, format=payload.prompt_format, content=payload.prompt_content, created_by=request.state.user.get("sub", "local-user")))
    db.add(AuditEvent(actor_id=request.state.user.get("sub", "unknown"), action="agent_updated", resource_type="agent", resource_id=str(agent.id), details={"key": agent.key, "prompt_updated": payload.prompt_content is not None}))
    db.commit()
    db.refresh(agent)
    return serialize_agent(agent)


def llm_configuration_response(configuration: LLMConfiguration | None):
    return {
        "provider": ("custom" if configuration.provider == "openai-compatible" else configuration.provider) if configuration else "openai",
        "api_base_url": configuration.api_base_url if configuration else "https://api.openai.com/v1",
        "model": configuration.model if configuration else "",
        "model_routes": (configuration.model_routes or {}) if configuration else {},
        "api_version": configuration.api_version if configuration else "2024-10-21",
        "api_key_configured": bool(configuration and configuration.api_key_encrypted),
        "updated_at": configuration.updated_at.isoformat() if configuration and configuration.updated_at else None,
    }


@app.get("/api/v1/settings/llm")
def get_llm_configuration(db: Session = Depends(get_db)):
    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    return llm_configuration_response(configuration)


@app.get("/api/v1/settings/llm/providers")
def list_llm_providers():
    return PROVIDERS


from app.services.token_policy import TokenPolicy


@app.get('/api/v1/settings/llm/token-policy')
def get_token_policy():
    from app.services.token_policy import read_policy
    return read_policy().model_dump()


@app.put('/api/v1/settings/llm/token-policy')
def update_token_policy(payload: TokenPolicy):
    from app.services.token_policy import save_policy
    return save_policy(payload)


@app.put("/api/v1/settings/llm")
def update_llm_configuration(payload: LLMConfigurationUpdate, request: Request, db: Session = Depends(get_db)):
    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    if configuration is None:
        configuration = LLMConfiguration(name="default")
        db.add(configuration)
    if configuration.api_key_encrypted and not payload.api_key and not payload.clear_api_key and (configuration.provider != payload.provider or configuration.api_base_url.rstrip('/') != payload.api_base_url.rstrip('/')):
        raise HTTPException(status_code=409, detail="Enter a new API key when changing provider or endpoint. The existing provider key will not be reused.")
    configuration.provider = payload.provider
    configuration.api_base_url = payload.api_base_url
    configuration.model = payload.model.strip()
    configuration.api_version = payload.api_version
    if payload.provider != "novita":
        configuration.model_routes = {}
    elif payload.model_routes is not None:
        configuration.model_routes = payload.model_routes
    elif configuration.model_routes is None:
        configuration.model_routes = {}
    if payload.clear_api_key:
        configuration.api_key_encrypted = None
    elif payload.api_key:
        configuration.api_key_encrypted = encrypt_api_key(payload.api_key)
    db.commit()
    db.refresh(configuration)
    from app.models import AuditEvent
    db.add(AuditEvent(actor_id=request.state.user.get("sub", "unknown"), action="llm_configuration_updated", resource_type="llm_configuration", resource_id=str(configuration.id), details={"provider": configuration.provider, "model": configuration.model, "model_routes": configuration.model_routes or {}, "api_key_changed": bool(payload.api_key or payload.clear_api_key)}))
    db.commit()
    return llm_configuration_response(configuration)


@app.post("/api/v1/settings/llm/test")
def test_llm_configuration(db: Session = Depends(get_db)):
    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    if not configuration or not configuration.api_key_encrypted or not configuration.model:
        raise HTTPException(status_code=409, detail="Save an endpoint, model, and API key before testing")
    try:
        status_code = test_llm_connection(configuration)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Unable to reach the LLM provider; verify the endpoint")
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error))
    return {"status": "connected", "http_status": status_code, "model": configuration.model}


@app.get("/api/v1/settings/llm/models")
def list_configured_models(db: Session = Depends(get_db)):
    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    if not configuration or configuration.provider != 'novita' or not configuration.api_key_encrypted:
        raise HTTPException(status_code=409, detail="Save your Novita configuration and API key first")
    from app.services.novita import discover_models
    try:
        return discover_models(configuration)
    except RuntimeError as error:
        raise HTTPException(status_code=502, detail=str(error))


@app.post("/api/v1/projects/extract-srs")
def extract_srs_upload(file: UploadFile = File(...), request: Request = None):
    from app.services.srs import extract_srs
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in {'.pdf','.docx','.txt','.md','.csv','.json','.yaml','.yml'}:
        raise HTTPException(status_code=415, detail="Use a PDF, DOCX, or text-based SRS file")
    content = file.file.read(20 * 1024 * 1024 + 1)
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="SRS exceeds 20 MB limit")
    try:
        extraction = extract_srs(content, suffix)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=422, detail="Unable to read this document; verify it is valid and unencrypted") from error
    analysis_id = str(uuid.uuid4())
    archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / analysis_id
    archive.mkdir(parents=True, exist_ok=True)
    from app.services.authorization import identity
    subject,tenant=identity(request.state.user if request else {'sub':'local-user'})
    (archive/'owner.json').write_text(json.dumps({'subject':subject,'tenant':tenant}),encoding='utf-8')
    (archive / 'extracted-text.txt').write_text(extraction['text'], encoding='utf-8')
    if extraction.get('layout_text'):
        (archive / 'extracted-layout.txt').write_text(extraction['layout_text'],encoding='utf-8')
    (archive / 'extraction-report.json').write_text(json.dumps(extraction['report'], ensure_ascii=False, indent=2), encoding='utf-8')
    progress_path = archive / 'analysis-progress.json'
    initial_progress = {'status':'pending','total_chunks':extraction['report']['chunk_count'],
        'completed_chunks':0,'current_chunk':None,'message':'Text extraction complete; analysis has not started.',
        'error':None,'updated_at':None}
    progress_path.write_text(json.dumps(initial_progress),encoding='utf-8')
    return {'extracted_text':extraction['text'], 'analysis_id':analysis_id, 'extraction_report':extraction['report'],
            'analysis_progress':initial_progress}


@app.get("/api/v1/projects/srs-extractions/{analysis_id}")
def get_srs_extraction(analysis_id: uuid.UUID, request: Request = None):
    archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / str(analysis_id)
    if request:
        from app.services.authorization import require_extraction
        require_extraction(archive,request.state.user,request.state.roles)
    if not (archive / 'extracted-text.txt').exists():
        raise HTTPException(status_code=404, detail="Extraction not found")
    result={'analysis_id':str(analysis_id), 'extracted_text':(archive / 'extracted-text.txt').read_text(encoding='utf-8'),
            'extraction_report':json.loads((archive / 'extraction-report.json').read_text(encoding='utf-8'))}
    from app.services.srs_analysis import progress_for
    result['analysis_progress'] = progress_for(archive)
    requirements_path=archive/'requirements.md'
    if requirements_path.is_file():
        result['requirements']=requirements_path.read_text(encoding='utf-8')
    return result


@app.get("/api/v1/projects/srs-extractions/{analysis_id}/progress")
def get_srs_analysis_progress(analysis_id: uuid.UUID, request: Request = None):
    archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / str(analysis_id)
    if request:
        from app.services.authorization import require_extraction
        require_extraction(archive,request.state.user,request.state.roles)
    if not (archive / 'extracted-text.txt').exists():
        raise HTTPException(status_code=404, detail="Extraction not found")
    from app.services.srs_analysis import progress_for
    return progress_for(archive)


@app.post("/api/v1/projects/analyze-srs")
def analyze_srs(
    file: UploadFile | None = File(None),
    current_requirements: str = Form(""),
    analysis_id: str = Form(""),
    db: Session = Depends(get_db),
    request: Request = None,
):
    if analysis_id:
        try:
            analysis_id = str(uuid.UUID(analysis_id))
        except ValueError as error:
            raise HTTPException(status_code=422, detail="Invalid extraction reference") from error
        archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / analysis_id
        if request:
            from app.services.authorization import require_extraction
            require_extraction(archive,request.state.user,request.state.roles)
        if not (archive / 'extracted-text.txt').exists():
            raise HTTPException(status_code=404, detail="Extraction not found; upload the SRS again")
        srs_text = (archive / 'extracted-text.txt').read_text(encoding='utf-8')
        report = json.loads((archive / 'extraction-report.json').read_text(encoding='utf-8'))
    elif file:
        result = extract_srs_upload(file,request) if request else extract_srs_upload(file)
        analysis_id = result['analysis_id']
        srs_text = result['extracted_text']
        report = result['extraction_report']
        archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / analysis_id
    else:
        raise HTTPException(status_code=422, detail="Upload an SRS or provide an extraction reference")

    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    if not configuration or not configuration.api_key_encrypted or not configuration.model:
        raise HTTPException(status_code=409, detail="Configure an LLM endpoint, model, and API key in LLM settings before analyzing an SRS")
    from app.services.srs_analysis import AnalysisAlreadyRunning, analysis_lock, progress_for
    try:
        with analysis_lock(archive):
            requirements = analyze_srs_with_llm(srs_text, current_requirements, configuration,
                                                 checkpoint_path=archive / 'analysis-checkpoint.json')
    except AnalysisAlreadyRunning as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except httpx.HTTPError as error:
        from app.services.srs_analysis import mark_failed
        progress = mark_failed(archive, error)
        report.update({'analyzed_chunks':progress.get('completed_chunks',0),
                       'coverage_status':'Partial analysis saved; retry resumes completed sections.'})
        (archive / 'extraction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        raise HTTPException(status_code=502, detail="Unable to reach the LLM provider; verify the endpoint") from error
    except (RuntimeError, ValueError, json.JSONDecodeError) as error:
        from app.services.srs_analysis import mark_failed
        progress = mark_failed(archive, error)
        report.update({'analyzed_chunks':progress.get('completed_chunks',0),
                       'coverage_status':'Partial analysis saved; retry resumes completed sections.'})
        (archive / 'extraction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        raise HTTPException(status_code=502, detail=f"SRS analysis failed: {error}") from error
    except Exception as error:
        from app.services.srs_analysis import mark_failed
        progress = mark_failed(archive, error)
        report.update({'analyzed_chunks':progress.get('completed_chunks',0),
                       'coverage_status':'Partial analysis saved; retry resumes completed sections.'})
        (archive / 'extraction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        raise HTTPException(status_code=502,
            detail=f"SRS analysis stopped unexpectedly ({type(error).__name__}). Completed sections are saved; retry to resume.") from error
    from app.services.srs import split_source
    report['chunks'] = [{k:v for k,v in chunk.items() if k != 'text'} | {'status':'analyzed'} for chunk in split_source(srs_text)]
    report['analyzed_chunks'] = report['chunk_count']
    report['coverage_status'] = 'All extracted-text chunks processed; semantic completeness requires review'
    (archive / 'extraction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    from app.services.atomic_files import atomic_text
    atomic_text(archive / 'requirements.md', requirements)
    return {"requirements": requirements, "extracted_text": srs_text, "analysis_id": analysis_id,
            "extraction_report": report, "analysis_progress": progress_for(archive)}


@app.post("/api/v1/projects/classify-assets")
def classify_assets(payload: list[dict], db: Session = Depends(get_db)):
    if not payload or len(payload) > 30:
        raise HTTPException(status_code=422, detail="Choose between 1 and 30 assets")
    files = []
    for index, item in enumerate(payload):
        filename = Path(str(item.get("filename", ""))).name
        if not filename:
            raise HTTPException(status_code=422, detail="Each asset must include a filename")
        files.append({"index": index, "filename": filename, "content_type": str(item.get("content_type", ""))[:160], "size_bytes": max(0, int(item.get("size_bytes", 0)))})
    configuration = db.query(LLMConfiguration).filter_by(name="default").first()
    if not configuration or not configuration.api_key_encrypted or not configuration.model:
        raise HTTPException(status_code=409, detail="Configure an LLM provider before requesting asset suggestions")
    try:
        suggestions = classify_assets_with_llm(files, configuration)
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail="Unable to reach the LLM provider for asset suggestions") from error
    except (RuntimeError, ValueError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=502, detail=f"Asset classification failed: {error}") from error
    return {"assets": suggestions}


@app.get("/api/v1/projects", response_model=list[ProjectRead])
def list_projects(request: Request, db: Session = Depends(get_db)):
    from app.services.authorization import project_query
    return project_query(db,request.state.user,request.state.roles).order_by(Project.created_at.desc()).all()


@app.post("/api/v1/projects", response_model=ProjectRead, status_code=201)
def create_project(payload: ProjectCreate, db: Session = Depends(get_db), request: Request = None):
    if payload.project_framework not in FRAMEWORK_LABELS:
        raise HTTPException(status_code=422, detail="Select a supported framework or use Auto-detect")
    portal_url = _validated_portal_url(payload.portal_url)
    if portal_url and (not payload.portal_username or not payload.portal_password):
        raise HTTPException(status_code=422, detail="Enter the UAT portal username and password to save this portal connection")
    if payload.ui_mode == UIMode.DBIM and payload.knowledge_base_id and not db.get(KnowledgeBase, payload.knowledge_base_id):
        raise HTTPException(status_code=422, detail="Knowledge base does not exist")
    if payload.source_extraction_id:
        from app.services.authorization import require_extraction
        archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / str(payload.source_extraction_id)
        claims = request.state.user if request else {'sub': 'local-user', 'tenant_id': 'local-user'}
        roles = request.state.roles if request else ['admin']
        require_extraction(archive, claims, roles)
        if not (archive / 'extracted-text.txt').is_file():
            raise HTTPException(status_code=422, detail="The selected SRS extraction has no preserved source text")
    values = payload.model_dump(exclude={"portal_password"})
    values["portal_url"] = portal_url
    project = Project(**values)
    if payload.portal_password:
        project.portal_password_encrypted = encrypt_api_key(payload.portal_password.get_secret_value())
    if request is not None:
        from app.services.authorization import identity
        project.created_by,project.tenant_id=identity(request.state.user)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@app.get("/api/v1/projects/{project_id}", response_model=ProjectRead)
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@app.put("/api/v1/projects/{project_id}", response_model=ProjectRead)
def update_project(project_id: uuid.UUID, payload: ProjectUpdate, db: Session = Depends(get_db), request: Request = None):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    updates = payload.model_dump(exclude_unset=True)
    password = updates.pop("portal_password", None)
    clear_password = updates.pop("clear_portal_password", False)
    old_portal_url = project.portal_url
    if "portal_url" in updates:
        updates["portal_url"] = _validated_portal_url(updates["portal_url"])
        if updates["portal_url"] != old_portal_url:
            project.portal_profile = {}
            project.portal_inspected_at = None
    if clear_password:
        project.portal_password_encrypted = None
    if password:
        project.portal_password_encrypted = encrypt_api_key(password.get_secret_value())
    if "identity" in updates and updates["identity"] is None:
        raise HTTPException(status_code=422, detail="Identity cannot be null")
    if updates.get("ui_technology", "HTML") is None:
        raise HTTPException(status_code=422, detail="UI technology cannot be null")
    if updates.get('project_framework') is not None and updates['project_framework'] not in FRAMEWORK_LABELS:
        raise HTTPException(status_code=422, detail="Select a supported framework or use Auto-detect")
    if 'project_framework' in updates and project.codebase_profile_status == 'READY':
        profile = dict(project.codebase_profile or {})
        selected = updates['project_framework']
        effective = (profile.get('detected_framework') or profile.get('framework')) if selected == 'AUTO' else selected
        profile['selected_framework'] = selected
        profile['framework'] = effective
        profile['framework_name'] = FRAMEWORK_LABELS.get(effective, FRAMEWORK_LABELS['OTHER'])
        project.codebase_profile = profile
    if updates.get('source_extraction_id'):
        from app.services.authorization import require_extraction
        archive = Path(settings.workspace_root).resolve() / 'srs-analysis' / str(updates['source_extraction_id'])
        claims = request.state.user if request else {'sub': 'local-user', 'tenant_id': 'local-user'}
        roles = request.state.roles if request else ['admin']
        require_extraction(archive, claims, roles)
        if not (archive / 'extracted-text.txt').is_file():
            raise HTTPException(status_code=422, detail="The selected SRS extraction has no preserved source text")
    if not updates and not password and not clear_password:
        return project

    if updates.get("ui_mode") == UIMode.DBIM and updates.get("knowledge_base_id") and not db.get(KnowledgeBase, updates["knowledge_base_id"]):
        raise HTTPException(status_code=422, detail="Knowledge base does not exist")

    for key, value in updates.items():
        setattr(project, key, value)

    if project.portal_url and not project.portal_password_encrypted:
        raise HTTPException(status_code=422, detail="Save a portal password before enabling portal extension")

    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@app.post("/api/v1/projects/{project_id}/codebase", status_code=201)
def upload_project_codebase(project_id: uuid.UUID, file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Inspect an uploaded source ZIP without executing or installing its contents."""
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.codebase_enabled:
        raise HTTPException(status_code=409, detail="Enable existing-codebase extension in project settings before uploading a source ZIP")
    if not (file.filename or '').lower().endswith('.zip'):
        raise HTTPException(status_code=415, detail="Upload a .zip project archive")
    temporary = None
    try:
        temporary = save_codebase_archive(str(project.id), file, Path(settings.workspace_root).resolve())
        profile = inspect_codebase_archive(str(project.id), temporary, Path(settings.workspace_root).resolve(), project.project_framework)
        # Persist only the sanitized profile. The original archive may contain
        # secrets and is discarded immediately after static inspection.
        temporary.unlink(missing_ok=True)
    except ValueError as error:
        if temporary:
            temporary.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(error)) from error
    except Exception as error:
        if temporary:
            temporary.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="Could not safely inspect this ZIP. Re-export the project as a standard ZIP archive and retry.") from error
    project.codebase_profile = profile
    if project.project_framework == 'AUTO':
        project.project_framework = profile.get('framework', 'OTHER')
    db.add(project)
    db.commit()
    return {"status": "READY", "framework": profile.get("framework_name"),
            "detected_frameworks": profile.get("detections", []), "file_count": profile.get("file_count", 0),
            "context_file_count": profile.get("context_file_count", 0), "asset_count": len(profile.get("assets", [])),
            "page_template_count": profile.get("page_template_count", 0),
            "page_example_count": profile.get("page_example_count", 0),
            "form_example_count": profile.get("form_example_count", 0),
            "page_examples": profile.get("page_examples", []),
            "inspection_policy": profile.get("inspection_policy"), "excluded_paths": profile.get("excluded_paths")}


@app.get("/api/v1/runs/{run_id}/artifacts/codebase-patch")
def download_codebase_patch(run_id: uuid.UUID, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    report = (run.state or {}).get('codebase_report') or {}
    if report.get('status') != 'READY':
        raise HTTPException(status_code=409, detail="No framework-native codebase patch is available for this run")
    base = (Path(settings.workspace_root).resolve() / str(run.id) / "source").resolve()
    archive = io.BytesIO()
    written = 0
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for artifact in db.query(GeneratedFile).filter_by(run_id=run.id).all():
            path = artifact.path
            target = (base / path).resolve()
            if base not in target.parents or not target.is_file():
                continue
            if path.startswith('codebase-additions/'):
                output.write(target, path.removeprefix('codebase-additions/'))
                written += 1
            elif path == 'codebase-integration.md':
                output.write(target, 'INTEGRATION.md')
        if written == 0:
            raise HTTPException(status_code=409, detail="Patch report is ready but its generated module files are unavailable")
    return Response(archive.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{run.run_id}-codebase-patch.zip"'})


def project_run_snapshot(project, asset_ids=()):
    """Freeze the editable brief and stable uploaded-source identity for a run."""
    return {"ui_mode": project.ui_mode.value, "requirements": project.requirements,
        "source_extraction_id": str(project.source_extraction_id) if project.source_extraction_id else None,
        "project_name": project.name, "identity": project.identity,
        "dbim_rule_set_version": project.dbim_rule_set_version,
        "knowledge_base_id": str(project.knowledge_base_id) if project.knowledge_base_id else None,
        "asset_ids": [str(identifier) for identifier in asset_ids],
        "portal_extension": ({"enabled": True, "url": project.portal_url,
            "profile": project.portal_profile or {}, "inspected_at": project.portal_inspected_at.isoformat() if project.portal_inspected_at else None}
            if project.portal_url else None),
        "codebase_extension": ({"enabled": True, "framework": project.project_framework,
            "profile": project.codebase_profile or {}}
            if project.codebase_enabled else None)}


def _validated_portal_url(value):
    if value is None or not str(value).strip():
        return None
    from urllib.parse import urlsplit
    candidate = str(value).strip()
    try:
        parsed = urlsplit(candidate)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Portal URL is malformed") from error
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(status_code=422, detail="Portal URL must be an HTTPS page URL without embedded credentials, query parameters, or a fragment")
    return candidate.rstrip("/")


@app.post("/api/v1/projects/{project_id}/inspect-portal")
def inspect_project_portal(project_id: uuid.UUID, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.portal_url or not project.portal_username or not project.portal_password_encrypted:
        raise HTTPException(status_code=409, detail="Save the portal URL and login credentials before inspection")
    password = decrypt_api_key(project.portal_password_encrypted)
    project.portal_profile = {"status": "SCANNING"}
    project.portal_inspected_at = None
    db.commit()
    try:
        response = httpx.post("http://validator:9000/inspect-portal", json={
            "url": project.portal_url, "username": project.portal_username, "password": password,
            "max_pages": 8,
        }, timeout=httpx.Timeout(180, connect=8))
        response.raise_for_status()
        profile = response.json()
    except httpx.HTTPStatusError as error:
        try:
            detail = error.response.json().get("detail", "Portal inspection was rejected")
        except ValueError:
            detail = "Portal inspection was rejected"
        project.portal_profile = {"status": "FAILED", "message": str(detail)[:500]}
        project.portal_inspected_at = None
        db.commit()
        raise HTTPException(status_code=422, detail=str(detail)[:500]) from error
    except httpx.HTTPError as error:
        project.portal_profile = {"status": "FAILED", "message": "Portal inspection service is unavailable"}
        project.portal_inspected_at = None
        db.commit()
        raise HTTPException(status_code=502, detail="Portal inspection service is unavailable; project credentials remain saved") from error
    if profile.get("status") != "INSPECTED" or not profile.get("pages"):
        project.portal_profile = {"status": profile.get("status", "FAILED"), "message": profile.get("message", "Inspection did not complete")[:500]}
        db.commit()
        raise HTTPException(status_code=422, detail=project.portal_profile["message"])
    project.portal_profile = profile
    project.portal_inspected_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(project)
    return {"status": project.portal_profile_status, "pages_inspected": len(profile.get("pages", [])),
        "assets_found": len(profile.get("assets", [])), "profile": profile}


def _create_run(project_id: uuid.UUID, payload: RunCreate, db: Session):
    project = db.query(Project).filter_by(id=project_id).with_for_update().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.portal_url and (project.portal_profile_status != "INSPECTED" or not project.portal_inspected_at):
        raise HTTPException(status_code=409, detail="Inspect the saved portal before generating new screens")
    if project.codebase_enabled and project.codebase_profile_status != 'READY':
        raise HTTPException(status_code=409, detail="Upload and inspect the existing project ZIP before generating extension modules")
    from app.services.run_control import ACTIVE
    if db.query(Run).filter(Run.project_id==project_id,Run.status.in_(ACTIVE)).count() >= settings.project_active_run_limit:
        raise HTTPException(status_code=409,detail='Project has reached its active generation limit; wait or cancel an active run')
    if project.ui_mode == UIMode.DBIM:
        rule_set = db.query(RuleSet).filter_by(name="DBIM").first()
        if not rule_set or not any(v.enabled and v.version == project.dbim_rule_set_version and v.rules for v in rule_set.versions):
            raise HTTPException(status_code=422, detail="Select an enabled DBIM rule-set version before generation")
    state = project_run_snapshot(project,[a.id for a in db.query(Asset).filter_by(project_id=project.id).all()])
    if payload.continue_from_run_id:
        parent = db.query(Run).filter_by(id=payload.continue_from_run_id, project_id=project_id).first()
        if not parent:
            raise HTTPException(status_code=404, detail="Previous version not found for this project")
        if parent.status not in (RunStatus.WAITING_FOR_APPROVAL, RunStatus.COMPLETED):
            raise HTTPException(status_code=409, detail="The previous version must finish generation before the next version can start")
        if (parent.state.get("requirements") != project.requirements or parent.state.get('source_extraction_id') != (str(project.source_extraction_id) if project.source_extraction_id else None) or parent.ui_mode != project.ui_mode
                or parent.ui_technology != project.ui_technology
                or parent.state.get("dbim_rule_set_version") != project.dbim_rule_set_version
                or parent.state.get("portal_extension") != state.get("portal_extension")
                or parent.state.get("codebase_extension") != state.get("codebase_extension")):
            raise HTTPException(status_code=409, detail="The project SRS or generation mode changed after this version. Start a fresh generation to create a matching version plan.")
        versioning = parent.state.get("versioning", {})
        next_index = int(versioning.get("version_index", -1)) + 1
        if not versioning.get("plan", {}).get("versions") or next_index >= len(versioning["plan"]["versions"]):
            raise HTTPException(status_code=409, detail="This SRS has no remaining screen versions")
        state["version_parent_id"] = str(parent.id)
        state["version_index"] = next_index
    run = Run(project_id=project.id, ui_mode=project.ui_mode, ui_technology=project.ui_technology, status=RunStatus.QUEUED, run_id=str(uuid.uuid4()), max_correction_attempts=settings.max_correction_attempts, state=state)
    db.add(run)
    db.flush()
    db.add(RunEvent(run_id=run.id, step_id="queued", status=RunStatus.QUEUED.value, message="Run queued", details={"ui_mode": run.ui_mode.value}))
    db.commit()
    db.refresh(run)
    try:
        Queue("generation", connection=Redis.from_url(settings.redis_url)).enqueue(run_generation, str(run.id), job_timeout=settings.generation_job_timeout)
    except Exception as error:
        run.errors = [f"Queue unavailable: {error}"]
        run.status = RunStatus.FAILED
        db.commit()
        raise HTTPException(status_code=503, detail="Generation queue is unavailable")
    return run


@app.post("/api/v1/projects/{project_id}/runs", response_model=RunRead, status_code=202)
def create_run(project_id: uuid.UUID, payload: RunCreate = RunCreate(), db: Session = Depends(get_db)):
    return _create_run(project_id, payload, db)


@app.post("/api/v1/runs", response_model=RunRead, status_code=202)
def create_run_for_project(payload: dict, db: Session = Depends(get_db)):
    try:
        project_id = uuid.UUID(str(payload.get("project_id", "")))
    except ValueError:
        raise HTTPException(status_code=422, detail="project_id must be a UUID")
    request = RunCreate.model_validate(payload)
    return _create_run(project_id, request, db)


@app.get("/api/v1/runs/{run_id}", response_model=RunRead)
def get_run(run_id: uuid.UUID, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/api/v1/runs/{run_id}/events", response_model=list[EventRead])
def list_events(run_id: uuid.UUID, db: Session = Depends(get_db)):
    if not db.get(Run, run_id):
        raise HTTPException(status_code=404, detail="Run not found")
    return db.query(RunEvent).filter_by(run_id=run_id).order_by(RunEvent.id).all()


@app.get("/api/v1/runs/{run_id}/stream")
def stream_events(run_id: uuid.UUID, db: Session = Depends(get_db)):
    if not db.get(Run, run_id):
        raise HTTPException(status_code=404, detail="Run not found")

    def events():
        from app.database import SessionLocal
        last_id = 0
        while True:
            with SessionLocal() as session:
                batch = session.query(RunEvent).filter(RunEvent.run_id == run_id, RunEvent.id > last_id).order_by(RunEvent.id).all()
                current = session.get(Run, run_id)
                for event in batch:
                    last_id = event.id
                    yield f"id: {event.id}\ndata: {json.dumps(EventRead.model_validate(event).model_dump(mode='json'))}\n\n"
                if current and current.status in (RunStatus.WAITING_FOR_APPROVAL, RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.FAILED_REVIEW):
                    yield "event: complete\ndata: {}\n\n"
                    return
            time.sleep(1)
            yield ": keep-alive\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/v1/runs/{run_id}/approve")
def approve_run(run_id: uuid.UUID, payload: dict, db: Session = Depends(get_db), request: Request = None):
    # Serialize approvals for this run so simultaneous requests create one record.
    run = db.query(Run).filter_by(id=run_id).populate_existing().with_for_update().first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.status == RunStatus.COMPLETED and (run.state or {}).get('approval_status') == 'APPROVED':
        db.commit()
        return {"status": "APPROVED", "already_approved": True}
    if run.status != RunStatus.WAITING_FOR_APPROVAL:
        raise HTTPException(status_code=409, detail="Run is not ready for approval")
    from app.services.late_checks import blocking_issues
    blocked=blocking_issues(run.state or {})
    if blocked:
        raise HTTPException(status_code=409, detail="Approval is blocked until these issues are fixed: "+'; '.join(item['message'] for item in blocked)[:900])
    if not (run.state or {}).get('poc_acceptance',{}).get('export_allowed') and (run.state or {}).get('verification_evidence', {}).get('release_status') == 'BLOCKED':
        raise HTTPException(status_code=409, detail="Frontend verification failed; fix the listed source or journey issues before approval")
    if not (run.state or {}).get('poc_acceptance',{}).get('export_allowed') and (run.state or {}).get('srs_coverage',{}).get('status') == 'INCOMPLETE':
        raise HTTPException(status_code=409, detail="Required SRS screens or fields are missing; fix SRS coverage before approval")
    if (run.state or {}).get('execution_plan',{}).get('screen_contract'):
        from app.services.render_validation import ensure_no_runtime_errors
        try:ensure_no_runtime_errors((run.state or {}).get('rendered_validation',{}))
        except ValueError as error:raise HTTPException(status_code=409,detail=str(error))
    approval = Approval(run_id=run.id, review_status="APPROVED", approved_by=request.state.user['sub'] if request else 'local-user', comments=payload.get("comments", ""), exceptions=payload.get("exceptions", []))
    db.add(approval)
    run.state = {**(run.state or {}), "approval_status": "APPROVED"}
    run.status = RunStatus.COMPLETED
    if (run.state or {}).get('agent_workflow'):
        import copy
        from app.services.agent_workflow import sync_workflow
        approved_state=copy.deepcopy(run.state)
        sync_workflow(approved_state,'approval','COMPLETED','Artifact approved by the user; automated evidence and manual obligations remain distinct')
        run.state=approved_state
    db.add(RunEvent(run_id=run.id, step_id="approval", status="APPROVED", message="Artifact approved", details={}))
    db.commit()
    return {"status": "APPROVED"}


@app.get("/api/v1/runs/{run_id}/artifacts")
def get_artifacts(run_id: uuid.UUID, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return db.query(GeneratedFile).filter_by(run_id=run.id).all()


@app.get("/api/v1/runs/{run_id}/artifacts/archive")
def download_artifact_archive(run_id: uuid.UUID, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    base = (Path(settings.workspace_root).resolve() / str(run.id) / "source").resolve()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as output:
        for artifact in db.query(GeneratedFile).filter_by(run_id=run.id).all():
            target = (base / artifact.path).resolve()
            if base not in target.parents or not target.is_file():
                continue
            output.write(target, artifact.path)
    return Response(archive.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{run.run_id}.zip"'})


@app.get("/api/v1/artifacts/{artifact_id}")
def download_artifact(artifact_id: uuid.UUID, db: Session = Depends(get_db)):
    artifact = db.get(GeneratedFile, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    run = db.get(Run, artifact.run_id)
    base = (Path(settings.workspace_root).resolve() / str(run.id) / "source").resolve()
    target = (base / artifact.path).resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact file not found")
    return Response(target.read_bytes(), media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{Path(artifact.path).name}"'})


@app.get("/api/v1/artifacts/{artifact_id}/content")
def read_artifact_content(artifact_id: uuid.UUID, db: Session = Depends(get_db)):
    artifact = db.get(GeneratedFile, artifact_id)
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found")
    run = db.get(Run, artifact.run_id)
    base = (Path(settings.workspace_root).resolve() / str(run.id) / "source").resolve()
    target = (base / artifact.path).resolve()
    if base not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Artifact file not found")
    try:
        content = target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = "Binary asset. Download the file or complete ZIP to inspect it."
    return Response(content, media_type="text/plain; charset=utf-8")


@app.get("/api/v1/rule-sets")
def list_rule_sets(db: Session = Depends(get_db)):
    return [serialize_rule_set(rule_set) for rule_set in db.query(RuleSet).order_by(RuleSet.name).all()]


def serialize_rule_set(rule_set: RuleSet):
    return {
        "id": str(rule_set.id),
        "name": rule_set.name,
        "description": rule_set.description,
        "versions": [
            {"id": str(version.id), "version": version.version, "enabled": version.enabled, "rules": version.rules}
            for version in rule_set.versions
        ],
    }


@app.post("/api/v1/rule-sets", status_code=201)
def create_rule_set(payload: dict, db: Session = Depends(get_db)):
    name = str(payload.get("name", "")).strip()
    version = str(payload.get("version", "")).strip()
    if not name or not version:
        raise HTTPException(status_code=422, detail="name and version are required")
    if db.query(RuleSet).filter_by(name=name).first():
        raise HTTPException(status_code=409, detail="Rule set already exists")
    rule_set = RuleSet(name=name, description=payload.get("description", ""))
    rule_set.versions.append(RuleVersion(version=version, rules=payload.get("rules", []), enabled=True))
    db.add(rule_set)
    db.commit()
    db.refresh(rule_set)
    return serialize_rule_set(rule_set)


@app.post("/api/v1/rule-sets/{rule_set_id}/versions", status_code=201)
def add_rule_set_version(rule_set_id: uuid.UUID, payload: dict, db: Session = Depends(get_db)):
    rule_set = db.get(RuleSet, rule_set_id)
    if not rule_set:
        raise HTTPException(status_code=404, detail="Rule set not found")
    version = str(payload.get("version", "")).strip()
    if not version:
        raise HTTPException(status_code=422, detail="version is required")
    if any(existing.version == version for existing in rule_set.versions):
        raise HTTPException(status_code=409, detail="Rule-set version already exists")
    rule_set.versions.append(RuleVersion(version=version, rules=payload.get("rules", []), enabled=payload.get("enabled", True)))
    db.commit()
    db.refresh(rule_set)
    return serialize_rule_set(rule_set)


@app.get("/api/v1/knowledge-bases")
def list_knowledge_bases(db: Session = Depends(get_db)):
    return db.query(KnowledgeBase).order_by(KnowledgeBase.name).all()


@app.post("/api/v1/knowledge-bases", status_code=201)
def create_knowledge_base(payload: dict, db: Session = Depends(get_db)):
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="name is required")
    knowledge_base = KnowledgeBase(name=name, scope=payload.get("scope", "DBIM"))
    db.add(knowledge_base)
    db.commit()
    db.refresh(knowledge_base)
    return knowledge_base


@app.post("/api/v1/knowledge-bases/{knowledge_base_id}/documents", status_code=201)
def add_knowledge_document(knowledge_base_id: uuid.UUID, payload: dict, db: Session = Depends(get_db)):
    knowledge_base = db.get(KnowledgeBase, knowledge_base_id)
    if not knowledge_base:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    content = str(payload.get("content", ""))
    title = str(payload.get("title", "")).strip()
    if not content.strip() or not title:
        raise HTTPException(status_code=422, detail="title and content are required")
    document = KnowledgeDocument(knowledge_base_id=knowledge_base.id, title=title, document_type=payload.get("document_type", "guidance"), content=content, metadata_json=payload.get("metadata", {}))
    db.add(document)
    db.flush()
    chunks = [content[index:index + 1200] for index in range(0, len(content), 1000)]
    for index, chunk in enumerate(chunks):
        db.add(KnowledgeChunk(document_id=document.id, chunk_index=index, content=chunk, metadata_json={**payload.get("metadata", {}), "knowledge_base_id": str(knowledge_base.id), "document_type": document.document_type, "status": "ACTIVE"}))
    db.commit()
    db.refresh(document)
    return document


@app.post("/api/v1/knowledge-bases/{knowledge_base_id}/search")
def search_knowledge(knowledge_base_id: uuid.UUID, payload: dict, db: Session = Depends(get_db)):
    if not db.get(KnowledgeBase, knowledge_base_id):
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    embedding = payload.get("embedding")
    if not isinstance(embedding, list) or len(embedding) != 1536:
        raise HTTPException(status_code=422, detail="A 1536-dimension embedding is required")
    query = db.query(KnowledgeChunk).join(KnowledgeDocument).filter(KnowledgeDocument.knowledge_base_id == knowledge_base_id)
    for key in ("document_type", "scope", "status", "rule_set_version", "project_id"):
        if key in payload.get("filters", {}):
            query = query.filter(KnowledgeChunk.metadata_json[key].astext == str(payload["filters"][key]))
    rows = query.order_by(KnowledgeChunk.embedding.cosine_distance(embedding)).limit(min(int(payload.get("limit", 5)), 20)).all()
    return [{"content": row.content, "metadata": row.metadata_json, "document_id": str(row.document_id), "chunk_id": str(row.id)} for row in rows]


@app.post("/api/v1/projects/{project_id}/assets", status_code=201)
async def upload_asset(project_id: uuid.UUID, file: UploadFile = File(...), asset_category: str = Form("other"), db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if asset_category not in ASSET_CATEGORIES:
        raise HTTPException(status_code=422, detail="Unsupported asset category")
    content = file.file.read(20 * 1024 * 1024 + 1)
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Asset exceeds 20 MB limit")
    import hashlib
    checksum = hashlib.sha256(content).hexdigest()
    safe_name = Path(file.filename or "asset").name
    object_key = f"projects/{project.id}/assets/{uuid.uuid4()}-{safe_name}"
    if settings.s3_endpoint_url:
        storage = boto3.client("s3", endpoint_url=settings.s3_endpoint_url, aws_access_key_id=settings.s3_access_key, aws_secret_access_key=settings.s3_secret_key)
        try:
            storage.head_bucket(Bucket=settings.s3_bucket)
        except ClientError:
            storage.create_bucket(Bucket=settings.s3_bucket)
        storage.put_object(Bucket=settings.s3_bucket, Key=object_key, Body=content, ContentType=file.content_type or "application/octet-stream")
    else:
        root = Path(settings.workspace_root).resolve() / "uploads" / str(project.id)
        root.mkdir(parents=True, exist_ok=True)
        target = root / Path(object_key).name
        target.write_bytes(content)
        object_key = str(target.relative_to(Path(settings.workspace_root).resolve()))
    asset = Asset(project_id=project.id, filename=safe_name, object_key=object_key, content_type=file.content_type or "application/octet-stream", category=asset_category, checksum=checksum)
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


@app.post("/api/v1/runs/{run_id}/cancel")
def cancel_run(run_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.services.execution_api import stop_execution
    return stop_execution(run_id,db)


@app.post("/api/v1/runs/{run_id}/retry", response_model=RunRead, status_code=202)
def retry_run(run_id: uuid.UUID, db: Session = Depends(get_db)):
    previous = db.get(Run, run_id)
    if not previous:
        raise HTTPException(status_code=404, detail="Run not found")
    unfinished=any(w.get('incomplete') for w in (previous.state or {}).get('poc_acceptance',{}).get('warnings',[]) if isinstance(w,dict))
    if previous.status not in (RunStatus.FAILED, RunStatus.FAILED_REVIEW) and not (unfinished and previous.status in (RunStatus.WAITING_FOR_APPROVAL,RunStatus.COMPLETED)):
        raise HTTPException(status_code=409, detail="Only failed runs or published output with unfinished generation tasks can be retried")
    from app.services.execution_api import reserve_project_slot
    reserve_project_slot(db,previous.project_id)
    retry_snapshot = {k:previous.state[k] for k in ('requirements','project_name','identity','source_extraction_id','dbim_rule_set_version','knowledge_base_id','asset_ids','portal_extension','codebase_extension','parent_run_id','refinement','revision_number','requirements_analysis','owner_source','owner_answers','owner_answer_history','owner_asset_base','resume_review') if k in previous.state}
    retry_snapshot['ui_mode'] = previous.ui_mode.value
    new_run = Run(project_id=previous.project_id, ui_mode=previous.ui_mode, ui_technology=previous.ui_technology, status=RunStatus.QUEUED, run_id=str(uuid.uuid4()), max_correction_attempts=settings.max_correction_attempts, state=retry_snapshot)
    db.add(new_run)
    db.flush()
    db.add(RunEvent(run_id=new_run.id, step_id="retry", status=RunStatus.QUEUED.value, message="Retry queued", details={"source_run_id": str(previous.id)}))
    db.commit()
    db.refresh(new_run)
    job = run_generation
    if retry_snapshot.get('parent_run_id'):
        from app.services.refinement import run_refinement
        job = run_refinement
    try:Queue("generation", connection=Redis.from_url(settings.redis_url)).enqueue(job, str(new_run.id), job_timeout=settings.generation_job_timeout)
    except Exception as error:
        new_run.status=RunStatus.FAILED;new_run.errors=['Retry queue unavailable; previous output preserved'];db.commit()
        raise HTTPException(503,'Retry queue unavailable; previous output preserved') from error
    return new_run


@app.get('/api/v1/runs/{run_id}/clarifications')
def get_clarifications(run_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.services.clarifications import review_items,review_revision,can_resume
    run=db.get(Run,run_id)
    if not run:raise HTTPException(status_code=404,detail='Run not found')
    assets=db.query(Asset).filter_by(project_id=run.project_id).all()
    return {'revision':review_revision(run.state),'items':review_items(run.state),
        'answers':run.state.get('owner_answers',{}),'history':run.state.get('owner_answer_history',[]),
        'can_resume':can_resume(run),'assets':[{'id':str(a.id),'filename':a.filename,'category':a.category} for a in assets],
        'policy':'Answers require source reconciliation and independent review. They do not clear validation or certify compliance.'}


from app.schemas import OwnerAnswers,ResumeReview


@app.post('/api/v1/runs/{run_id}/clarifications', response_model=RunRead)
def submit_clarifications(run_id: uuid.UUID, payload: OwnerAnswers, request: Request, db: Session = Depends(get_db)):
    from app.services.clarifications import save_answers,can_resume
    run=db.query(Run).filter_by(id=run_id).populate_existing().with_for_update().first()
    if not run:raise HTTPException(status_code=404,detail='Run not found')
    if not can_resume(run):raise HTTPException(status_code=409,detail='Owner answers can be edited on specification-blocked runs without published output. Use feedback for an existing preview.')
    assets={str(a.id):{'id':str(a.id),'filename':a.filename,'category':a.category} for a in db.query(Asset).filter_by(project_id=run.project_id).all()}
    actor=str(request.state.user.get('sub','unknown'))
    answers=[{'item_id':a.item_id,'answer':a.answer,'kind':a.kind,'asset_ids':[str(i) for i in a.asset_ids]} for a in payload.answers]
    try:run.state=save_answers(run.state,payload.revision,answers,actor,assets)
    except ValueError as error:raise HTTPException(status_code=409,detail=str(error)) from error
    db.add(RunEvent(run_id=run.id,step_id='owner_answers',status=run.status.value,message='Owner answers saved; specification recheck required',details={'item_ids':[a['item_id'] for a in answers],'actor':actor}))
    db.add(AuditEvent(actor_id=actor,action='submit_owner_answers',resource_type='run',resource_id=str(run.id),details={'item_ids':[a['item_id'] for a in answers]}))
    db.commit();db.refresh(run)
    return run


@app.post('/api/v1/runs/{run_id}/resume-review',response_model=RunRead,status_code=202)
def resume_review(run_id: uuid.UUID,payload: ResumeReview,db: Session = Depends(get_db)):
    from app.services.clarifications import prepare_resume
    run=db.query(Run).filter_by(id=run_id).populate_existing().with_for_update().first()
    if not run:raise HTTPException(status_code=404,detail='Run not found')
    if db.query(GeneratedFile).filter_by(run_id=run.id).first():raise HTTPException(status_code=409,detail='Published artifacts require the staged feedback path.')
    try:run.state=prepare_resume(run,payload.revision)
    except ValueError as error:raise HTTPException(status_code=409,detail=str(error)) from error
    from app.services.execution_api import new_operation
    new_operation(db,run)
    run.status=RunStatus.QUEUED;run.errors=[]
    db.add(RunEvent(run_id=run.id,step_id='resume_review',status='QUEUED',message='Same run queued for source reconciliation using owner answers',details=run.state['resume_review']))
    db.commit()
    try:Queue('generation',connection=Redis.from_url(settings.redis_url)).enqueue(run_generation,str(run.id),job_timeout=settings.generation_job_timeout)
    except Exception as error:
        run.status=RunStatus.FAILED
        run.state={**run.state,'resume_review':{**run.state['resume_review'],'status':'QUEUE_FAILED'}}
        db.add(RunEvent(run_id=run.id,step_id='resume_review',status='FAILED',message='Resume could not be queued; saved answers preserved',details={}))
        db.commit()
        raise HTTPException(status_code=503,detail='Resume could not be queued. Saved answers are preserved; refresh before trying again.') from error
    db.refresh(run)
    return run



@app.get("/api/v1/runs/{run_id}/feedback-options")
def feedback_options(run_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.services.refinement import PALETTES
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    source = run.state.get('generated_files', {})
    import re
    css = '\n'.join(v for k,v in source.items() if k.endswith('.css'))
    primary = re.findall(r'--primary\s*:\s*(#[0-9a-fA-F]{6})', css)
    secondary = re.findall(r'--secondary\s*:\s*(#[0-9a-fA-F]{6})', css)
    return {'palettes':PALETTES if run.ui_mode == UIMode.DBIM else {}, 'primary':primary[-1] if primary else '#162F6A', 'secondary':secondary[-1] if secondary else '#214AAB', 'source':'DBIM 2.1 / Figure 1; footer 5.6', 'parent_run_id':run.state.get('parent_run_id'), 'revision_number':run.state.get('revision_number',0)}


@app.post("/api/v1/runs/{run_id}/feedback", response_model=RunRead, status_code=202)
def submit_preview_feedback(run_id: uuid.UUID, payload: dict, db: Session = Depends(get_db)):
    from app.services.refinement import validate_feedback, run_refinement
    parent = db.query(Run).filter_by(id=run_id).populate_existing().with_for_update().first()
    if not parent:
        raise HTTPException(status_code=404, detail="Run not found")
    if parent.status not in (RunStatus.COMPLETED, RunStatus.WAITING_FOR_APPROVAL) or not parent.state.get('build_result',{}).get('passed'):
        raise HTTPException(status_code=409, detail="Feedback requires a built run ready for review")
    try:
        feedback = validate_feedback(payload,parent.state,parent.ui_mode.value)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))
    previous_status = parent.status
    parent.state = {**parent.state,'refinement':feedback,'feedback_update':{'id':str(uuid.uuid4()),'status':'QUEUED','restore_status':previous_status.value}}
    from app.services.execution_api import new_operation
    new_operation(db,parent)
    parent.status = RunStatus.QUEUED
    db.add(RunEvent(run_id=parent.id,step_id='feedback',status='QUEUED',message='Preview feedback update queued for this run',details={'routes':feedback['routes'],'theme_changed':bool(feedback['colors'])}))
    db.commit()
    db.refresh(parent)
    try:
        Queue('generation',connection=Redis.from_url(settings.redis_url)).enqueue(run_refinement,str(parent.id),job_timeout=1800)
    except Exception:
        parent.status = previous_status
        parent.state = {**parent.state,'feedback_update':{**parent.state['feedback_update'],'status':'FAILED','error':'Unable to queue feedback update; previous output preserved'}}
        db.commit()
        raise HTTPException(status_code=503,detail=parent.state['feedback_update']['error'])
    return parent


def _with_review_states(state: dict, pages: list) -> list:
    """Attach each page's planned states so reviewers can open them with ?state=<key>."""
    from app.services.prompt_builder import state_key
    plan = state.get('execution_plan', {}) if isinstance(state, dict) else {}
    screens = (state.get('versioning', {}).get('master_contract', {}).get('screens')
               or plan.get('screen_contract', {}).get('screens') or [])
    by_route = {screen.get('route'): [{'name': name, 'key': state_key(name)} for name in screen.get('states', []) if state_key(name)]
                for screen in screens if isinstance(screen, dict)}
    return [{**page, 'states': by_route.get(page.get('route'), [])} if isinstance(page, dict) else page for page in pages or []]


@app.get("/api/v1/runs/{run_id}/preview")
def preview_manifest(run_id: uuid.UUID, db: Session = Depends(get_db)):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    build = run.state.get("build_result", {})
    if not build.get("passed"):
        live=run.state.get('live_preview',{})
        if live.get('ready') and run.ui_technology=='HTML':
            return {'ready':True,'partial':True,'pages':_with_review_states(run.state,live.get('pages',[])),'status':run.status.value,
                'completed_screens':live.get('completed_screens',0),'total_screens':live.get('total_screens',0),
                'updated_at':live.get('updated_at'),'technology':run.ui_technology,'mode':run.ui_mode.value,
                'validation':'Partial live preview; generation and final checks are still in progress.','findings':[],
                'assets':json.loads(run.state.get('generated_files',{}).get('asset-usage.json','{"assets":[]}')).get('assets',[])}
        return {"ready": False, "pages": [], "status": run.status, "errors": run.errors}
    return {"ready": True, "partial":False,"pages": _with_review_states(run.state, build.get("pages", [])), "technology": run.ui_technology, "mode": run.ui_mode, "validation": build.get("standards_validation"), "findings": run.state.get("findings", build.get("findings", [])), "assets": json.loads(run.state.get("generated_files", {}).get("asset-usage.json", '{"assets":[]}')).get("assets", [])}


@app.get('/api/v1/runs/{run_id}/compatibility')
def run_compatibility(run_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.services.compatibility import compatibility_report
    run = db.get(Run,run_id)
    if not run:
        raise HTTPException(status_code=404,detail='Run not found')
    return compatibility_report(run.state,run.ui_technology,run.ui_mode.value)


@app.post('/api/v1/runs/{run_id}/validate-website', response_model=RunRead)
def validate_website(run_id: uuid.UUID, db: Session = Depends(get_db)):
    from app.services.render_validation import run_render_validation, source_fingerprint
    run=db.query(Run).filter_by(id=run_id).populate_existing().with_for_update().first()
    if not run:
        raise HTTPException(status_code=404,detail='Run not found')
    if run.status not in (RunStatus.WAITING_FOR_APPROVAL,RunStatus.COMPLETED) or not run.state.get('build_result',{}).get('passed'):
        raise HTTPException(status_code=409,detail='Wait for a generated preview before running website validation')
    if run.state.get('rendered_validation',{}).get('status')=='RUNNING':
        raise HTTPException(status_code=409,detail='Website validation is already running')
    job_id=str(uuid.uuid4())
    from app.services.compatibility_actions import capture_action_baseline
    baseline=capture_action_baseline(run.state,run.ui_technology,run.ui_mode.value)
    run.state={**run.state,'compatibility_baseline':baseline,'rendered_validation':{'status':'RUNNING','executed':False,'job_id':job_id,'source_fingerprint':source_fingerprint(run.state.get('generated_files',{}))}}
    db.commit()
    try:
        Queue('generation',connection=Redis.from_url(settings.redis_url)).enqueue(run_render_validation,str(run.id),job_timeout=900)
    except Exception as error:
        run.state={**run.state,'rendered_validation':{**run.state['rendered_validation'],'status':'FAILED','error':'Unable to queue website validation: '+str(error)}}
        db.commit()
        raise HTTPException(status_code=503,detail=run.state['rendered_validation']['error'])
    db.refresh(run)
    return run


@app.get("/api/v1/runs", response_model=list[RunRead])
def list_runs(request: Request, db: Session = Depends(get_db)):
    from app.services.authorization import project_query
    projects=project_query(db,request.state.user,request.state.roles).with_entities(Project.id)
    rows=db.query(Run).filter(Run.project_id.in_(projects)).order_by(Run.created_at.desc()).limit(100).all()
    result=[]
    for row in rows:
        item=RunRead.model_validate(row).model_dump()
        item['state']={key:value for key,value in (row.state or {}).items() if key in ('project_name','approval_status','revision_number')}
        result.append(item)
    return result

from app.services.execution_api import router as execution_router
from app.services.login import router as login_router
app.include_router(execution_router)
app.include_router(login_router)



