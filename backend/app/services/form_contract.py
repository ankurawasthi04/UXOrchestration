"""Enforce source-defined conditional contact rules in mock UI forms.

Client-side confirmation is a demonstration, never production abuse protection.
"""
import json
import re


def form_guard_script(contract):
    routes = {}
    for screen in contract.get('screens', []):
        fields = {str(item.get('label', '')).casefold(): item
                  for item in screen.get('field_specifications', [])}
        if all(name in fields for name in ('email or mobile', 'response requested', 'consent')):
            routes[screen['route']] = screen.get('path')
    if not routes:
        return ''
    return r'''(()=>{
const routes=ROUTES;
const route=location.hash.startsWith('#/')?location.hash.slice(1).split('?')[0]:null;
if(!Object.entries(routes).some(([r,p])=>route?r===route:location.pathname.endsWith('/'+p)))return;
const root=document.getElementById('main');if(!root)return;
const field=name=>[...root.querySelectorAll('input,select,textarea')].find(e=>(e.getAttribute('data-srs-field')||'').toLowerCase()===name);
const contact=field('email or mobile'),response=field('response requested'),consent=field('consent');
if(!contact||!response||!consent||!contact.form)return;
const form=contact.form;
const check=()=>{
 contact.required=response.checked;
 consent.required=!!contact.value.trim();
 contact.setCustomValidity('');consent.setCustomValidity('');
 if(response.checked&&!contact.value.trim())contact.setCustomValidity('Enter your email address or mobile number to request a response.');
 if(contact.value.trim()&&!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(contact.value.trim())&&!/^\+?[\d\s()-]{7,20}$/.test(contact.value.trim()))contact.setCustomValidity('Enter a valid email address or mobile number.');
 if(contact.value.trim()&&!consent.checked)consent.setCustomValidity('Give consent before submitting contact details.');
};
for(const e of [contact,response,consent]){e.addEventListener('input',check);e.addEventListener('change',check);}
const confirmation=field('captcha / abuse check');
if(confirmation&&confirmation.type==='text'){
 const code=crypto.randomUUID().slice(0,6).toUpperCase();
 const hint=document.createElement('p');hint.id='srs-verification-hint';hint.textContent='Verification code: '+code;
 confirmation.before(hint);confirmation.setAttribute('aria-describedby',hint.id);
 confirmation.autocomplete='off';
 const verify=()=>confirmation.setCustomValidity(confirmation.value.trim().toUpperCase()===code?'':'Enter the displayed verification code.');
 confirmation.addEventListener('input',verify);verify();
}
form.addEventListener('submit',event=>{check();if(!form.reportValidity()){event.preventDefault();event.stopImmediatePropagation();}},true);
form.addEventListener('reset',()=>{setTimeout(()=>{check();if(confirmation)confirmation.setCustomValidity('Enter the displayed verification code.');},0);});
check();
})();'''.replace('ROUTES', json.dumps(routes))


def apply_form_contract(files, contract, technology):
    # Source-interpreted screens implement their own source-defined dependencies.
    # The legacy contact preset must not impose rules inferred from field names.
    if 'semantic_interpretation' in contract:
        return files
    script = form_guard_script(contract)
    if not script:
        return files
    result = dict(files)
    begin = '/* SRS_FORM_GUARDS_BEGIN */'
    end = '/* SRS_FORM_GUARDS_END */'
    guarded = begin + script + end
    if technology == 'REACT':
        entry = next((name for name, text in result.items()
                      if name.endswith(('.jsx', '.tsx')) and 'const pages' in text), None)
        if not entry or '},[route]);const page=' not in result[entry]:
            raise ValueError('Cannot attach source form guards to this React structure safely')
        result[entry] = re.sub(re.escape(begin)+r'.*?'+re.escape(end), '', result[entry], flags=re.S)
        result[entry] = result[entry].replace('},[route]);const page=', guarded+'},[route]);const page=', 1)
    else:
        for name, text in result.items():
            if not name.endswith('.html'):
                continue
            text = re.sub(r'<script>'+re.escape(begin)+r'.*?'+re.escape(end)+r'</script>', '', text, flags=re.S)
            result[name] = text.replace('</body>', '<script>'+guarded+'</script></body>')
    if 'README.md' in result:
        note = '\nSource form guards enforce response/contact/consent conditions. The accessible client-side verification code is a mock demonstration; production anti-abuse controls and attachment malware scanning require backend services.\n'
        if note not in result['README.md']:
            result['README.md'] += note
    return result
