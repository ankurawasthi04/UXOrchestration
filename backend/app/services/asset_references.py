"""Reconcile model asset aliases with known export paths; never invent files."""
import re
from collections import defaultdict
from urllib.parse import quote

_ASSET_REFERENCE=re.compile(r'assets/[A-Za-z0-9_./-]+')
_ASSET_PLACEHOLDER='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 190"><rect x="1" y="1" width="318" height="188" rx="12" fill="none" stroke="currentColor" stroke-opacity=".18"/><circle cx="112" cy="76" r="22" fill="none" stroke="currentColor" stroke-opacity=".32"/><path d="M24 158l72-62 48 42 36-28 116 48" fill="none" stroke="currentColor" stroke-opacity=".32" stroke-width="4"/></svg>'
_ASSET_PLACEHOLDER_URI='data:image/svg+xml,'+quote(_ASSET_PLACEHOLDER,safe='')

def reconcile_asset_references(files: dict[str,str], assets: list[dict]) -> dict[str,str]:
    aliases = defaultdict(set)
    for asset in assets:
        for name in {asset['filename'], quote(asset['filename'])}:
            for prefix in ('/assets/', './assets/', 'assets/'):
                aliases[prefix+name].add(asset['path'])
        aliases['/'+asset['path']].add(asset['path'])
    for path in files:
        if path.startswith('assets/'):
            aliases['/'+path].add(path)
    mapping = {alias:next(iter(targets)) for alias,targets in aliases.items() if len(targets)==1}
    if not mapping:
        return dict(files)
    pattern = re.compile(r'(?<![A-Za-z0-9_./-])('+'|'.join(re.escape(p) for p in sorted(mapping,key=len,reverse=True))+r')(?![A-Za-z0-9_./-])')
    import posixpath
    result = {}
    for name, content in files.items():
        if name.endswith(('.html','.css')):
            content = pattern.sub(lambda m:posixpath.relpath(mapping[m[1]], posixpath.dirname(name) or '.'),content)
        elif name.endswith(('.jsx','.tsx','.js','.ts')):
            content = pattern.sub(lambda m:mapping[m[1]],content)
            for path in set(mapping.values()):
                relative = posixpath.relpath(path, posixpath.dirname(name) or '.')
                if not relative.startswith('.'):
                    relative = './'+relative
                content = re.sub(r"(from\s*[\"'])"+re.escape(path)+r"([\"'])",lambda m:m[1]+relative+m[2],content)
        result[name] = content
    return result


def adapt_preview_routes(files: dict[str,str], technology: str) -> dict[str,str]:
    if technology != 'REACT':
        return dict(files)
    import json
    routes = [p['route'] for p in json.loads(files.get('pages.json','{"pages":[]}')).get('pages',[]) if isinstance(p.get('route'),str)]
    result = {}
    for name, content in files.items():
        if name.endswith(('.jsx','.tsx','.js','.ts')):
            # Only adapt a named router imported from the approved routing package.
            content = re.sub(r"import\s*\{([^}]+)\}\s*from\s*(['\"])react-router-dom\2", lambda m:'import {'+re.sub(r'\bBrowserRouter\b','HashRouter',m[1])+"} from 'react-router-dom'",content)
            if re.search(r'import\s*\{[^}]*\bHashRouter\b',content):
                content = content.replace('<BrowserRouter','<HashRouter').replace('</BrowserRouter','</HashRouter')
            for route in routes:
                content = re.sub(r'(href\s*=\s*["\"])'+re.escape(route)+r'(["\"])', lambda m:m[1]+'#'+route+m[2],content)
        result[name] = content
    return result


def dbim_visual_gaps(files: dict[str,str], assets: list[dict]) -> list[str]:
    visible = '\n'.join(v for k,v in files.items() if k.endswith(('.html','.jsx','.tsx','.js','.ts')))
    gaps = [tag for tag in ('header','main','footer') if not re.search(r'<'+tag+r'\b',visible,re.I)]
    gaps += ['identity-asset' for a in assets if a['category'] in ('emblem','logo') and a['path'] not in visible]
    return sorted(set(gaps))



def reject_missing_source_assets(files, assets):
    """Check assets embedded in React string pages as well as ordinary HTML/CSS."""
    allowed={a['path'].lstrip('/') for a in assets}|{k.lstrip('/') for k in files if k.startswith('assets/')}
    missing=set()
    for name,source in files.items():
        if name.endswith(('.html','.css','.jsx','.tsx','.js','.ts')):
            for reference in re.findall(r'assets/[A-Za-z0-9_./-]+',source):
                if reference not in allowed:missing.add(reference)
    if missing:raise ValueError('Generated UI references missing selected assets: '+', '.join(sorted(missing)))


def repair_unselected_asset_references(files, assets):
    """Replace model-invented local asset paths with an honest neutral visual fallback.

    Supplied and selected assets are preserved. This keeps an optional, unavailable
    image from breaking an otherwise complete UI build, and emits a report so the
    missing source art remains visible to reviewers.
    """
    allowed={a.get('path','').lstrip('/') for a in assets if a.get('path')}|{k.lstrip('/') for k in files if k.startswith('assets/')}
    references={}
    for name,source in files.items():
        if name.endswith(('.html','.css','.jsx','.tsx','.js','.ts')):
            for reference in _ASSET_REFERENCE.findall(source):
                if reference not in allowed:references.setdefault(reference,[]).append(name)
    if not references:return dict(files),{'status':'NO_FALLBACKS_NEEDED','references':[]}
    result={}
    for name,source in files.items():
        if name.endswith(('.html','.css','.jsx','.tsx','.js','.ts')):
            for reference in references:
                escaped=re.escape(reference)
                # An import of a nonexistent image cannot be compiled. Replace the
                # binding itself with a data URI rather than leaving a bad import.
                source=re.sub(r'\bimport\s+([A-Za-z_$][\w$]*)\s+from\s+([\'"])'+escaped+r'\2\s*;?',
                              lambda m:'const '+m.group(1)+' = '+repr(_ASSET_PLACEHOLDER_URI)+';',source)
                source=re.sub(r'(?<![A-Za-z0-9])(?:\.\.?/|/)*'+escaped+r'(?![A-Za-z0-9_.-])',_ASSET_PLACEHOLDER_URI,source)
        result[name]=source
    return result,{'status':'MISSING_REFERENCES_REPLACED','references':[{'path':path,'files':sorted(set(names)),'replacement':'inline neutral visual placeholder'} for path,names in sorted(references.items())]}
