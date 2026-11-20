"""Safe, read-only inspection of uploaded application source archives.

Project files are treated as untrusted data. This module never imports, runs,
installs, or evaluates code from an uploaded archive.
"""
from __future__ import annotations

import hashlib
import json
import re
import stat
import zipfile
import colorsys
import html
from pathlib import Path, PurePosixPath
from html.parser import HTMLParser

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_EXPANDED_BYTES = 500 * 1024 * 1024
MAX_ENTRIES = 20_000
MAX_CONTEXT_FILES = 42
MAX_CANDIDATE_FILES = 300
MAX_CONTEXT_FILE_BYTES = 12_000
MAX_CONTEXT_BYTES = 220_000
CONTEXT_ROLE_BUDGETS = {
    'framework manifest': (2, 16_000), 'routing convention': (4, 30_000),
    'shared layout': (6, 40_000), 'screen/component example': (14, 72_000),
    'style/design system': (14, 54_000), 'project documentation': (2, 8_000),
}
CANDIDATE_ROLE_LIMITS = {'framework manifest': 12, 'routing convention': 30, 'shared layout': 50,
                         'screen/component example': 100, 'style/design system': 100,
                         'project documentation': 8}
SKIP_DIRS = {'.git', '.svn', '.hg', 'node_modules', 'vendor', 'dist', 'build', 'target',
             '__pycache__', '.venv', 'venv', '.next', '.angular', 'coverage', '.idea', '.vscode',
             'database', 'storage', 'backups', 'backup', 'logs', 'private', 'tmp', 'temp'}
SECRET_NAME = re.compile(r'(?i)(^|/)(?:\.env(?:\..*)?|secrets?[^/]*|credentials?[^/]*|id_rsa|id_ed25519)(?:$|/)|\.(?:pem|key|p12|pfx|sql|db|sqlite|csv|xlsx?|jsonl|log|bak|dump)$')
SECRET_ASSIGNMENT = re.compile(r'(?im)(\b(?:api[_-]?key|app[_-]?key|access[_-]?key|client[_-]?secret|secret|password|passwd|token|private[_-]?key|encryption[_-]?key|connection[_-]?string|credential|authorization|bearer)\b\s*[=:]\s*)([^\r\n]+)')
HEX_COLOR = re.compile(r'(?<![\w-])#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![\w-])')
FONT_FAMILY = re.compile(r'(?i)font-family\s*:\s*([^;{}]+)')
GENERIC_FONTS = {'serif', 'sans-serif', 'monospace', 'cursive', 'fantasy', 'system-ui',
                 'ui-sans-serif', 'ui-serif', 'ui-monospace', 'emoji', 'fontawesome', 'dropify'}

FRAMEWORK_LABELS = {
    'AUTO': 'Auto-detect', 'CODEIGNITER_3': 'CodeIgniter 3', 'CODEIGNITER_4': 'CodeIgniter 4',
    'LARAVEL': 'Laravel', 'ANGULAR': 'Angular', 'REACT': 'React', 'NEXTJS': 'Next.js',
    'VUE': 'Vue', 'DJANGO': 'Django', 'FLASK': 'Flask', 'SPRING_BOOT': 'Spring Boot',
    'ASP_NET': 'ASP.NET', 'OTHER': 'Other / custom',
}


def _safe_name(raw: str) -> str:
    normalized = raw.replace('\\', '/')
    if '\x00' in normalized or normalized.startswith('/') or ':' in normalized or re.match(r'^[A-Za-z]:', normalized):
        raise ValueError('ZIP contains an absolute or invalid path')
    if '//' in normalized:
        raise ValueError('ZIP contains an invalid path with repeated separators')
    path = PurePosixPath(normalized)
    if any(part in ('', '.', '..') for part in path.parts):
        raise ValueError('ZIP contains a path traversal entry')
    return path.as_posix()


def _ignored(path: str) -> bool:
    parts = PurePosixPath(path).parts
    if any(part.lower() in SKIP_DIRS for part in parts):
        return True
    return bool(SECRET_NAME.search(path))


