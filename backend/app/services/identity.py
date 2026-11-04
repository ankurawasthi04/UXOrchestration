"""Extract clearly labelled organisation identity; explicit setup fields win."""
import re

def resolve_identity(requirements: str, overrides: dict | None = None) -> dict:
    inferred = {}
    patterns = {
        'ministry': r'^\s*(?:[-*]\s*)?(?:parent\s+)?ministry(?:\s+name)?\s*[:=]\s*([^\n]+)',
        'department': r'^\s*(?:[-*]\s*)?(?:department|organisation|organization)(?:\s*(?:/\s*organisation)?\s+name)?\s*[:=]\s*([^\n]+)',
        'organisation_type': r'^\s*(?:[-*]\s*)?(?:organisation|organization)\s+type\s*[:=]\s*([^\n]+)',
    }
    for field, pattern in patterns.items():
        values = {v.strip().strip(' .') for v in re.findall(pattern, requirements, re.I|re.M)}
        if len(values) == 1:
            inferred[field] = values.pop()
    if 'ministry' not in inferred:
        names = set(re.findall(r'\b(Ministry of [A-Z][A-Za-z &-]+?)(?=\s*\(|[.,;\n]|$)', requirements))
        if len(names) == 1:
            inferred['ministry'] = names.pop().strip()
    kind = inferred.get('organisation_type','').lower()
    if 'state' in kind:
        inferred['organisation_type'] = 'state'
    elif 'central' in kind:
        inferred['organisation_type'] = 'central'
    elif kind:
        inferred['organisation_type'] = 'other'
    # An unidentified jurisdiction never receives an automatic emblem.
    return {**inferred, **{k:v.strip() for k,v in (overrides or {}).items() if isinstance(v,str) and v.strip()}}
