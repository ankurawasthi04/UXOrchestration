from app.services.compatibility import compatibility_report, RULES
from app.services.verification_checklist import GIGW_TASKS
from app.services.website_applicability import website_applicability
from test_compatibility import state


def test_every_retained_catalogue_clause_has_actionable_source_linked_procedure():
    data=state('<html lang="en"><main></main></html>')
    data['execution_plan']={'identity':{'organisation_type':'central'}}
    report=compatibility_report(data,'HTML','DBIM')
    checklist=report['verification_checklist']
    expected={rid for rid,r in RULES.items() if website_applicability(r,data['execution_plan']['identity'],1)[0]!='EXCLUDED'}
    assert {e['id'] for e in checklist['entries']}==expected
    assert checklist['entry_count']==len(expected)
    assert checklist['all_catalogued_website_clauses_have_procedure']
    for e in checklist['entries']:
        assert len(e['review_steps'])==4
        assert e['evidence_required'] and e['review_owner'] and e['automation_limit']
        assert e['acceptance_criteria']==RULES[e['id']]['text']
        assert e['source_pages'] and e['source_url'].startswith('https://dbimtoolkit.')
        assert not e['clause_conformity_verified']
    assert not checklist['complete_compliance_verified']


def test_all_gigw_clauses_have_explicit_tasks_not_a_generic_fallback():
    refs={r['reference'] for r in RULES.values() if r['standard']=='gigw'}
    assert refs==set(GIGW_TASKS)
    checklist=compatibility_report(state('<main/>'),'HTML','STANDARD')['verification_checklist']
    assert checklist['entry_count']==88
    assert {e['standard'] for e in checklist['entries']}=={'GIGW'}


def test_automatic_gaps_are_separate_from_inherently_manual_evidence():
    entries={e['id']:e for e in compatibility_report(state('<main/>'),'HTML','DBIM')['verification_checklist']['entries']}
    audit=entries['gigw:rule:5.3.1']
    assert audit['verification_method']=='EXTERNAL_EVIDENCE'
    assert not audit['automation_gap']
    assert 'clearance' in audit['evidence_required']
    focus=entries['gigw:rule:5.2.33']
    assert focus['automation_gap'] and focus['automation_coverage']=='NOT_IMPLEMENTED'
    assert 'focus' in focus['review_steps'][1]
    headings=entries['dbim:rule:4.3.1']
    assert headings['automation_coverage']=='AVAILABLE_NOT_EXECUTED'
    assert not headings['automation_gap']


def test_subcheck_passes_leave_manual_closure_pending_and_conditional_rules_retained():
    entries={e['id']:e for e in compatibility_report(state('<html lang="en"><header/><main/><footer/>'),'HTML','DBIM')['verification_checklist']['entries']}
    header=entries['dbim:rule:5.4']
    assert header['automated_subcheck_count']==1
    assert header['status']=='PARTLY_CHECKED' and header['manual_review_required']
    assert entries['dbim:rule:A.4.1.2']['applicability']=='CONDITIONAL'
    assert entries['dbim:rule:1']['status']=='REFERENCE_INFORMATION'
    assert not entries['dbim:rule:1']['automation_gap']
