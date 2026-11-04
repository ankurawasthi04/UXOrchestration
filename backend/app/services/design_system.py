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
    brief = contract.get('product_brief') or {}
    research = (contract.get('domain_inspiration') or {}).get('common_patterns', [])
    record = {'method': 'FALLBACK', 'brand_sources': brand['all'], 'adjustments': []}
    proposal = None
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
    if brand['primary']:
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
    record.update({
        'theme_tokens': tokens,
        'shape': shape, 'density': density, 'type_personality': personality,
        'radius': {'sm': radius[0], 'md': radius[1], 'lg': radius[2]},
        'spacing_px': list(space),
        'font_stack': FONT_STACKS[personality],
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
