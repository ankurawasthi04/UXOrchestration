"""Build generated UIs without executing generated build scripts."""
import json
import mimetypes
import re
import shutil
import subprocess
from pathlib import Path
from html.parser import HTMLParser

from app.settings import settings

RUNTIME_EXTENSIONS={'.html','.css','.js','.mjs','.svg','.png','.jpg','.jpeg','.webp','.gif','.ico','.avif','.woff','.woff2','.ttf','.otf','.mp4','.webm','.mp3','.wav','.pdf'}

def copy_runtime(source,output):
    """Keep requirement text, reports and internal JSON out of the web root."""
    for file in source.rglob('*'):
        if not file.is_file() or file.is_symlink():continue
        relative=file.relative_to(source)
        if any(part.startswith('.') or part in {'node_modules','reports','checkpoints'} for part in relative.parts):continue
        if file.suffix.lower() not in RUNTIME_EXTENSIONS and relative.as_posix()!='mock-data.json':continue
        if file.suffix.lower()=='.pdf' and relative.parts[0]!='assets':continue
        target=output/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(file,target)


class PageChecks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.missing_alt = 0
        self.references = []
        self.template_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        # HTML template contents are inert until client code clones and binds
        # them. A binding such as {{artworkUrl}} is not a static file path.
        if tag == 'template':
            self.template_depth += 1
            return
        if self.template_depth:
            return
        self.tags.append(tag)
        if tag == 'img' and 'alt' not in attrs:
            self.missing_alt += 1
        for name in ('src', 'href'):
            if attrs.get(name):
                reference = attrs[name]
                # Generated pages may keep an explicit runtime binding in an
                # attribute (for example, src="{{artworkUrl}}") and assign it
                # from mock state in JavaScript. It is not a local file path.
                if not re.search(r'\{\{\s*[^{}]+\s*\}\}', reference):
                    self.references.append(reference)

    def handle_endtag(self, tag):
        if tag == 'template' and self.template_depth:
            self.template_depth -= 1