def _role(path: str) -> str | None:
    name = PurePosixPath(path).name.lower()
    lower = path.lower()
    parts = {part.lower() for part in PurePosixPath(path).parts}
    # Third-party and print/PDF templates are poor evidence for the application UI.
    if parts & {'third_party', 'third-party', 'vendor', 'plugins'} or '/reports/ajax/pdf/' in '/' + lower:
        return None
    if re.search(r'(?:_old|_backup|_copy|_\d{1,2}[_-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\.bak)(?:\.|$)', name):
        return None
    if name in {'package.json', 'composer.json', 'angular.json', 'manage.py', 'pom.xml', 'build.gradle', 'build.gradle.kts'} or lower.endswith('.csproj'):
        return 'framework manifest'
    if name in {'requirements.txt', 'pyproject.toml'}:
        return 'framework manifest'
    if re.search(r'(^|/)(routes?)(/|\.|$)|route\.(?:tsx?|jsx?)$', lower):
        return 'routing convention'
    if re.search(r'(^|/)(layouts?|shell|navigation|navbar|header|footer)(/|\.|$)', lower) or name in {'app.blade.php', 'master.blade.php'}:
        return 'shared layout'
    if re.search(r'(^|/)(components?|views?|pages?)(/|\.|$)', lower):
        return 'screen/component example'
    if name in {'tailwind.config.js', 'tailwind.config.ts', 'vite.config.js', 'vite.config.ts', 'webpack.config.js'} or lower.endswith(('.scss', '.sass', '.css')):
        return 'style/design system'
    if name in {'readme.md', 'readme.txt'}:
        return 'project documentation'
    return None


