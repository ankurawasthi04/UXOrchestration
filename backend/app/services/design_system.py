"""Standard-mode design system: brand-first, contrast-checked tokens for every screen.

Previously the Standard palette was one of five fixed themes chosen by hashing the
product title, and radius/shadow/type values were the same for every product.
This stage chooses tokens in this order:

1. Brand colours the user supplied: hex values labelled as brand/primary/accent
   colours in the SRS or the user-edited overlay, or the fill colours of a
   supplied or verified SVG logo.
2. Otherwise a model proposal grounded in the product brief (audience, tone)
   and this run's public domain research.
3. Otherwise (or if the proposal is invalid) the previous deterministic theme.

Code always validates the result: every colour must be a hex value and every
text/background pair used by the shared stylesheet must meet WCAG AA (4.5:1).
Failing colours are darkened or lightened until they pass, and each adjustment
is recorded. DBIM never uses this stage; its palette stays mandated.
"""
from __future__ import annotations

import re
import colorsys
from pathlib import Path

COLOR_KEYS = ('primary', 'primary_hover', 'accent', 'canvas', 'surface', 'ink', 'muted', 'border', 'soft',
              'success', 'warning', 'error')
HEX = re.compile(r'^#[0-9A-Fa-f]{6}$')
# (foreground, background) pairs the shared stylesheet renders as text.
TEXT_PAIRS = (('ink', 'canvas'), ('ink', 'surface'), ('muted', 'surface'), ('muted', 'canvas'),
              ('surface', 'primary'), ('surface', 'primary_hover'), ('surface', 'ink'), ('ink', 'soft'),
              ('success', 'surface'), ('warning', 'surface'), ('error', 'surface'), ('primary', 'surface'))
SHAPES = {'sharp': (4, 6, 10), 'balanced': (8, 12, 18), 'soft': (12, 18, 26)}
DENSITY = {'compact': (4, 8, 12, 16, 20, 28, 40), 'comfortable': (4, 8, 12, 16, 24, 32, 48), 'airy': (4, 8, 16, 24, 32, 48, 64)}
FONT_STACKS = {
    'humanist': 'ProjectFont,"Source Sans 3","Segoe UI",ui-sans-serif,system-ui,sans-serif',
    'geometric': 'ProjectFont,Inter,"Helvetica Neue",ui-sans-serif,system-ui,sans-serif',
    'grotesk': 'ProjectFont,"IBM Plex Sans","Segoe UI",ui-sans-serif,system-ui,sans-serif',
    'serif-accent': 'ProjectFont,"Source Sans 3",ui-sans-serif,system-ui,sans-serif',
}
BRAND_LABEL = re.compile(r'\b(brand|primary|secondary|accent|corporate|theme)\s+(?:colou?r|palette)s?\b[^\n#]{0,40}(#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{3})\b', re.I)


def _expand(value: str) -> str:
    value = value.upper()
    return '#' + ''.join(ch * 2 for ch in value[1:]) if len(value) == 4 else value


