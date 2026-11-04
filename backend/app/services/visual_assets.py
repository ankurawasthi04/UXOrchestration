"""Select source-attributed DBIM visuals without inventing government identity."""
import json
import re
from pathlib import Path

LIBRARY = Path(__file__).resolve().parents[1] / 'standards' / 'visual-assets'


def plan_visual_assets(requirements: str, uploaded: list[dict], identity: dict | None = None) -> list[dict]:
    catalog_file = LIBRARY / 'catalog.json'
    catalog = json.loads(catalog_file.read_text(encoding='utf-8'))['assets'] if catalog_file.is_file() else []
    identity = identity or {}
    selected = [dict(a, origin='project-upload') for a in uploaded]
    roles = [('Public Service', 'icon', 'services'), ('Application', 'icon', 'application'),
             ('Contact Mail', 'icon', 'contact'), ('Contact Support', 'icon', 'help'),
             ('Shield', 'icon', 'trust'), ('Arrow Forward', 'icon', 'arrow'),
             ('Search', 'icon', 'search'), ('Language', 'icon', 'language'), ('Document', 'icon', 'document')]
    # Requirements influence relevance only; never become visible screen copy.
    if re.search(r'\b(agriculture|agricultural|farmer|farming)\b', requirements, re.I):
        personas = ['Farmer', 'Agricultural Educator', 'Rural Livelihood Seeker']
    elif re.search(r'\b(education|student|school|scholarship)\b', requirements, re.I):
        personas = ['Student', 'Educator', 'Academician']
    elif re.search(r'\b(health|healthcare|hospital|medical)\b', requirements, re.I):
        personas = ['Health Seeker', 'Health Professional', 'Family']
    elif re.search(r'\b(business|industry|entrepreneur|trade)\b', requirements, re.I):
        personas = ['Business Owner', 'Industry Professional', 'Skill Seeker']
    else:
        personas = ['Family', 'Youth', 'Pensioner']
    if not any(a['category'] in ('persona', 'illustration') for a in uploaded):
        roles += [(name, 'persona', 'audience-' + str(i)) for i, name in enumerate(personas)]
    if not any(a['category'] == 'font' for a in uploaded):
        roles += [('NotoSans-Regular.ttf', 'font', 'font-regular'), ('NotoSans-SemiBold.ttf', 'font', 'font-semibold'), ('NotoSans-Bold.ttf', 'font', 'font-bold')]
    organisation = identity.get('department') or identity.get('ministry')
    if organisation and not any(a['category'] == 'logo' for a in uploaded):
        roles += [(organisation, 'logo', 'organisation-logo')]
    if organisation and identity.get('organisation_type') == 'central' and not any(a['category'] == 'emblem' for a in uploaded):
        roles += [('National Emblem', 'emblem', 'identity-emblem')]
    for name, category, role in roles:
        # Explicitly named uploads take precedence over the library counterpart.
        user = next((a for a in selected if a['category'] == category and name.lower() in a['filename'].lower()), None)
        if user:
            user['role'] = role
            continue
        match = next((a for a in catalog if a['category'] == category and ' '.join(a['name'].casefold().split()) == ' '.join(name.casefold().split())), None)
        if match:
            selected.append({'filename': match['original_filename'], 'name': match['name'], 'category': category, 'role': role,
                             'path': 'assets/toolkit/' + match['file'], 'library_file': match['file'], 'origin': 'dbim-toolkit',
                             'source_url': match['source_url'], 'sha256': match['sha256']})
    return selected


def asset_source(asset: dict, workspace: Path) -> Path:
    if asset.get('origin') == 'dbim-toolkit':
        original = (LIBRARY / asset['library_file']).resolve()
        if original.parent != LIBRARY.resolve():
            raise ValueError('Invalid toolkit asset path')
    elif asset.get('origin') in ('openverse', 'wikimedia-commons'):
        original = (workspace / asset['object_key']).resolve()
        if workspace not in original.parents:
            raise ValueError('Invalid downloaded asset path')
    else:
        original = (workspace / asset['object_key']).resolve()
        if workspace not in original.parents:
            raise ValueError('Invalid uploaded asset path')
    return original
