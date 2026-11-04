import json
import hashlib
import os
import re
from pathlib import Path
from app.services import simple_poc


def test_synthetic_acceptance_corpus_covers_varied_srs_and_has_complete_case_shapes():
    path=Path(os.environ.get('SRS_BENCHMARK_CORPUS',Path(__file__).resolve().parents[2]/'standards-review'/'benchmarks'/'corpus.json'))
    assert path.is_file(),f'Synthetic SRS acceptance corpus is required in the normal test workflow: {path}'
    corpus=json.loads(path.read_text(encoding='utf-8'))
    cases=corpus['cases']
    assert len(cases)>=10
    assert len({case['id'] for case in cases})==len(cases)
    for case in cases:
        assert isinstance(case.get('source'),str) and case['source'].strip()
        assert case.get('expected_screens')
        assert isinstance(case.get('expected_journeys',[]),list)
        assert isinstance(case.get('forbidden_features',[]),list)
    assert any(case.get('external_obligations') for case in cases)
    assert any(case.get('manual_runner_cases') for case in cases)


def _slug(title):
    return re.sub(r'[^a-z0-9]+','-',title.casefold()).strip('-')


def _mock_corpus_provider(monkeypatch,case):
    """Supply corpus gold labels through mocked stage responses; no model calls occur.

    This evaluates source-to-plan plumbing and traceability, not whether an LLM
    can infer a good design from prose. The authored screen inventory is the
    deterministic oracle for these synthetic cases.
    """
    source=case['source']
    clauses=[match for match in re.finditer(r'[^.!?]+(?:[.!?]+|$)',source) if match.group().strip()]
    stop={'the','and','with','from','shall','show','screen','page','user','users','can','for','to','a','an','of','or','by'}
    used=set();quoted=[]
    for title in case['expected_screens']:
        terms={word for word in re.findall(r'[a-z0-9]+',title.casefold()) if word not in stop and len(word)>2}
        ranked=[]
        for index,match in enumerate(clauses):
            words=set(re.findall(r'[a-z0-9]+',match.group().casefold()))
            score=len(terms & words)
            ranked.append((score,index,match))
        available=[row for row in ranked if row[1] not in used]
        selected=max(available or ranked,key=lambda row:(row[0],-row[1]))[2]
        used.add(next(row[1] for row in ranked if row[2] is selected))
        quoted.append(selected.group().strip())

    requirements={}
    for quote in quoted:
        if quote in [row['text'] for row in requirements.values()]:
            continue
        start=source.find(quote)
        explicit=re.match(r'\s*([A-Z][A-Z0-9.-]*\d+)\s*:',quote)
        identifier=explicit.group(1) if explicit else 'SOURCE-'+hashlib.sha256(f'{start}\0{quote}'.encode()).hexdigest()[:16]
        requirements[identifier]={'id':identifier,'text':quote,'priority':'Unspecified','kind':'UNCLASSIFIED','routes':[],
            'source_start':start,'source_end':start+len(quote),'source_chunks':[],
            'source_excerpts':[{'quote':quote,'start':start,'end':start+len(quote)}],
            'obligation_parts':[{'kind':'UI','scope':'INTERACTION','description':quote,'source_quote':quote}]}
    inventory={'requirements':requirements,'blocks':[{'id':'block-0','start':0,'end':len(source),'disposition':'REQUIREMENTS','reason':'Mocked deterministic corpus interpretation.'}],
               'method':'DETERMINISTIC_CORPUS_MOCK','interpretations':[]}
    monkeypatch.setattr('app.services.source_interpretation.register_source',lambda *args,**kwargs:inventory)
    monkeypatch.setattr('app.services.source_interpretation.classify_inventory',lambda value,*args,**kwargs:value)

    plans=[]
    for index,(title,quote) in enumerate(zip(case['expected_screens'],quoted)):
        route='/' if index==0 else '/'+_slug(title)
        plans.append({'title':title,'route':route,'audience':'public','sections':['Primary content'],'fields':['Search or filter'] if any(x in title.casefold() for x in ('search','catalogue','dashboard','list','queue')) else [],
            'controls':['Open '+title],'interactions':['Open '+title],'states':['Empty state'],'source_quotes':[quote],
            'is_primary_entry':index==0})

    def screen_provider(config,stage,payload,validate,*args,**kwargs):
        if stage!='screen-planning':raise AssertionError('Unexpected simple POC provider stage '+stage)
        result={'public_title':case['id'].replace('-',' ').title(),'screens':plans}
        validate(result)
        return result
    monkeypatch.setattr(simple_poc,'checked_request',screen_provider)

    def production_provider(config,stage,payload,validate,*args,**kwargs):
        if stage=='specification-review':
            result={'findings':[],'roles':[],'data_entities':[],'workflows':[]}
        elif stage=='navigation-planning':
            result={'primary_navigation':[{'route':row['route'],'label':row['title']} for row in plans],
                    'secondary_navigation':[],'journeys':[]}
        else:raise AssertionError('Unexpected production pipeline stage '+stage)
        validate(result)
        return result
    monkeypatch.setattr('app.services.production_pipeline.checked_request',production_provider)
    return quoted


def test_synthetic_corpus_runs_active_screen_planning_contract_with_mock_providers(monkeypatch,tmp_path):
    path=Path(os.environ.get('SRS_BENCHMARK_CORPUS',Path(__file__).resolve().parents[2]/'standards-review'/'benchmarks'/'corpus.json'))
    corpus=json.loads(path.read_text(encoding='utf-8'))
    reports=[]
    for case in corpus['cases']:
        quotes=_mock_corpus_provider(monkeypatch,case)
        contract=simple_poc.plan_screens(case['source'],object(),tmp_path/case['id'],{},mode='STANDARD')
        # The planner's entry task moves off / when the product landing page is added there.
        expected_routes=['/']+['/'+_slug(title) for title in case['expected_screens']]
        planned_routes=[screen['route'] for screen in contract['screens']]
        coverage=contract['source_coverage']
        report={'case':case['id'],'registered_source_obligations':coverage['registered_requirements'],
            'expected_routes':expected_routes,'planned_routes':planned_routes,
            'unresolved_mappings':coverage['unmapped_ui_obligations'],
            'unsupported_or_manual':case.get('external_obligations',[])+case.get('manual_runner_cases',[]),
            'expected_journeys':case.get('expected_journeys',[])}
        reports.append(report)
        assert planned_routes==expected_routes, json.dumps(report,ensure_ascii=False)
        assert len(quotes)==len(case['expected_screens']), json.dumps(report,ensure_ascii=False)
        assert not coverage['unmapped_ui_obligations'], json.dumps(report,ensure_ascii=False)
        assert coverage['status']=='MAPPED_REVIEW_REQUIRED', json.dumps(report,ensure_ascii=False)
        assert contract['plan_review']['status']=='COMPLETED', json.dumps(report,ensure_ascii=False)
        assert contract['screens'][0]['origin']=='LANDING', json.dumps(report,ensure_ascii=False)
        assert all(screen['requirement_ids'] for screen in contract['screens'][1:]), json.dumps(report,ensure_ascii=False)
    assert len(reports)==10, json.dumps(reports,ensure_ascii=False)