def _rgb(value: str) -> tuple[float, float, float]:
    return tuple(int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(rgb) -> str:
    return '#' + ''.join(f'{max(0, min(255, round(channel * 255))):02X}' for channel in rgb)


def _observed_color(value: str | None) -> str | None:
    """Normalize a safe CSS color observation to hex for the token system."""
    value = str(value or '').strip()
    if re.fullmatch(r'#[0-9A-Fa-f]{6}', value):
        return value.upper()
    if re.fullmatch(r'#[0-9A-Fa-f]{3}', value):
        return _expand(value)
    match = re.fullmatch(r'rgba?\(\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)(?:\s*,\s*[\d.]+)?\s*\)', value, re.I)
    if match:
        return _hex(tuple(min(255, float(channel)) / 255 for channel in match.groups()))
    return None


def _portal_brand(profile: dict, fallback_theme: dict) -> tuple[str | None, str | None]:
    """Prefer observed portal brand colors when extending an existing site."""
    colors = (profile.get('design_profile') or {}).get('colors', []) if isinstance(profile, dict) else []
    candidates = []
    for item in colors:
        if not isinstance(item, dict):
            continue
        value = _observed_color(item.get('value'))
        if not value:
            continue
        channels = _rgb(value)
        hue, lightness, saturation = colorsys.rgb_to_hls(*channels)
        # Avoid choosing text, white surfaces, or near-black borders as branding.
        if saturation >= .22 and .16 <= lightness <= .78:
            candidates.append((saturation * max(1, int(item.get('samples', 1))), hue, value))
    candidates.sort(reverse=True)
    primary = candidates[0][2] if candidates else None
    accent = None
    if len(candidates) > 1:
        second = next((item for item in candidates[1:] if abs(item[1] - candidates[0][1]) > .08), None)
        accent = second[2] if second else None
    # Prefer colors used by the actual application chrome and primary controls over
    # frequency alone (which can select a warning/active-state yellow as primary).
    semantic_primary: dict[str, int] = {}
    semantic_accent: dict[str, int] = {}
    secondary_primary: dict[str, int] = {}
    secondary_accent: dict[str, int] = {}
    for item in (profile.get('key_files') or []) if isinstance(profile, dict) else []:
        if not isinstance(item, dict) or item.get('role') != 'style/design system':
            continue
        source = str(item.get('content') or '')
        path = str(item.get('path') or '').lower()
        core_style = bool(re.search(r'(?:variables?|tokens?|theme|custom|common|global|main|style|responsive|app)[^/]*\.(?:css|scss|sass)$', path))
        for variable, value in re.findall(r'--(primary|brand|accent|secondary)[\w-]*\s*:\s*(#[0-9a-fA-F]{3,8})', source, re.I):
            normalized = _observed_color(value)
            if normalized:
                target = semantic_accent if variable.lower() in {'accent', 'secondary'} else semantic_primary
                target[normalized] = target.get(normalized, 0) + 40
        for selector, declarations in re.findall(r'([^{}]+)\{([^{}]*)\}', source, re.S):
            selector = selector.lower()
            is_primary = bool(re.search(r'(?:\.bg-primary|\.btn-primary|\.text-theme|\.primary|brand|topnav|navbar|main-nav|header|left[_-]?panel|sidebar|nav-menu)', selector))
            is_accent = bool(re.search(r'(?:accent|secondary|highlight)', selector)) or (
                bool(re.search(r'(?:active|current|selected)', selector))
                and bool(re.search(r'(?:nav|menu|tab|topbar|sidebar)', selector)))
            for prop, value in re.findall(r'(background(?:-color)?|color|border-color)\s*:\s*(#[0-9a-fA-F]{3,8})', declarations, re.I):
                normalized = _observed_color(value)
                if not normalized:
                    continue
                background = prop.lower().startswith('background')
                primary_target = semantic_primary if core_style else secondary_primary
                accent_target = semantic_accent if core_style else secondary_accent
                if is_primary:
                    primary_target[normalized] = primary_target.get(normalized, 0) + (10 if background else 4)
                if is_accent:
                    accent_target[normalized] = accent_target.get(normalized, 0) + (6 if background else 2)
    if not semantic_primary:
        semantic_primary = secondary_primary
    if not semantic_accent:
        semantic_accent = secondary_accent
    if semantic_primary:
        primary = max(semantic_primary.items(), key=lambda pair: (pair[1], pair[0]))[0]
    if semantic_accent:
        accent_candidate = max(semantic_accent.items(), key=lambda pair: (pair[1], pair[0]))[0]
        if accent_candidate != primary:
            accent = accent_candidate
    return primary, accent


def _reference_font(profile: dict) -> str | None:
    families = (profile.get('design_profile') or {}).get('font_families', []) if isinstance(profile, dict) else []
    for item in families:
        raw = item.get('value') if isinstance(item, dict) else item
        family = str(raw or '').split(',', 1)[0].replace('!important', '').strip().strip('"\'')
        normalized = re.sub(r'[^a-z0-9 -]', '', family.casefold()).strip()
        if normalized in {'', 'serif', 'sans serif', 'monospace', 'courier new', 'cursive', 'fantasy',
                          'system ui', 'ui sans serif', 'ui serif', 'ui monospace', 'emoji', 'fontawesome', 'dropify'}:
            continue
        if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}', family):
            return family
    return None


def luminance(value: str) -> float:
    channels = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in _rgb(value)]
    return sum(v * w for v, w in zip(channels, (.2126, .7152, .0722)))


def contrast(a: str, b: str) -> float:
    x, y = sorted((luminance(a), luminance(b)))
    return (y + .05) / (x + .05)


def _mix(value: str, target: str, amount: float) -> str:
    return _hex(tuple(a + (b - a) * amount for a, b in zip(_rgb(value), _rgb(target))))