def build_preview(source: Path, run_id: str, technology: str, mode: str, partial: bool = False) -> dict:
    if not re.fullmatch(r'[A-Za-z0-9-]{1,150}',run_id):raise ValueError('Unsafe preview identifier')
    root=Path(settings.preview_root).resolve();output=root/run_id
    if output.is_symlink():raise ValueError('Unsafe preview directory')
    if output.exists():shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)
    errors = []
    findings = []
    if technology == 'REACT':
        index = source / 'index.html'
        if not index.is_file():
            raise ValueError('React output needs index.html and a local module entry')
        markup = index.read_text()
        entry_match = next((re.search(r'src=["\']([^"\']+)["\']', tag) for tag in re.findall(r'<script\b[^>]*>', markup, re.I) if re.search(r'type=["\']module["\']',tag,re.I) and re.search(r'src=',tag)),None)
        entry = (source / (entry_match[1].lstrip('/') if entry_match else 'src/main.jsx')).resolve()
        if source.resolve() not in entry.parents or not entry.is_file():
            raise ValueError('React module entry is missing or unsafe')
        result = subprocess.run(['node', '/opt/ui-build/build-ui.cjs', str(source), str(entry), str(output / 'app.js')], capture_output=True, text=True, timeout=90, env={'PATH':'/usr/local/bin:/usr/bin:/bin'})
        if result.returncode:
            raise ValueError('React compilation failed: ' + result.stderr[-3000:])
        if not re.search(r'id=["\']root["\']', markup):
            raise ValueError('React index.html needs a root mount element')
        markup = re.sub(r'<script\b[^>]*>.*?</script>', '', markup, flags=re.S|re.I)
        markup = re.sub(r'<link\b[^>]*href=["\']/[^"\']*["\'][^>]*>', '', markup)
        stylesheet = '<link rel="stylesheet" href="app.css">' if (output / 'app.css').is_file() else ''
        markup = markup.replace('</head>', stylesheet + '</head>').replace('</body>', '<script type="module" src="app.js"></script></body>')
        (output / 'index.html').write_text(markup)
        for stylesheet_file in source.glob('*.css'):
            shutil.copyfile(stylesheet_file, output / stylesheet_file.name)
        # Public assets are served at the same paths used by generated source.
        public = source / 'public'
        if public.is_dir():
            copy_runtime(public,output)
        assets = source / 'assets'
        if assets.is_dir():
            copy_runtime(assets,output/'assets')
        manifest_path = source / 'pages.json'
        if not manifest_path.is_file():
            raise ValueError('React output must provide pages.json with every route')
        pages = [page for page in json.loads(manifest_path.read_text()).get('pages', [])
                 if page.get('generated', True)]
        if not pages or len(pages) > 500:
            raise ValueError('Provide between 1 and 500 preview routes in pages.json')
        for page in pages:
            route = page.get('route', '/')
            if not isinstance(route, str) or not route.startswith('/') or any(c in route for c in ('\\','?','#','<','>')):
                raise ValueError('Invalid preview route')
            page['preview_path'] = 'index.html#' + route
    else:
        copy_runtime(source,output)
        pages = []
        manifest_file = source / 'pages.json'
        page_metadata = {p.get('path'): p for p in json.loads(manifest_file.read_text()).get('pages', [])} if manifest_file.is_file() else {}
        html_files = sorted(source.rglob('*.html'), key=lambda p: (p.name != 'index.html', str(p)))
        if manifest_file.is_file():
            html_files = [file for file in html_files
                          if page_metadata.get(file.relative_to(source).as_posix(), {}).get('generated', True)]
        for file in html_files:
            markup = file.read_text()
            title_match = re.search(r'<title>(.*?)</title>', markup, re.I|re.S)
            relative = file.relative_to(source).as_posix()
            title = page_metadata.get(relative,{}).get('title') or (title_match[1] if title_match else relative)
            pages.append({'title': title, 'path': relative, 'route': page_metadata.get(relative,{}).get('route',relative), 'preview_path': relative})
            # Keep browser tab/document titles aligned with the same route metadata
            # shown in the preview selector and accessibility tree.
            target = output / relative
            rendered = target.read_text()
            if re.search(r'<title\b[^>]*>.*?</title\s*>', rendered, re.I|re.S):
                rendered = re.sub(r'<title\b[^>]*>.*?</title\s*>', '<title>'+html_escape(title)+'</title>', rendered, count=1, flags=re.I|re.S)
            elif re.search(r'</head\s*>', rendered, re.I):
                rendered = re.sub(r'</head\s*>', '<title>'+html_escape(title)+'</title></head>', rendered, count=1, flags=re.I)
            else:
                rendered = '<!doctype html><html><head><title>'+html_escape(title)+'</title></head>'+rendered+'</html>'
            target.write_text(rendered)
        if not pages:
            raise ValueError('HTML output contains no pages')
    for file in output.rglob('*.html'):
        parser = PageChecks()
        parser.feed(file.read_text())
        relative = file.relative_to(output).as_posix()
        if parser.missing_alt:
            findings.append({'page':relative,'check':'image-alt','status':'FAIL','count':parser.missing_alt})
        if technology == 'HTML':
            for tag in ('main','nav'):
                if tag not in parser.tags:
                    findings.append({'page':relative,'check':tag+'-landmark','status':'FAIL'})
            if mode == 'DBIM':
                for tag in ('header','footer'):
                    findings.append({'page':relative,'check':tag+'-presence','status':'PASS' if tag in parser.tags else 'FAIL','verification':'structural heuristic; not full standard conformity'})
        for reference in parser.references:
            if reference.startswith(('#','http:','https:','data:','mailto:','tel:')):
                continue
            target = (file.parent / reference.split('#')[0].split('?')[0]).resolve()
            if reference.startswith('/'):
                target = (output / reference.lstrip('/').split('#')[0]).resolve()
            if not target.is_file() and not (partial and target.suffix.lower()=='.html'):
                errors.append(relative + ': missing local resource ' + reference)
    if errors:
        raise ValueError('; '.join(errors[:10]))
    return {'passed':True,'technology':technology,'pages':pages,'findings':findings,'browser_validation':'pending','standards_validation':'manual review required' if mode=='DBIM' else 'automated structural checks only'}


def html_escape(value):
    """Escape route metadata before inserting it into an HTML title element."""
    return (str(value).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
            .replace('"','&quot;').replace("'",'&#x27;'))
