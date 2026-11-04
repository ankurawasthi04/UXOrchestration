import json
import shutil
import subprocess
import pytest
from app.services.form_contract import apply_form_contract, form_guard_script

CONTRACT = {'screens':[{'route':'/feedback','path':'feedback.html','field_specifications':[
    {'label':label} for label in ['Email or mobile','Response requested','Consent']]}]}

def test_source_interpreted_forms_do_not_inherit_legacy_label_based_rules():
    files={'feedback.html':'<main>Source-defined form</main>'}
    assert apply_form_contract(files,{**CONTRACT,'semantic_interpretation':{'requirements':[]}},'HTML')==files


def test_form_guards_enforce_conditional_contact_and_consent():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node required for runtime behavior test')
    harness = r'''
const handlers={};const form={addEventListener:(name,fn)=>handlers[name]=fn,reportValidity:()=>true};
const make=(label)=>({value:'',checked:false,required:false,error:'',form,
 getAttribute:()=>label,setCustomValidity(message){this.error=message},addEventListener:()=>{}});
const contact=make('Email or mobile'),response=make('Response requested'),consent=make('Consent');
const root={querySelectorAll:()=>[contact,response,consent]};
global.document={getElementById:()=>root};global.location={hash:'#/feedback',pathname:'/index.html'};
SCRIPT
const submit=()=>handlers.submit({preventDefault(){},stopImmediatePropagation(){}});
const states=[];submit();states.push([contact.required,consent.required,contact.error,consent.error]);
response.checked=true;submit();states.push([contact.required,contact.error]);
contact.value='invalid';submit();states.push(contact.error);
contact.value='test@example.com';submit();states.push([contact.error,consent.required,consent.error]);
consent.checked=true;submit();states.push([contact.error,consent.error]);
contact.value='+91 9000000000';submit();states.push(contact.error);
console.log(JSON.stringify(states));
'''.replace('SCRIPT', form_guard_script(CONTRACT))
    result = subprocess.run([node],input=harness,text=True,capture_output=True,check=True)
    states=json.loads(result.stdout)
    assert states[0] == [False,False,'','']
    assert states[1][0] and 'request a response' in states[1][1]
    assert 'valid email' in states[2]
    assert states[3][0] == '' and states[3][1] and 'consent' in states[3][2]
    assert states[4] == ['', '']
    assert states[5] == ''


@pytest.mark.parametrize('technology,files',[
    ('REACT',{'src/main.jsx':'const pages=[];useEffect(()=>{},[route]);const page=pages[0];'}),
    ('HTML',{'feedback.html':'<body><main></main></body>'}),
])
def test_form_guard_attachment_is_idempotent(technology,files):
    first=apply_form_contract(files,CONTRACT,technology)
    assert apply_form_contract(first,CONTRACT,technology)==first
    assert next(iter(first.values())).count('/* SRS_FORM_GUARDS_BEGIN */')==1
