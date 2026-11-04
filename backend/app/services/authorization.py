"""Trusted identity and tenant/owner boundaries for project resources."""
import json
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import jwt
from fastapi import HTTPException
from app.models import Project,Run,GeneratedFile
from app.settings import settings


def validate_deployment():
    if settings.deployment_mode!='production':return
    required=(settings.oidc_issuer,settings.oidc_audience,settings.oidc_jwks_url,settings.oidc_client_id,settings.oidc_redirect_uri)
    if settings.auth_mode!='oidc' or not all(required) or len(settings.session_secret)<32:raise RuntimeError('Production requires configured OIDC, audience, client/redirect and a session secret of at least 32 characters.')
    for value in (settings.oidc_issuer,settings.oidc_jwks_url,settings.oidc_redirect_uri,settings.public_app_url,settings.public_preview_url):
        if urlsplit(value).scheme!='https':raise RuntimeError('Production identity, app and preview URLs must use HTTPS.')
    app=urlsplit(settings.public_app_url);preview=urlsplit(settings.public_preview_url)
    if (app.scheme,app.netloc)==(preview.scheme,preview.netloc):raise RuntimeError('Generated previews must use a different origin from the application.')
    if app.hostname!=preview.hostname:
        domain=settings.session_cookie_domain.lstrip('.')
        if not domain or any(host!=domain and not host.endswith('.'+domain) for host in (app.hostname,preview.hostname)):raise RuntimeError('Separate preview hosts require a shared, explicitly configured session cookie domain.')


def roles_from(claims):
    roles=claims.get('roles',[]);realm=claims.get('realm_access',{})
    result={r for r in roles if isinstance(r,str)} if isinstance(roles,list) else set()
    if isinstance(realm,dict) and isinstance(realm.get('roles'),list):result.update(r for r in realm['roles'] if isinstance(r,str))
    if isinstance(claims.get('scope'),str):result.update(claims['scope'].split())
    return result


def identity(claims):
    subject=claims.get('sub');tenant=claims.get(settings.oidc_tenant_claim) or subject
    if not isinstance(subject,str) or not 1<=len(subject)<=180 or not isinstance(tenant,str) or not 1<=len(tenant)<=180:raise HTTPException(401,'Identity needs a valid subject and tenant')
    return subject,tenant


def decode_provider_token(token,audience=None):
    if not settings.oidc_issuer or not settings.oidc_jwks_url:raise HTTPException(503,'OIDC is not configured')
    try:
        key=jwt.PyJWKClient(settings.oidc_jwks_url,cache_jwk_set=True,timeout=10).get_signing_key_from_jwt(token).key
        claims=jwt.decode(token,key,algorithms=['RS256','ES256'],issuer=settings.oidc_issuer,audience=audience or settings.oidc_audience or None,
                          options={'verify_aud':bool(audience or settings.oidc_audience),'require':['exp','iss','sub']})
        identity(claims);return claims
    except HTTPException:raise
    except Exception as error:raise HTTPException(401,'Invalid or expired OIDC token') from error


def authenticate(request):
    if settings.auth_mode=='local':return {'sub':'local-user','tenant_id':'local-user','roles':['admin','builder','viewer']},False
    authorization=request.headers.get('authorization','')
    if authorization.startswith('Bearer '):return decode_provider_token(authorization[7:]),False
    cookie=request.cookies.get('ux_session')
    if cookie and settings.session_secret:
        try:
            claims=jwt.decode(cookie,settings.session_secret,algorithms=['HS256'],audience='ux-orchestrator',issuer='ux-orchestrator-session',options={'require':['exp','sub','iss','aud']})
            identity(claims);return claims,True
        except Exception as error:raise HTTPException(401,'Session expired; sign in again') from error
    raise HTTPException(401,'Sign in or provide a Bearer token')


def can_access(project,claims,roles):
    if settings.auth_mode=='local':return True
    subject,tenant=identity(claims)
    return project.tenant_id==tenant and (project.created_by==subject or 'admin' in roles)


def project_query(db,claims,roles):
    query=db.query(Project)
    if settings.auth_mode=='local':return query
    subject,tenant=identity(claims);query=query.filter(Project.tenant_id==tenant)
    return query if 'admin' in roles else query.filter(Project.created_by==subject)


def require_project(db,identifier,claims,roles):
    project=db.get(Project,identifier)
    if not project or not can_access(project,claims,roles):raise HTTPException(404,'Project resource not found')
    return project


def authorize_resource(db,path,claims,roles):
    parts=path.strip('/').split('/')
    if len(parts)<4:return
    try:identifier=uuid.UUID(parts[3])
    except ValueError:return
    resource=parts[2]
    if resource=='projects':require_project(db,identifier,claims,roles)
    elif resource=='runs':
        run=db.get(Run,identifier)
        if not run:raise HTTPException(404,'Run not found')
        require_project(db,run.project_id,claims,roles)
    elif resource=='artifacts':
        artifact=db.get(GeneratedFile,identifier);run=db.get(Run,artifact.run_id) if artifact else None
        if not run:raise HTTPException(404,'Artifact not found')
        require_project(db,run.project_id,claims,roles)


def require_extraction(archive,claims,roles):
    if settings.auth_mode=='local':return
    ownership=archive/'owner.json'
    if not ownership.is_file():raise HTTPException(404,'Extraction not found')
    data=json.loads(ownership.read_text());subject,tenant=identity(claims)
    if data.get('tenant')!=tenant or data.get('subject')!=subject and 'admin' not in roles:raise HTTPException(404,'Extraction not found')


def extraction_visible(archive):
    """Source association must not scan another tenant's extraction metadata."""
    from app.services.run_control import CURRENT
    guard=CURRENT.get()
    if not guard or settings.auth_mode=='local':return True
    from app.database import SessionLocal
    with SessionLocal() as db:
        project=db.get(Project,guard.project_id)
        if not project:return False
        owner=archive/'owner.json'
        if not owner.is_file():return False
        data=json.loads(owner.read_text());return data.get('subject')==project.created_by and data.get('tenant')==project.tenant_id