def brand_colors(requirements: str, overlay: str, assets: list[dict], workspace: Path | None = None) -> dict:
    """Colours the user supplied, with where each came from."""
    found = []
    for origin, text in (('srs', requirements), ('overlay', overlay)):
        for label, value in BRAND_LABEL.findall(str(text or '')):
            found.append({'label': label.lower(), 'hex': _expand(value), 'origin': origin})
    if not found and workspace is not None:
        for asset in assets or []:
            if asset.get('category') != 'logo' or not str(asset.get('path', '')).lower().endswith('.svg'):
                continue
            try:
                from app.services.visual_assets import asset_source
                svg = asset_source(asset, workspace).read_text(encoding='utf-8', errors='ignore')[:400000]
            except (OSError, ValueError, TypeError):
                continue
            counts = {}
            for value in re.findall(r'(?:fill|stop-color|color)\s*[:=]\s*["\']?(#[0-9A-Fa-f]{6}|#[0-9A-Fa-f]{3})\b', svg):
                value = _expand(value)
                if 0.03 < luminance(value) < 0.8:  # ignore near-black/near-white outlines and backgrounds
                    counts[value] = counts.get(value, 0) + 1
            for value, _ in sorted(counts.items(), key=lambda item: -item[1])[:2]:
                found.append({'label': 'logo', 'hex': value, 'origin': 'logo:' + str(asset.get('filename'))})
            if found:
                break
    primary = next((item for item in found if item['label'] in ('brand', 'primary', 'corporate', 'theme', 'logo')), None)
    accent = next((item for item in found if item is not primary and item['label'] in ('secondary', 'accent', 'logo')), None)
    return {'primary': primary, 'accent': accent, 'all': found[:6]}


def ensure_contrast(tokens: dict) -> list[dict]:
    """Adjust colours in place until every text pair reaches 4.5:1; return the adjustments."""
    adjustments = []
    for fg, bg in TEXT_PAIRS:
        attempts = 0
        while contrast(tokens[fg], tokens[bg]) < 4.5 and attempts < 24:
            attempts += 1
            # Move the foreground away from the background: darken on light backgrounds,
            # lighten on dark ones. Brand surfaces (primary) are darkened as the background.
            if fg == 'surface' and bg in ('primary', 'primary_hover', 'ink'):
                target, key = '#000000', bg
            else:
                target, key = ('#000000' if luminance(tokens[bg]) > 0.18 else '#FFFFFF'), fg
            before = tokens[key]
            tokens[key] = _mix(tokens[key], target, 0.12)
            if attempts == 1:
                adjustments.append({'token': key, 'from': before, 'pair': fg + ' on ' + bg})
        if contrast(tokens[fg], tokens[bg]) < 4.5:
            raise ValueError(f'{fg} on {bg} cannot reach 4.5:1 contrast')
        for item in adjustments:
            if item['pair'] == fg + ' on ' + bg:
                item['to'] = tokens[item['token']]
                item['ratio'] = round(contrast(tokens[fg], tokens[bg]), 2)
    for fg, bg in TEXT_PAIRS:  # a later adjustment must not have broken an earlier pair
        if contrast(tokens[fg], tokens[bg]) < 4.5:
            raise ValueError(f'{fg} on {bg} falls below 4.5:1 after adjustment')
    if tokens['primary_hover'] == tokens['primary']:
        tokens['primary_hover'] = _mix(tokens['primary'], '#000000', 0.15)
    return adjustments


def derive_palette(primary: str, accent: str | None, fallback: dict) -> dict:
    """Complete palette around fixed brand colours, keeping neutral roles accessible."""
    tokens = dict(fallback)
    tokens['primary'] = primary
    tokens['primary_hover'] = _mix(primary, '#000000', 0.18)
    tokens['accent'] = accent or fallback['accent']
    tokens['soft'] = _mix(primary, '#FFFFFF', 0.9)
    tokens['canvas'] = _mix(primary, '#FFFFFF', 0.96)
    tokens['border'] = _mix(primary, '#FFFFFF', 0.82)
    tokens['ink'] = _mix(primary, '#000000', 0.78)
    tokens['muted'] = _mix(tokens['ink'], '#FFFFFF', 0.35)
    tokens['surface'] = '#FFFFFF'
    return tokens


