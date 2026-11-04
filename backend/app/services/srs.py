"""Source-preserving SRS extraction and bounded analysis chunks."""
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

CHUNK_CHARS = 12000


def split_source(text: str, max_chars: int = CHUNK_CHARS) -> list[dict]:
    if max_chars < 1: raise ValueError("Source chunk size must be positive")
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundary = text.rfind('\n', start + max_chars // 2, end)
            if boundary >= 0:
                end = boundary + 1
        chunks.append({'id':len(chunks)+1, 'start':start, 'end':end, 'text':text[start:end]})
        start = end
    return chunks


def ocr_page(content: bytes, number: int) -> str:
    if not shutil.which('pdftoppm') or not shutil.which('tesseract'):
        raise RuntimeError('Local OCR tools unavailable')
    with tempfile.TemporaryDirectory(prefix='srs-ocr-') as folder:
        source = Path(folder) / 'source.pdf'
        source.write_bytes(content)
        target = Path(folder) / 'page'
        subprocess.run(['pdftoppm','-f',str(number),'-l',str(number),'-r','180','-singlefile','-png',str(source),str(target)],check=True,capture_output=True,timeout=90)
        result = subprocess.run(['tesseract',str(target)+'.png','stdout','-l','eng+hin'],check=True,capture_output=True,timeout=90)
        return result.stdout.decode('utf-8').strip()


def extract_srs(content: bytes, suffix: str) -> dict:
    sections = []
    layouts = []
    warnings = []
    if suffix == '.pdf':
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        if reader.is_encrypted:
            raise ValueError('Encrypted PDFs must be unlocked before upload')
        for number, page in enumerate(reader.pages, 1):
            text = (page.extract_text() or '').strip()
            method = 'selectable-text'
            try:layouts.append('[PDF page '+str(number)+']\n'+(page.extract_text(extraction_mode='layout') or ''))
            except Exception:warnings.append(f'Page {number}: column-preserving extraction unavailable; verify table columns.')
            try:
                def image_resources(resources, depth=0):
                    if depth > 8: return False
                    resources = resources.get_object() if resources else {}
                    objects = resources.get('/XObject', {}).get_object() if resources.get('/XObject') else {}
                    return any(obj.get_object().get('/Subtype') == '/Image' or image_resources(obj.get_object().get('/Resources'), depth+1) for obj in objects.values())
                has_images = image_resources(page.get('/Resources'))
            except Exception:
                has_images = False
            if not text or has_images:
                try:
                    recovered = ocr_page(content, number)
                    if recovered:
                        had_selectable_text = bool(text)
                        text = text + '\n[OCR page text; verify reading order]\n' + recovered if text and recovered != text else recovered
                        method = 'selectable-text + local-OCR' if had_selectable_text else 'local-OCR'
                        warnings.append(f'Page {number}: OCR used; verify recognition and reading order.')
                except (RuntimeError, subprocess.SubprocessError):
                    warnings.append(f'Page {number}: OCR unavailable or failed; selectable text retained, page needs review.')
            if not text:
                warnings.append(f'Page {number}: no text recovered; blank or unreadable page needs review.')
            elif has_images and 'OCR' not in method:
                warnings.append(f'Page {number}: images/diagrams may contain information absent from selectable text.')
            sections.append({'source':f'PDF page {number}', 'method':method, 'text':text})
    elif suffix == '.docx':
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        document = Document(io.BytesIO(content))
        def blocks(parent, element=None):
            values=[]
            for child in (element if element is not None else parent._element).iterchildren():
                if child.tag.endswith('}p'):
                    values.append(Paragraph(child,parent).text)
                elif child.tag.endswith('}tbl'):
                    for row in Table(child,parent).rows:
                        cells=[]; seen=set()
                        for cell in row.cells:
                            if cell._tc in seen: continue
                            seen.add(cell._tc)
                            cells.append(' / '.join(blocks(cell)))
                        values.append(' | '.join(cells))
                elif child.tag.endswith('}body'):
                    values.extend(blocks(parent, child))
            return [v for v in values if v.strip()]
        sections.append({'source':'DOCX body (paragraphs and tables in order)','method':'document-xml','text':'\n'.join(blocks(document))})
        seen=set()
        for section in document.sections:
            for kind in ('header','first_page_header','even_page_header','footer','first_page_footer','even_page_footer'):
                part=getattr(section,kind)
                key=part.part.partname
                if key in seen: continue
                seen.add(key)
                value='\n'.join(blocks(part))
                if value: sections.append({'source':'DOCX '+kind,'method':'document-xml','text':value})
        from zipfile import ZipFile
        from xml.etree import ElementTree as ET
        ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        with ZipFile(io.BytesIO(content)) as archive:
            for name in archive.namelist():
                if name in ('word/footnotes.xml','word/endnotes.xml','word/document.xml'):
                    root=ET.fromstring(archive.read(name))
                    nodes=root.findall('.//w:txbxContent',ns) if name.endswith('document.xml') else [root]
                    for node in nodes:
                        value=' '.join(t.text or '' for t in node.findall('.//w:t',ns))
                        if value.strip(): sections.append({'source':name,'method':'document-xml','text':value})
            if any(name.startswith('word/media/') for name in archive.namelist()):
                warnings.append('DOCX contains images/diagrams; their visual meaning requires review.')
    elif suffix in {'.txt','.md','.csv','.json','.yaml','.yml'}:
        sections.append({'source':'Text document','method':'UTF-8','text':content.decode('utf-8-sig')})
    else:
        raise ValueError('Use a PDF, DOCX, or text-based SRS file')
    text='\n\n'.join('['+section['source']+']\n'+section['text'] for section in sections)
    if not any(section['text'].strip() for section in sections):
        raise ValueError('No text recovered. Upload a readable document or review its OCR quality.')
    return {'text':text,'layout_text':'\n\n'.join(layouts),'report':{'characters':len(text),'sections':[{k:v for k,v in s.items() if k!='text'} | {'characters':len(s['text'])} for s in sections],
            'warnings':warnings,'chunk_count':len(split_source(text)),'truncated':False,
            'coverage_status':'Extracted text preserved; semantic coverage requires review'}}