class _TemplateStructureParser(HTMLParser):
    """Collect page/form structure from markup without evaluating project code."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.form_count = 0
        self.fields = []
        self.headings = []
        self.labels = []
        self.actions = []
        self.table_headers = []
        self.classes = {}
        self.captures = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form':
            self.form_count += 1
        for name in re.findall(r'[A-Za-z_-][A-Za-z0-9_-]*', attrs.get('class', '')):
            self.classes[name] = self.classes.get(name, 0) + 1
        if tag in {'input', 'select', 'textarea'}:
            field = {'element': tag}
            for key in ('type', 'name', 'placeholder', 'aria-label'):
                if attrs.get(key):
                    field[key.replace('-', '_')] = str(attrs[key])[:100]
            if 'required' in attrs or attrs.get('aria-required') == 'true':
                field['required'] = True
            self.fields.append(field)
        if tag in {'h1', 'h2', 'h3', 'h4', 'legend', 'label', 'button', 'th'}:
            self.captures.append({'tag': tag, 'text': []})

    def handle_data(self, data):
        text = re.sub(r'\s+', ' ', data).strip()
        if text:
            for capture in self.captures:
                capture['text'].append(text)

    def handle_endtag(self, tag):
        index = next((i for i in range(len(self.captures) - 1, -1, -1) if self.captures[i]['tag'] == tag), None)
        if index is None:
            return
        capture = self.captures.pop(index)
        text = re.sub(r'\s+', ' ', html.unescape(' '.join(capture['text']))).strip()[:140]
        if not text:
            return
        target = {'h1': self.headings, 'h2': self.headings, 'h3': self.headings, 'h4': self.headings,
                  'legend': self.headings, 'label': self.labels, 'button': self.actions, 'th': self.table_headers}.get(tag)
        if target is not None and text not in target and len(target) < 18:
            target.append(text)


def extract_page_example(item: dict) -> dict:
    """Summarize a real source page as a safe, compact structural reference."""
    source = str(item.get('content') or '')[:MAX_CONTEXT_FILE_BYTES]
    parser = _TemplateStructureParser()
    try:
        parser.feed(source)
    except Exception:
        pass
    includes = re.findall(r"(?:load->view\s*\(|(?:include|require)(?:_once)?\s*\(?\s*|@include\s*\()['\"]([^'\"]{1,180})", source, re.I)
    unique_classes = sorted(parser.classes.items(), key=lambda pair: (-pair[1], pair[0]))[:24]
    headings = parser.headings
    return {
        'path': str(item.get('path') or ''), 'page_type': 'form' if parser.form_count or parser.fields else 'data-list' if parser.table_headers else 'content-page',
        'form_count': parser.form_count, 'control_count': len(parser.fields),
        'headings': headings[:12], 'field_labels': parser.labels[:18], 'fields': parser.fields[:24],
        'actions': parser.actions[:12], 'table_headers': parser.table_headers[:16],
        'layout_includes': list(dict.fromkeys(includes))[:8],
        'css_classes': [name for name, _ in unique_classes],
    }


def _page_example_score(item: dict) -> int:
    content = str(item.get('content') or '')
    return (8 * len(re.findall(r'<form\b', content, re.I)) +
            2 * len(re.findall(r'<(?:input|select|textarea)\b', content, re.I)) +
            2 * len(re.findall(r'<(?:h1|h2|legend)\b', content, re.I)) +
            len(re.findall(r'<(?:table|button)\b', content, re.I)))


def select_project_context_files(profile: dict, *, screen: dict | None = None,
                                 max_files: int = 18, max_chars: int = 48_000) -> list[dict]:
    """Select a balanced, route-relevant project sample without letting layouts crowd out styles."""
    role_limits = {'framework manifest': 1, 'routing convention': 2, 'shared layout': 3,
                   'style/design system': 5, 'screen/component example': 6,
                   'project documentation': 1}
    role_order = {'framework manifest': 0, 'routing convention': 1, 'shared layout': 2,
                  'style/design system': 3, 'screen/component example': 4,
                  'project documentation': 5}
    brief = ' '.join(str((screen or {}).get(key) or '') for key in ('title', 'route', 'path'))
    terms = {word.lower() for word in re.findall(r'[A-Za-z0-9]{3,}', brief)}
    core_style = re.compile(r'(?:^|/)[^/]*(?:variables?|tokens?|theme|custom|common|global|main|style|responsive|app)[^/]*\.(?:css|scss|sass)$', re.I)
    candidates = [item for item in profile.get('key_files', [])
                  if isinstance(item, dict) and item.get('role') in role_limits and item.get('content')
                  and not re.search(r'(?i)(?:^|/)(?:third_party|third-party|vendor|plugins?)(?:/|$)|/reports/ajax/pdf/|(?:_old|_backup|_copy|_\d{1,2}[_-](?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec))(?:\.|$)', str(item.get('path') or ''))]
    has_core_styles = any(item.get('role') == 'style/design system' and core_style.search(str(item.get('path') or ''))
                           for item in candidates)
    if has_core_styles:
        candidates = [item for item in candidates if item.get('role') != 'style/design system'
                      or core_style.search(str(item.get('path') or ''))
                      or bool(terms & {word.lower() for word in re.findall(r'[A-Za-z0-9]{3,}', str(item.get('path') or ''))})]

    def rank(item):
        path = str(item.get('path') or '').lower()
        path_terms = {word.lower() for word in re.findall(r'[A-Za-z0-9]{3,}', path)}
        relevance = len(terms & path_terms)
        role = item.get('role')
        specific = 0
        if role == 'style/design system':
            specific = 0 if core_style.search(path) else 1
        elif role == 'shared layout':
            specific = 0 if re.search(r'(?:layout|shell|header|footer|navbar|navigation)\.(?:php|blade\.php|html?|tsx?|jsx?|vue)$', path) else 1
        example_score = -_page_example_score(item) if role == 'screen/component example' else 0
        return (-relevance, role_order[role], specific, example_score, len(path), path)

    selected = []
    role_counts = {role: 0 for role in role_limits}
    used_chars = 0
    for item in sorted(candidates, key=rank):
        role = item['role']
        if role_counts[role] >= role_limits[role] or len(selected) >= max_files or used_chars >= max_chars:
            continue
        content = str(item.get('content') or '')[:min(8_000, max_chars - used_chars)]
        if not content:
            continue
        selected.append({'path': item.get('path'), 'role': role, 'content': content})
        role_counts[role] += 1
        used_chars += len(content)
    return selected


def _detect(paths: list[str], texts: dict[str, str]) -> tuple[str, list[dict]]:
    lower_paths = {p.lower() for p in paths}
    found: list[dict] = []
    def add(key: str, evidence: str):
        if key not in {x['id'] for x in found}:
            found.append({'id': key, 'name': FRAMEWORK_LABELS[key], 'evidence': evidence})
    package = next((v for p, v in texts.items() if PurePosixPath(p).name.lower() == 'package.json'), '')
    composer = next((v for p, v in texts.items() if PurePosixPath(p).name.lower() == 'composer.json'), '')
    package_data = {}
    composer_data = {}
    try: package_data = json.loads(package)
    except (ValueError, TypeError): pass
    try: composer_data = json.loads(composer)
    except (ValueError, TypeError): pass
    if not isinstance(package_data, dict): package_data = {}
    if not isinstance(composer_data, dict): composer_data = {}
    dependencies = package_data.get('dependencies', {})
    dev_dependencies = package_data.get('devDependencies', {})
    if not isinstance(dependencies, dict): dependencies = {}
    if not isinstance(dev_dependencies, dict): dev_dependencies = {}
    dependencies = {**dependencies, **dev_dependencies}
    php_dependencies = composer_data.get('require', {})
    if not isinstance(php_dependencies, dict): php_dependencies = {}
    if 'laravel/framework' in php_dependencies or 'artisan' in lower_paths:
        add('LARAVEL', 'Laravel dependency or artisan entry point')
    if any('codeigniter/framework' in str(key) for key in php_dependencies) or any(p.endswith('/system/core/codeigniter.php') for p in lower_paths):
        add('CODEIGNITER_3', 'CodeIgniter framework dependency or system/core marker')
    if 'codeigniter4/framework' in php_dependencies or 'app/config/routes.php' in lower_paths:
        add('CODEIGNITER_4', 'CodeIgniter 4 dependency or app/Config/Routes.php')
    if '@angular/core' in dependencies or 'angular.json' in lower_paths:
        add('ANGULAR', 'Angular dependency or angular.json')
    if 'next' in dependencies or 'next.config.js' in lower_paths or 'next.config.ts' in lower_paths:
        add('NEXTJS', 'Next.js dependency or configuration')
    if 'react' in dependencies:
        add('REACT', 'React dependency in package.json')
    if 'vue' in dependencies or 'vue.config.js' in lower_paths:
        add('VUE', 'Vue dependency or configuration')
    if 'manage.py' in lower_paths or any('django' in text.lower() for p, text in texts.items() if PurePosixPath(p).name.lower() in {'requirements.txt', 'pyproject.toml'}):
        add('DJANGO', 'Django manage.py entry point or dependency')
    if any('flask' in text.lower() for p,text in texts.items() if PurePosixPath(p).name.lower() in {'requirements.txt', 'pyproject.toml'}):
        add('FLASK', 'Flask dependency manifest')
    java_manifest = next((v.lower() for p, v in texts.items() if PurePosixPath(p).name.lower() in {'pom.xml', 'build.gradle', 'build.gradle.kts'}), '')
    if 'spring-boot' in java_manifest:
        add('SPRING_BOOT', 'Java build manifest')
    if any(p.endswith('.csproj') for p in lower_paths):
        add('ASP_NET', '.NET project file')
    priority = ['NEXTJS', 'ANGULAR', 'LARAVEL', 'CODEIGNITER_4', 'CODEIGNITER_3', 'DJANGO', 'FLASK', 'SPRING_BOOT', 'ASP_NET', 'VUE', 'REACT']
    primary = next((key for key in priority if key in {item['id'] for item in found}), 'OTHER')
    return primary, found


def inspect_archive(project_id: str, archive_path: Path, workspace: Path, selected_framework: str = 'AUTO') -> dict:
    """Validate ZIP boundaries and build a small, secret-scrubbed code context."""
    if selected_framework not in FRAMEWORK_LABELS:
        raise ValueError('Select a supported framework or use Auto-detect')
    if not archive_path.is_file() or archive_path.stat().st_size > MAX_ARCHIVE_BYTES:
        raise ValueError('Project ZIP is missing or exceeds the 200 MB upload limit')
    try:
        archive = zipfile.ZipFile(archive_path)
    except (zipfile.BadZipFile, OSError) as error:
        raise ValueError('Uploaded file is not a valid ZIP archive') from error
    paths: list[str] = []
    context_files: list[dict] = []
    all_text: dict[str, str] = {}
    assets: list[dict] = []
    total_size = 0
    seen: set[str] = set()
    symlink_count = 0
    candidate_counts = {role: 0 for role in CANDIDATE_ROLE_LIMITS}
    try:
        infos = archive.infolist()
        if not infos or len(infos) > MAX_ENTRIES:
            raise ValueError('Project ZIP must contain between 1 and 20,000 entries')
        role_priority = {'framework manifest': 0, 'routing convention': 1, 'shared layout': 2,
                         'screen/component example': 3, 'style/design system': 4, 'project documentation': 5}
        def candidate_order(info):
            path = info.filename.replace('\\', '/')
            role = _role(path)
            lower = path.lower()
            is_core_style = bool(re.search(r'(?:variables?|tokens?|theme|custom|common|global|main|style|responsive|app)\.(?:css|scss|sass)$', lower))
            is_core_layout = bool(re.search(r'(?:layout|shell|header|footer|navbar|navigation)\.(?:php|blade\.php|html?|tsx?|jsx?|vue)$', lower))
            return (0 if info.is_dir() else 1, role_priority.get(role or '', 9),
                    0 if (is_core_style or is_core_layout) else 1, len(path), lower)
        infos = sorted(infos, key=candidate_order)
        for info in infos:
            if info.is_dir():
                continue
            name = _safe_name(info.filename)
            if name in seen:
                raise ValueError('Project ZIP contains duplicate file paths')
            seen.add(name)
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                symlink_count += 1
                continue  # Never follow or extract project symlinks.
            if info.flag_bits & 0x1:
                raise ValueError('Encrypted ZIP entries are not supported')
            total_size += info.file_size
            if total_size > MAX_EXPANDED_BYTES:
                raise ValueError('Project ZIP expands beyond the 500 MB inspection limit')
            paths.append(name)
            if _ignored(name):
                continue
            suffix = Path(name).suffix.lower()
            if suffix in {'.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.woff', '.woff2', '.ttf', '.otf'}:
                assets.append({'path': name, 'kind': 'font' if suffix in {'.woff', '.woff2', '.ttf', '.otf'} else 'image'})
            role = _role(name)
            if not role or len(all_text) >= MAX_CANDIDATE_FILES or candidate_counts.get(role, 0) >= CANDIDATE_ROLE_LIMITS.get(role, 0) or info.file_size > MAX_CONTEXT_FILE_BYTES or suffix in {'.lock', '.map', '.min.js', '.min.css'}:
                continue
            try:
                content = archive.read(info).decode('utf-8-sig')
            except (UnicodeDecodeError, OSError, RuntimeError):
                continue
            content = SECRET_ASSIGNMENT.sub(r'\1[redacted]', content)
            content = content[:MAX_CONTEXT_FILE_BYTES]
            all_text[name] = content
            candidate_counts[role] = candidate_counts.get(role, 0) + 1
        detected_id, detections = _detect(paths, all_text)
        framework_id = detected_id if selected_framework == 'AUTO' else selected_framework
        role_priority = {'framework manifest': 0, 'routing convention': 1, 'shared layout': 2,
                         'screen/component example': 3, 'style/design system': 4, 'project documentation': 5}
        preferred_by_role = {role: sorted((path for path in all_text if _role(path) == role), key=lambda path: (
            0 if role == 'screen/component example' and _page_example_score({'content': all_text[path]}) else 1,
            -_page_example_score({'content': all_text[path]}) if role == 'screen/component example' else 0,
            0 if role == 'style/design system' and re.search(r'(?:variables?|tokens?|theme|custom|common|global|main|style|responsive|app)\.(?:css|scss|sass)$', path.lower()) else 1,
            len(path), path.lower())) for role in role_priority}
        used_bytes = 0
        included_paths = set()
        for role in sorted(role_priority, key=role_priority.get):
            file_limit, role_budget = CONTEXT_ROLE_BUDGETS[role]
            role_bytes = 0
            for path in preferred_by_role[role][:file_limit]:
                remaining = min(MAX_CONTEXT_BYTES - used_bytes, role_budget - role_bytes)
                if remaining <= 0 or len(context_files) >= MAX_CONTEXT_FILES:
                    break
                content = all_text[path][:min(MAX_CONTEXT_FILE_BYTES, remaining)]
                if not content:
                    continue
                context_files.append({'path': path, 'role': role, 'content': content})
                included_paths.add(path)
                used_bytes += len(content)
                role_bytes += len(content)
        # Fill unused quota when a project has fewer examples for a category.
        if len(context_files) < MAX_CONTEXT_FILES and used_bytes < MAX_CONTEXT_BYTES:
            for role in sorted(role_priority, key=role_priority.get):
                for path in preferred_by_role[role]:
                    if path in included_paths or len(context_files) >= MAX_CONTEXT_FILES or used_bytes >= MAX_CONTEXT_BYTES:
                        continue
                    remaining = MAX_CONTEXT_BYTES - used_bytes
                    content = all_text[path][:min(MAX_CONTEXT_FILE_BYTES, remaining)]
                    if content:
                        context_files.append({'path': path, 'role': role, 'content': content})
                        included_paths.add(path)
                        used_bytes += len(content)
        page_examples = sorted((extract_page_example(item) for item in context_files
                                if item.get('role') == 'screen/component example'),
                               key=lambda item: (-int(item.get('control_count') or 0),
                                                 -int(item.get('form_count') or 0), item.get('path', '')))[:12]
    finally:
        archive.close()
    safe_paths = [p for p in paths if not _ignored(p)]
    color_counts: dict[str, int] = {}
    fonts: dict[str, int] = {}
    for path, content in all_text.items():
        if _role(path) != 'style/design system':
            continue
        lower_path = path.lower()
        if re.search(r'/(?:vendor|third_party|third-party|plugins?)/|(?:bootstrap|datatable|jquery|lightbox|fancybox|owl\.carousel|dropify|fontawesome)', lower_path):
            continue
        weight = 3 if re.search(r'(?:variables?|tokens?|theme|custom|common|global|main|style|responsive|app)\.(?:css|scss|sass)$', lower_path) else 1
        for raw in HEX_COLOR.findall(content):
            value = raw.upper()
            if len(value) == 4:
                value = '#' + ''.join(ch * 2 for ch in value[1:])
            color_counts[value] = color_counts.get(value, 0) + weight
        for raw in FONT_FAMILY.findall(content):
            # Keep the actual first family; CSS fallback lists and icon fonts are not brand fonts.
            family = raw.split(',', 1)[0].strip().strip('"\'')[:100]
            normalized = re.sub(r'[^a-z0-9 -]', '', family.casefold()).strip()
            if family and normalized not in GENERIC_FONTS and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}', family):
                fonts[family] = fonts.get(family, 0) + weight
    colors = []
    for value, count in sorted(color_counts.items(), key=lambda item: (-item[1], item[0])):
        channels = tuple(int(value[index:index + 2], 16) / 255 for index in (1, 3, 5))
        _, lightness, saturation = colorsys.rgb_to_hls(*channels)
        colors.append({'value': value, 'samples': count, 'likely_brand': saturation >= .22 and .16 <= lightness <= .78})
    design_profile = {'colors': colors[:24], 'font_families': [name for name, _ in sorted(fonts.items(), key=lambda item: (-item[1], item[0]))[:12]]}
    profile = {
        'status': 'READY', 'framework': framework_id, 'framework_name': FRAMEWORK_LABELS.get(framework_id, selected_framework),
        'selected_framework': selected_framework, 'detected_framework': detected_id, 'detections': detections,
        'file_count': len(paths), 'context_file_count': len(context_files),
        'page_template_count': sum(1 for path in safe_paths if _role(path) == 'screen/component example'),
        'page_example_count': len(page_examples),
        'form_example_count': sum(1 for item in page_examples if item.get('page_type') == 'form'),
        'archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        'tree': safe_paths[:600], 'key_files': context_files, 'page_examples': page_examples,
        'assets': assets[:250], 'design_profile': design_profile,
        'excluded_paths': {'directories': sorted(SKIP_DIRS), 'sensitive_file_types': ['.env', '.pem', '.key', '.p12', '.pfx', '.sql', '.db', '.sqlite', '.csv', '.xls', '.xlsx', '.jsonl', '.log', '.bak', '.dump'],
                           'secrets': 'Excluded from model context and generated patch.', 'symlinks_skipped': symlink_count},
        'inspection_policy': 'Read-only static inspection. Project scripts, package managers, and binaries were not run.'
    }
    return profile


def upload_path(project_id: str, workspace: Path) -> Path:
    return workspace.resolve() / 'codebases' / str(project_id) / 'source.zip'


def save_archive(project_id: str, upload, workspace: Path) -> Path:
    target = upload_path(project_id, workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.zip.part')
    total = 0
    try:
        with temporary.open('wb') as output:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ARCHIVE_BYTES:
                    raise ValueError('Project ZIP exceeds the 200 MB upload limit')
                output.write(chunk)
        if total == 0:
            raise ValueError('Project ZIP is empty')
        return temporary
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def validate_additions(result: dict, profile: dict) -> dict:
    if not isinstance(result, dict) or not isinstance(result.get('files'), list) or not result['files']:
        raise ValueError('Return at least one new frontend module file')
    existing = set(profile.get('tree', []))
    allowed_suffixes = {'.html', '.htm', '.css', '.scss', '.sass', '.tsx', '.ts', '.jsx', '.js', '.vue', '.php', '.blade.php', '.cshtml', '.razor'}
    seen: set[str] = set()
    clean_files = []
    for item in result['files']:
        if not isinstance(item, dict):
            raise ValueError('Each generated module must include a path and content')
        path = _safe_name(str(item.get('path') or ''))
        lower = path.lower()
        if path in existing or path in seen:
            raise ValueError('Generated module would overwrite an existing or duplicate project path: ' + path)
        if not any(lower.endswith(suffix) for suffix in allowed_suffixes):
            raise ValueError('Generated module path is not a supported frontend source file: ' + path)
        parts = {part.lower() for part in PurePosixPath(path).parts[:-1]}
        ui_directories = {'views', 'view', 'components', 'component', 'pages', 'page', 'screens', 'screen', 'templates', 'template'}
        if lower.endswith(('.php', '.blade.php', '.cshtml', '.razor')) and not (parts & {'views', 'view', 'templates', 'template', 'pages'}):
            raise ValueError('PHP additions must be placed inside the framework project’s existing view/template directory')
        if lower.endswith(('.tsx', '.jsx', '.vue')) and not (parts & ui_directories):
            raise ValueError('Component files must be placed inside the framework project’s view, page, screen, or component directory')
        if re.search(r'(^|/)(?:controllers?|models?|migrations?|database|middleware|secrets?|services?|routes?|config)(?:/|\.|$)', lower):
            raise ValueError('Generated additions may contain UI modules only, not backend or secret files')
        if _ignored(path) or any(part.lower() in SKIP_DIRS for part in PurePosixPath(path).parts):
            raise ValueError('Generated UI modules cannot target secret, dependency, or build directories')
        content = item.get('content')
        if not isinstance(content, str) or not content.strip() or len(content.encode('utf-8')) > 150_000:
            raise ValueError('Generated module content must be non-empty and at most 150 KB per file')
        seen.add(path)
        clean_files.append({'path': path, 'content': content, 'purpose': str(item.get('purpose') or '')[:300]})
    return {'files': clean_files, 'summary': str(result.get('summary') or '')[:1000],
            'route_registration': str(result.get('route_registration') or '')[:5000],
            'limitations': str(result.get('limitations') or '')[:2000]}


def build_patch_readme(profile: dict, report: dict) -> str:
    rows = '\n'.join(f"- `{item['path']}` — {item.get('purpose') or 'new UI module'}" for item in report.get('files', []))
    return (f"# UI change set for {profile.get('framework_name', 'the existing project')}\n\n"
            "This archive contains additive frontend UI modules generated from the supplied SRS/change request and static project inspection. "
            "It does not contain the original project, dependencies, secrets, or backend services. Review the files before merging.\n\n"
            "## New modules\n\n" + rows + "\n\n## Route integration notes\n\n" +
            (report.get('route_registration') or 'No route registration note was returned. Add the new view through the existing project router using its established conventions.') +
            "\n\n## Summary\n\n" + (report.get('summary') or '') +
            "\n\n## Validation boundary\n\nThe UI generator did not execute the uploaded codebase or install dependencies. Build and route behavior must be checked in the project’s normal development environment.\n")