def validate_proposal(result: dict) -> dict:
    if not isinstance(result, dict):
        raise ValueError('Return a design-system object')
    colors = result.get('colors')
    if not isinstance(colors, dict) or any(not isinstance(colors.get(key), str) or not HEX.match(colors[key]) for key in COLOR_KEYS):
        raise ValueError('colors must give a #RRGGBB value for each of: ' + ', '.join(COLOR_KEYS))
    for key, allowed in (('shape', SHAPES), ('density', DENSITY), ('type_personality', FONT_STACKS)):
        if result.get(key) not in allowed:
            raise ValueError(key + ' must be one of: ' + ', '.join(allowed))
    ratio = result.get('type_scale_ratio')
    if not isinstance(ratio, (int, float)) or not 1.125 <= ratio <= 1.333:
        raise ValueError('type_scale_ratio must be a number from 1.125 to 1.333')
    tokens = {key: colors[key].upper() for key in COLOR_KEYS}
    # The core pairs must already be readable as proposed; smaller misses are corrected in code.
    if contrast(tokens['ink'], tokens['surface']) < 4.5 or contrast(tokens['surface'], tokens['primary']) < 3:
        raise ValueError('Proposal contrast is too low: ink on surface needs 4.5:1 and surface text on primary at least 3:1')
    ensure_contrast(dict(tokens))  # raises when unreachable
    return result


def _type_scale(ratio: float) -> dict:
    base = 16
    sizes = {name: round(base * ratio ** step, 1) for name, step in
             (('small', -1), ('body', 0), ('lead', 1), ('h3', 2), ('h2', 3), ('h1', 4), ('display', 5))}
    return {name + '_px': value for name, value in sizes.items()}


