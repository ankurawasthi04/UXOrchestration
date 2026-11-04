import io
import json
from types import SimpleNamespace

import pytest
from docx import Document
from pypdf import PdfWriter
from app.services.srs import extract_srs, split_source
from app.services import llm

@pytest.fixture(autouse=True)
def isolated_provider_transport(monkeypatch):
    from contextlib import nullcontext
    from app.services.provider_throttle import ProviderGate
    monkeypatch.setattr(ProviderGate,'slot',lambda self,timeout:nullcontext())


def test_long_source_preserves_tail_and_contiguous_chunks():
    text='Requirement line\n' * 7000 + 'LAST REQUIREMENT AFTER OLD LIMIT'
    result=extract_srs(text.encode(),'.txt')
    chunks=split_source(result['text'])
    assert ''.join(c['text'] for c in chunks)==result['text']
    assert chunks[-1]['text'].endswith('LAST REQUIREMENT AFTER OLD LIMIT')
    assert result['report']['truncated'] is False
    assert len(chunks)>1
    assert all(a['end']==b['start'] for a,b in zip(chunks,chunks[1:]))


def test_docx_tables_nested_tables_and_headers_are_preserved_in_order():
    document=Document(); document.add_paragraph('Before table')
    table=document.add_table(rows=1,cols=2)
    table.cell(0,0).text='FR-001: citizen can track application'
    table.cell(0,1).text='Status and failure states'
    nested=table.cell(0,1).add_table(rows=1,cols=1)
    nested.cell(0,0).text='Nested validation requirement'
    document.add_paragraph('After table')
    document.sections[0].header.paragraphs[0].text='Department identity'
    stream=io.BytesIO(); document.save(stream)
    text=extract_srs(stream.getvalue(),'.docx')['text']
    assert text.index('Before table') < text.index('FR-001') < text.index('After table')
    assert 'Nested validation requirement' in text
    assert 'Department identity' in text


def test_pdf_ocr_failure_is_reported_per_page(monkeypatch):
    writer=PdfWriter(); writer.add_blank_page(100,100); writer.add_blank_page(100,100)
    stream=io.BytesIO();writer.write(stream)
    from app.services import srs
    calls=[]
    def ocr(content,number):
        calls.append(number)
        if number==1: return 'Recovered scanned requirement'
        raise RuntimeError('Unavailable')
    monkeypatch.setattr(srs,'ocr_page',ocr)
    result=extract_srs(stream.getvalue(),'.pdf')
    assert calls==[1,2]
    assert 'Recovered scanned requirement' in result['text']
    assert any('Page 2' in warning for warning in result['report']['warnings'])


def test_chunk_analysis_processes_tail_without_collapsing_drafts(monkeypatch):
    seen=[]
    def provider(configuration,messages,*args,**kwargs):
        source=json.loads(messages[1]['content'])['srs_text'];seen.append(source)
        return json.dumps({'functional_requirements':['FR-001: '+('Tail requirement' if 'THE END' in source else 'Earlier requirement')]}),{}
    monkeypatch.setattr(llm,'_provider_request',provider)
    source='x'*81000+'THE END'
    result=llm.analyze_srs_with_llm(source,'Existing requirement',SimpleNamespace())
    assert ''.join(seen)==source
    assert 'Tail requirement' in result and 'Existing requirement' in result
    assert 'FR-C001-001' in result


def test_truncated_srs_unit_is_split_and_all_recovered_units_are_kept(monkeypatch):
    successful_sources=[]
    def provider(configuration,messages,*args,**kwargs):
        source=json.loads(messages[1]['content'])['srs_text']
        if len(source)>5000:
            raise ValueError('Provider output was truncated after automatic retries')
        successful_sources.append(source)
        return json.dumps({'functional_requirements':['FR-001: requirement retained']}),{}
    monkeypatch.setattr(llm,'_provider_request',provider)
    source='A'*5000+'\n'+'B'*5000

    result=llm.analyze_srs_with_llm(source,'Existing notes',SimpleNamespace())

    assert ''.join(successful_sources)==source
    assert len(successful_sources)>=2
    assert 'Existing notes' in result
    assert all(f'FR-C{index:03d}-001' in result for index in range(1,len(successful_sources)+1))


