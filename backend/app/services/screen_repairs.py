"""Small deterministic fixes for common generated-screen failures."""
import re


def _skip_css_comment_or_string(source, index):
    if source.startswith('/*', index):
        end = source.find('*/', index + 2)
        return len(source) if end < 0 else end + 2
    if source[index:index + 1] in ('"', "'"):
        quote = source[index]
        index += 1
        while index < len(source):
            if source[index] == '\\':
                index += 2
            elif source[index] == quote:
                return index + 1
            else:
                index += 1
        return len(source)
    return index


def _css_rule_end(source, start, name_end, is_import):
    index = name_end
    if is_import:
        parens = 0
        while index < len(source):
            skipped = _skip_css_comment_or_string(source, index)
            if skipped != index:
                index = skipped
                continue
            char = source[index]
            if char == '(':
                parens += 1
            elif char == ')' and parens:
                parens -= 1
            elif char == ';' and not parens:
                return index + 1
            index += 1
        return index

    while index < len(source):
        skipped = _skip_css_comment_or_string(source, index)
        if skipped != index:
            index = skipped
            continue
        if source[index] == ';':
            return index + 1
        if source[index] == '{':
            depth = 1
            index += 1
            while index < len(source) and depth:
                skipped = _skip_css_comment_or_string(source, index)
                if skipped != index:
                    index = skipped
                    continue
                if source[index] == '{':
                    depth += 1
                elif source[index] == '}':
                    depth -= 1
                index += 1
            return index
        index += 1
    return index


def remove_forbidden_screen_css(css):
    """Remove screen-local imports, font faces and keyframes without touching media rules."""
    pattern = re.compile(r'@(?:import\b|font-face\b|(?:-[a-z\d]+-)?keyframes\b)', re.I)
    spans = []
    index = 0
    while index < len(css):
        skipped = _skip_css_comment_or_string(css, index)
        if skipped != index:
            index = skipped
            continue
        match = pattern.match(css, index)
        if not match:
            index += 1
            continue
        name = match.group(0).casefold()
        end = _css_rule_end(css, match.start(), match.end(), name.startswith('@import'))
        spans.append((match.start(), end, name))
        index = max(end, match.end())
    if not spans:
        return css, []
    pieces = []
    cursor = 0
    for start, end, name in spans:
        pieces.append(css[cursor:start])
        # Retain line breaks to keep any subsequent diagnostics easy to read.
        pieces.append('\n' * css[start:end].count('\n'))
        cursor = end
    pieces.append(css[cursor:])
    return ''.join(pieces), [name for _, _, name in spans]


def repair_common_javascript_typos(javascript):
    """Fix the unambiguous malformed conditional emitted as ``if, (``."""
    fixed, count = re.subn(r'\bif\s*,\s*\(', 'if (', javascript)
    return fixed, count


def apply_exact_patches(candidate, response):
    """Apply a compact model patch only when every source fragment is unique."""
    if isinstance(response, dict) and all(isinstance(response.get(field), str) for field in ('html', 'css', 'javascript')):
        # Older/cached model responses may still use the original full-screen schema.
        return {field: response[field] for field in ('html', 'css', 'javascript')}
    patches = response.get('patches') if isinstance(response, dict) else None
    if not isinstance(patches, list) or not patches:
        raise ValueError('Correction response must contain a non-empty patches array')
    updated = dict(candidate)
    for patch in patches:
        if not isinstance(patch, dict) or patch.get('field') not in ('html', 'css', 'javascript'):
            raise ValueError('Each correction patch must target html, css or javascript')
        if not isinstance(updated.get(patch['field']), str):
            raise ValueError('Cannot apply a correction patch: the rejected screen is missing its '+patch['field']+' field; regenerate the complete screen response instead')
        old, new = patch.get('find'), patch.get('replace')
        if not isinstance(old, str) or not old or not isinstance(new, str):
            raise ValueError('Each correction patch needs exact find and replace strings')
        if updated[patch['field']].count(old) != 1:
            raise ValueError('Correction patch source must match exactly once in ' + patch['field'])
        updated[patch['field']] = updated[patch['field']].replace(old, new, 1)
    return updated