def build_design_system(contract: dict, requirements: str, assets: list[dict], configuration, cache_root, usage,
                        fallback_theme: dict, workspace: Path | None = None, progress=None) -> dict:
    """Return the design-system record (never raises except for a stop request)."""
    brand = brand_colors(requirements, contract.get('user_requirements_overlay', ''), assets, workspace)
    portal_extension = contract.get('portal_extension') if isinstance(contract.get('portal_extension'), dict) else {}
    portal_profile = portal_extension.get('profile') if isinstance(portal_extension.get('profile'), dict) else {}
    portal_primary, portal_accent = _portal_brand(portal_profile, fallback_theme) if portal_extension.get('enabled') else (None, None)
    codebase_extension = contract.get('codebase_extension') if isinstance(contract.get('codebase_extension'), dict) else {}
    codebase_profile = codebase_extension.get('profile') if isinstance(codebase_extension.get('profile'), dict) else {}
    codebase_primary, codebase_accent = _portal_brand(codebase_profile, fallback_theme) if codebase_extension.get('enabled') else (None, None)
    brief = contract.get('product_brief') or {}
    research = (contract.get('domain_inspiration') or {}).get('common_patterns', [])
    record = {'method': 'FALLBACK', 'brand_sources': brand['all'], 'adjustments': []}
    proposal = None
    if portal_primary:
        # Existing-portal extension is a brand-continuity task: do not let a
        # new model palette override the observed site's visual identity.
        brand['primary'] = {'label': 'portal', 'hex': portal_primary, 'origin': 'inspected_portal'}
        brand['accent'] = {'label': 'portal', 'hex': portal_accent, 'origin': 'inspected_portal'} if portal_accent else None
        brand['all'] = [item for item in (brand['primary'], brand['accent']) if item]
    elif codebase_primary:
        brand['primary'] = {'label': 'existing project', 'hex': codebase_primary, 'origin': 'inspected_codebase'}
        brand['accent'] = {'label': 'existing project', 'hex': codebase_accent, 'origin': 'inspected_codebase'} if codebase_accent else None
        brand['all'] = [item for item in (brand['primary'], brand['accent']) if item]
    if configuration is not None and not brand['primary']:
        from app.services.production_pipeline import checked_request
        try:
            proposal = checked_request(configuration, 'design-system', {
                'product': {key: brief.get(key) for key in ('product_name', 'purpose', 'audiences', 'tone', 'value_points')},
                'screens': [screen.get('title') for screen in contract.get('screens', [])][:24],
                'public_domain_patterns': research[:12],
                'output_contract': (
                    'Return {"colors":{' + ','.join(f'"{key}":"#RRGGBB"' for key in COLOR_KEYS) + '},'
                    '"shape":"sharp|balanced|soft","density":"compact|comfortable|airy",'
                    '"type_personality":"humanist|geometric|grotesk|serif-accent","type_scale_ratio":1.2,'
                    '"rationale":"one or two sentences tying the choices to the audience and tone"}. '
                    'Choose a palette that suits this audience and tone, not a generic SaaS purple. Text colours (ink, muted, '
                    'success, warning, error, primary) must reach 4.5:1 on surface; white text must reach 4.5:1 on primary. '
                    'Use compact density for data-heavy staff tools and airy for marketing or consumer pages. Do not copy '
                    'another organisation\'s brand colours.')},
                validate_proposal, cache_root, usage, progress)
        except Exception as error:
            from app.services.run_control import RunStopped
            if isinstance(error, RunStopped):
                raise
            record['proposal_unavailable'] = str(error)[:300]
    if portal_primary:
        tokens = derive_palette(portal_primary, portal_accent, fallback_theme)
        record['method'] = 'PORTAL_REFERENCE'
        shape, density, personality, ratio = 'balanced', 'comfortable', 'humanist', 1.2
    elif codebase_primary:
        tokens = derive_palette(codebase_primary, codebase_accent, fallback_theme)
        record['method'] = 'CODEBASE_REFERENCE'
        shape, density, personality, ratio = 'balanced', 'comfortable', 'humanist', 1.2
    elif brand['primary']:
        tokens = derive_palette(brand['primary']['hex'], (brand['accent'] or {}).get('hex'), fallback_theme)
        record['method'] = 'USER_BRAND'
        shape, density, personality, ratio = 'balanced', 'comfortable', 'humanist', 1.2
    elif proposal:
        tokens = {key: proposal['colors'][key].upper() for key in COLOR_KEYS}
        record['method'] = 'MODEL'
        record['rationale'] = str(proposal.get('rationale', ''))[:400]
        shape, density, personality, ratio = proposal['shape'], proposal['density'], proposal['type_personality'], float(proposal['type_scale_ratio'])
    else:
        tokens = {key: fallback_theme[key] for key in COLOR_KEYS}
        shape, density, personality, ratio = 'balanced', 'comfortable', 'geometric', 1.25
    tokens['name'] = 'Brand' if record['method'] == 'USER_BRAND' else fallback_theme.get('name', 'Product') if record['method'] == 'FALLBACK' else 'Custom'
    record['adjustments'] = ensure_contrast(tokens)
    radius = SHAPES[shape]
    space = DENSITY[density]
    portal_font = (fallback_theme.get('portal_font_family') if isinstance(fallback_theme, dict) else None)
    if not portal_font and codebase_extension.get('enabled'):
        portal_font = _reference_font(codebase_profile)
    if not portal_font:
        portal_font = _reference_font(portal_profile)
    reference_brand = portal_primary or codebase_primary
    font_stack = (str(portal_font) + ',Inter,"Segoe UI",ui-sans-serif,system-ui,sans-serif') if reference_brand and portal_font else FONT_STACKS[personality]
    record.update({
        'theme_tokens': tokens,
        'shape': shape, 'density': density, 'type_personality': personality,
        'radius': {'sm': radius[0], 'md': radius[1], 'lg': radius[2]},
        'spacing_px': list(space),
        'font_stack': font_stack,
        'type_scale': {'ratio': ratio, **_type_scale(ratio)},
        'contrast_checked_pairs': [{'pair': fg + ' on ' + bg, 'ratio': round(contrast(tokens[fg], tokens[bg]), 2)} for fg, bg in TEXT_PAIRS],
    })
    return record


def apply_design_system(agent_prompts: dict, record: dict) -> None:
    """Make the design system the shared visual specification every screen receives."""
    visual = (agent_prompts.get('global_brief') or {}).get('visual_system')
    if not isinstance(visual, dict):
        return
    visual['theme_tokens'] = record['theme_tokens']
    visual['theme_name'] = record['theme_tokens'].get('name')
    visual['design_system'] = {key: record[key] for key in ('shape', 'density', 'type_personality', 'radius', 'spacing_px',
                                                            'font_stack', 'type_scale')} | {'method': record['method']}
    tokens = visual.setdefault('design_tokens', {})
    tokens['typography'] = ('Use the shared font stack and this type scale (px): ' + ', '.join(
        f"{name.replace('_px', '')} {value}" for name, value in record['type_scale'].items() if name.endswith('_px'))
        + '. Keep body line height near 1.6 and headings near 1.2.')
    tokens['spacing_and_shape'] = ('Use only the spacing scale ' + '/'.join(str(v) for v in record['spacing_px'])
                                   + 'px and radii ' + '/'.join(str(v) for v in record['radius'].values())
                                   + 'px (small controls / cards / large panels) via the shared CSS variables.')
