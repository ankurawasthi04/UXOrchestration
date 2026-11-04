"""OIDC Authorization Code + PKCE; tokens remain in HttpOnly server cookies."""
import base64
import hashlib
import hmac
import re
import secrets
import time
import uuid
from urllib.parse import urlencode,urlsplit

import httpx
import jwt
from fastapi import APIRouter,HTTPException,Request,Depends
from fastapi.responses import RedirectResponse
from app.database import get_db
from app.settings import settings
from app.services.authorization import decode_provider_token,identity,roles_from,require_project

router=APIRouter(prefix='/api/v1/auth')


def cookie_options():
    return {'httponly':True,'secure':settings.deployment_mode=='production','samesite':'lax','path':'/',**({'domain':settings.session_cookie_domain} if settings.session_cookie_domain else {})}


def discovery():
    if not settings.oidc_issuer or not settings.oidc_client_id or not settings.session_secret:raise HTTPException(503,'Configure production OIDC login first')
    try:
        response=httpx.get(settings.oidc_issuer.rstrip('/')+'/.well-known/openid-configuration',timeout=10,follow_redirects=False);response.raise_for_status();data=response.json()
        if data.get('issuer')!=settings.oidc_issuer:raise ValueError('Issuer mismatch')
        for key in ('authorization_endpoint','token_endpoint'):
            parsed=urlsplit(data[key])
            if not parsed.hostname or parsed.scheme not in ('https','http') or settings.deployment_mode=='production' and parsed.scheme!='https':raise ValueError('Invalid OIDC endpoint')
        return data
    except Exception as error:raise HTTPException(503,'Identity provider discovery unavailable') from error


@router.get('/config')
def auth_configuration():
    return {'mode':settings.auth_mode,'login_url':'/api/v1/auth/login','preview_origin':settings.public_preview_url.rstrip('/'),'deployment':settings.deployment_mode}


@router.get('/login')
def start_login():
    if settings.auth_mode=='local':return RedirectResponse(settings.public_app_url)
    config=discovery();state=secrets.token_urlsafe(32);nonce=secrets.token_urlsafe(32);verifier=secrets.token_urlsafe(48)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    url=config['authorization_endpoint']+'?'+urlencode({'response_type':'code','client_id':settings.oidc_client_id,'redirect_uri':settings.oidc_redirect_uri,'scope':'openid profile','state':state,'nonce':nonce,'code_challenge':challenge,'code_challenge_method':'S256'})
    response=RedirectResponse(url)
    token=jwt.encode({'state':state,'nonce':nonce,'verifier':verifier,'exp':int(time.time())+600,'aud':'ux-oauth-state'},settings.session_secret,algorithm='HS256')
    response.set_cookie('ux_oauth',token,max_age=600,**cookie_options());return response


@router.get('/callback')
def complete_login(request:Request,code:str='',state:str=''):
    try:
        saved=jwt.decode(request.cookies.get('ux_oauth',''),settings.session_secret,algorithms=['HS256'],audience='ux-oauth-state',options={'require':['exp','aud']})
        if not code or not state or not hmac.compare_digest(state,saved['state']):raise ValueError('State mismatch')
    except Exception as error:raise HTTPException(401,'Login state expired or invalid; sign in again') from error
    config=discovery();payload={'grant_type':'authorization_code','code':code,'redirect_uri':settings.oidc_redirect_uri,'client_id':settings.oidc_client_id,'code_verifier':saved['verifier']}
    if settings.oidc_client_secret:payload['client_secret']=settings.oidc_client_secret
    try:
        response=httpx.post(config['token_endpoint'],data=payload,timeout=15,follow_redirects=False);response.raise_for_status();result=response.json()
        claims=decode_provider_token(result['id_token'],settings.oidc_client_id)
        if not hmac.compare_digest(str(claims.get('nonce','')),saved['nonce']):raise ValueError('Nonce mismatch')
    except Exception as error:raise HTTPException(401,'Identity provider login failed') from error
    subject,tenant=identity(claims);now=int(time.time());expires=min(now+settings.session_lifetime_seconds,int(claims['exp']))
    session=jwt.encode({'sub':subject,settings.oidc_tenant_claim:tenant,'roles':sorted(roles_from(claims)),'iss':'ux-orchestrator-session','aud':'ux-orchestrator','iat':now,'exp':expires},settings.session_secret,algorithm='HS256')
    response=RedirectResponse(settings.public_app_url);response.delete_cookie('ux_oauth',**{k:v for k,v in cookie_options().items() if k in ('path','domain')})
    response.set_cookie('ux_session',session,max_age=expires-now,**cookie_options());return response


@router.post('/logout')
def logout():
    response=RedirectResponse(settings.public_app_url,status_code=303);response.delete_cookie('ux_session',**{k:v for k,v in cookie_options().items() if k in ('path','domain')});return response


@router.get('/preview')
def authorize_preview(request:Request,db=Depends(get_db)):
    path=urlsplit(request.headers.get('x-preview-path','')).path
    match=re.match(r'^/([0-9a-fA-F-]{36})/',path)
    if not match:raise HTTPException(403,'Preview access denied')
    from app.models import Run
    try:run=db.get(Run,uuid.UUID(match[1]))
    except ValueError:run=None
    if not run:raise HTTPException(403,'Preview access denied')
    try:require_project(db,run.project_id,request.state.user,request.state.roles)
    except HTTPException as error:raise HTTPException(403,'Preview access denied') from error
    return {'authorized':True}