def test_srs_analysis_resume_skips_completed_source_chunks(monkeypatch,tmp_path):
    calls={'A':0,'B':0,'C':0}
    fail_once={'B':True}
    def provider(configuration,messages,*args,**kwargs):
        source=json.loads(messages[1]['content'])['srs_text']
        label=source[0]
        calls[label]+=1
        if label=='B' and fail_once['B']:
            fail_once['B']=False
            raise RuntimeError('Unable to connect to LLM provider')
        return json.dumps({'functional_requirements':[f'FR-001: {label} requirement']}),{}
    monkeypatch.setattr(llm,'_provider_request',provider)
    source='A'*12000+'B'*12000+'C'*2000
    checkpoint=tmp_path/'analysis-checkpoint.json'
    progress=tmp_path/'analysis-progress.json'
    config=SimpleNamespace(provider='novita',api_base_url='https://provider.invalid',model='test')

    with pytest.raises(RuntimeError,match='Unable to connect'):
        llm.analyze_srs_with_llm(source,'',config,checkpoint_path=checkpoint)
    saved=json.loads(progress.read_text())
    assert saved['status']=='failed'
    assert saved['completed_chunks']==1
    assert calls=={'A':1,'B':1,'C':0}

    result=llm.analyze_srs_with_llm(source,'',config,checkpoint_path=checkpoint)

    assert calls=={'A':1,'B':2,'C':1}
    assert all(f'{label} requirement' in result for label in 'ABC')
    saved=json.loads(progress.read_text())
    assert saved['status']=='completed'
    assert saved['completed_chunks']==3


def test_extraction_is_available_without_llm_and_archived(monkeypatch,tmp_path):
    from app import main
    from starlette.datastructures import UploadFile
    monkeypatch.setattr(main.settings,'workspace_root',str(tmp_path))
    result=main.extract_srs_upload(UploadFile(file=io.BytesIO(b'Complete source'),filename='requirements.txt'))
    archive=tmp_path/'srs-analysis'/result['analysis_id']
    assert (archive/'extracted-text.txt').read_text()==result['extracted_text']
    assert 'Complete source' in result['extracted_text']


def test_saved_extraction_endpoint_restores_draft_when_available(monkeypatch,tmp_path):
    import uuid
    from app import main
    monkeypatch.setattr(main.settings,'workspace_root',str(tmp_path))
    analysis_id=uuid.uuid4()
    archive=tmp_path/'srs-analysis'/str(analysis_id)
    archive.mkdir(parents=True)
    (archive/'extracted-text.txt').write_text('Preserved SRS source',encoding='utf-8')
    (archive/'extraction-report.json').write_text(json.dumps({'characters':20,'chunk_count':1}),encoding='utf-8')
    (archive/'requirements.md').write_text('# Requirements draft\nRecovered content',encoding='utf-8')

    result=main.get_srs_extraction(analysis_id)

    assert result['requirements']=='# Requirements draft\nRecovered content'
    assert result['extracted_text']=='Preserved SRS source'


def test_srs_progress_endpoint_returns_only_progress_metadata(monkeypatch,tmp_path):
    import uuid
    from app import main
    monkeypatch.setattr(main.settings,'workspace_root',str(tmp_path))
    analysis_id=uuid.uuid4()
    archive=tmp_path/'srs-analysis'/str(analysis_id)
    archive.mkdir(parents=True)
    (archive/'extracted-text.txt').write_text('Private source text',encoding='utf-8')
    (archive/'analysis-progress.json').write_text(json.dumps({'status':'running','total_chunks':4,
        'completed_chunks':2,'current_chunk':3,'message':'Saved section 2','error':None,'updated_at':'now',
        'completed_units':{'must_not_be_returned':'full draft'}}),encoding='utf-8')

    result=main.get_srs_analysis_progress(analysis_id)

    assert result['completed_chunks']==2
    assert result['current_chunk']==3
    assert 'completed_units' not in result
    assert 'Private source text' not in json.dumps(result)


def test_analysis_lock_rejects_duplicate_and_reclaims_dead_owner(tmp_path):
    import os
    from app.services.srs_analysis import AnalysisAlreadyRunning,analysis_lock
    import pytest
    archive=tmp_path/'analysis';archive.mkdir()
    with analysis_lock(archive):
        with pytest.raises(AnalysisAlreadyRunning):
            with analysis_lock(archive):pass
    (archive/'analysis.lock').write_text('99999999',encoding='ascii')
    with analysis_lock(archive):
        assert (archive/'analysis.lock').exists()
    assert not (archive/'analysis.lock').exists()


def test_provider_output_limit_never_returns_partial_analysis(monkeypatch):
    monkeypatch.setattr(llm,'decrypt_api_key',lambda value:'test-only-key')
    class Response:
        is_error=False
        def json(self): return {'choices':[{'finish_reason':'length','message':{'content':'{"functional_requirements":[]}'}}]}
    monkeypatch.setattr(llm.httpx,'post',lambda *args,**kwargs:Response())
    configuration=SimpleNamespace(provider='custom',api_key_encrypted='unused',api_base_url='https://provider.invalid',model='test')
    with pytest.raises(ValueError,match='truncated'):
        llm._provider_request(configuration,[],5000,True)


def test_real_local_ocr_recovers_scanned_page():
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    from pypdf.generic import DictionaryObject, NameObject, NumberObject, DecodedStreamObject
    if not shutil.which('pdftoppm') or not shutil.which('tesseract'):
        pytest.skip('Local OCR binaries not installed in this test image')
    vector=PdfWriter();page=vector.add_blank_page(600,200)
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):vector._add_object(font)})})
    commands=DecodedStreamObject();commands.set_data(b'BT /F1 24 Tf 30 100 Td (Citizen can track application status) Tj ET')
    page[NameObject('/Contents')]=vector._add_object(commands)
    with tempfile.TemporaryDirectory() as folder:
        source=Path(folder)/'source.pdf';vector.write(source)
        subprocess.run(['pdftoppm','-r','150','-singlefile',str(source),str(Path(folder)/'scan')],check=True,capture_output=True)
        raw=(Path(folder)/'scan.ppm').read_bytes(); magic, dimensions, maximum, pixels=raw.split(b'\n',3)
        width,height=map(int,dimensions.split())
        scanned=PdfWriter();page=scanned.add_blank_page(600,200)
        image=DecodedStreamObject();image.set_data(pixels)
        image.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Image'),NameObject('/Width'):NumberObject(width),NameObject('/Height'):NumberObject(height),NameObject('/ColorSpace'):NameObject('/DeviceRGB'),NameObject('/BitsPerComponent'):NumberObject(8)})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/XObject'):DictionaryObject({NameObject('/Scan'):scanned._add_object(image)})})
        stream=DecodedStreamObject();stream.set_data(b'q 600 0 0 200 0 0 cm /Scan Do Q');page[NameObject('/Contents')]=scanned._add_object(stream)
        buffer=io.BytesIO();scanned.write(buffer)
        result=extract_srs(buffer.getvalue(),'.pdf')
        assert 'Citizen can track application status' in result['text']
        assert result['report']['sections'][0]['method']=='local-OCR'


def test_provider_retries_only_connection_failures(monkeypatch):
    monkeypatch.setattr(llm,'decrypt_api_key',lambda value:'unused')
    monkeypatch.setattr(llm.time,'sleep',lambda value:None)
    calls=[]
    class Response:
        is_error=False
        def json(self): return {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
    def request(*args,**kwargs):
        calls.append(1)
        if len(calls)<3: raise llm.httpx.ConnectError('DNS unavailable')
        return Response()
    monkeypatch.setattr(llm.httpx,'post',request)
    configuration=SimpleNamespace(provider='custom',api_key_encrypted='unused',api_base_url='https://provider.invalid',model='test')
    assert llm._provider_request(configuration,[],5000,True)[0]=='{}'
    assert len(calls)==3
    calls.clear()
    def failed(*args,**kwargs): calls.append(1); raise llm.httpx.ConnectError('DNS unavailable')
    monkeypatch.setattr(llm.httpx,'post',failed)
    with pytest.raises(RuntimeError,match='provider.invalid after 3 attempts'):
        llm._provider_request(configuration,[],5000,True)
    assert len(calls)==3



def test_single_read_timeout_has_clear_message(monkeypatch):
    import httpx
    calls=[]
    monkeypatch.setattr(llm,'decrypt_api_key',lambda key:'test')
    def post(*args,**kwargs):
        calls.append(kwargs['timeout'].read)
        raise httpx.ReadTimeout('The read operation timed out')
    monkeypatch.setattr(llm.httpx,'post',post)
    config=SimpleNamespace(provider='custom',api_base_url='https://provider.example',api_key_encrypted='test',model='test')
    with pytest.raises(RuntimeError,match='within 180 seconds'):
        llm._provider_request_once(config,[{'role':'user','content':'test'}],100,json_output=True,read_timeout=180)
    assert calls==[180]


def test_json_mode_requires_explicit_json_instruction_without_mutating_input(monkeypatch):
    monkeypatch.setattr(llm,'decrypt_api_key',lambda key:'unused')
    captured=[]
    class Response:
        is_error=False
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':'{}'}}]}
    def post(*args,**kwargs):
        captured.append(kwargs['json'])
        return Response()
    monkeypatch.setattr(llm.httpx,'post',post)
    config=SimpleNamespace(provider='custom',api_base_url='https://provider.example',api_key_encrypted='unused',model='test')
    messages=[{'role':'system','content':'Generate a screen.'},{'role':'user','content':'Home'}]
    llm._provider_request(config,messages,100,json_output=True)
    assert 'json' in captured[0]['messages'][0]['content'].lower()
    assert messages[0]['content']=='Generate a screen.'
    llm._provider_request(config,[{'role':'user','content':'Home'}],100,json_output=True)
    assert captured[1]['messages'][0]['role']=='system'
