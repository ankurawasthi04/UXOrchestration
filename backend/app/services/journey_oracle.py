"""Validate source-derived scenarios before locking browser regression tests."""
import json
import re
from datetime import date
from html.parser import HTMLParser
from app.services.production_pipeline import checked_request

SCENARIOS={'SUCCESS','VALIDATION_ERROR','STATE','NAVIGATION'}


def generated_mock_fields(files):
    code='\n'.join(v for k,v in files.items() if k.endswith(('.js','.jsx','.tsx')))
    return set(re.findall(r'''["']?(\w+)["']?\s*:\s*[^,\n{};]{0,100}(?:Date\.now|Math\.random|crypto\.randomUUID)\s*\(''',code))

def navigation_route(value,files):
    path,separator,fragment=str(value).partition('#')
    if separator and fragment.startswith('/'):return fragment.split('?',1)[0]
    path=path.split('?',1)[0]
    manifest=json.loads(files.get('pages.json','{"pages":[]}'))['pages']
    return next((p['route'] for p in manifest if p.get('path')==path),None)


def page_sources(files):
    pages={p['route']:files.get(p.get('path',''),'') for p in json.loads(files.get('pages.json','{"pages":[]}'))['pages']}
    for name,source in files.items():
        if name.endswith(('.jsx','.tsx')):
            match=re.search(r'const pages\s*=\s*',source)
            if match:
                try:
                    entries,_=json.JSONDecoder().raw_decode(source[match.end():])
                    pages.update({p['route']:p['content'] for p in entries})
                except (ValueError,KeyError,TypeError):pass
    return pages


class FormInventory(HTMLParser):
    def __init__(self,screen=None):
        super().__init__();self.form=None;self.nodes=[];self.forms=[];self.screen=screen or {};self.select=None;self.stack=[];self.option=None
    def handle_starttag(self,tag,attributes):
        attrs=dict(attributes)
        if tag=='form':self.form={'fields':[],'buttons':[]};self.forms.append(self.form)
        node={'tag':tag,'attrs':attrs,'form':self.form,'parent':self.stack[-1] if self.stack else None};self.nodes.append(node)
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:self.stack.append(node)
        if tag=='select':self.select=node;node['options']=[]
        elif tag=='option' and self.select:self.option={**attrs,'_text':''};self.select['options'].append(self.option)
        if self.form is None:return
        if tag in ('input','textarea','select'):self.form['fields'].append(node)
        if (tag=='button' or tag=='input' and attrs.get('type') in ('submit','button')) and attrs.get('type')!='reset':self.form['buttons'].append(node)
    def handle_endtag(self,tag):
        if tag=='form':self.form=None
        if tag=='select':self.select=None
        if tag=='option':self.option=None
        for index in range(len(self.stack)-1,-1,-1):
            if self.stack[index]['tag']==tag:self.stack=self.stack[:index];break
    def handle_data(self,data):
        if self.option is not None:self.option['_text']+=data
    def resolve(self,selector):
        if not isinstance(selector,str):return None
        selector=re.sub(r'\s*>\s*(?![^\[]*\])',' > ',selector).strip()
        parts=re.split(r'\s+(?![^\[]*\])',selector)
        def simple(node,value):
            if not node:return False
            prefix=re.match(r'^(\*|[a-zA-Z][\w-]*)',value)
            if prefix and prefix[0]!='*' and prefix[0].lower()!=node['tag']:return False
            tail=value[prefix.end():] if prefix else value
            atoms=list(re.finditer(r'([#.][\w-]+|\[([\w:-]+)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\]\s]+)))?\])',tail))
            if ''.join(a[0] for a in atoms)!=tail:return False
            for atom in atoms:
                if atom[0][0]=='#' and node['attrs'].get('id')!=atom[0][1:]:return False
                if atom[0][0]=='.' and atom[0][1:] not in node['attrs'].get('class','').split():return False
                if atom[0][0]=='[':
                    key=atom[2];expected=next((v for v in atom.groups()[2:] if v is not None),None)
                    if key not in node['attrs'] or expected is not None and node['attrs'][key]!=expected:return False
            return bool(prefix or atoms)
        def matches_chain(node):
            if not parts or not simple(node,parts[-1]):return False
            index=len(parts)-2;parent=node['parent']
            while index>=0:
                direct=parts[index]=='>'
                if direct:index-=1
                if index<0:return False
                if direct:
                    if not simple(parent,parts[index]):return False
                else:
                    while parent and not simple(parent,parts[index]):parent=parent['parent']
                    if not parent:return False
                parent=parent['parent'];index-=1
            return True
        selected=[n for n in self.nodes if matches_chain(n)]
        if selected:return selected[0] if len(selected)==1 else None
        matches=[]
        for node in self.nodes:
            attrs=node['attrs'];identifier=attrs.get('id')
            if identifier and selector in ('#'+identifier,node['tag']+'#'+identifier):matches.append(node);continue
            match=re.fullmatch(r'(\w+)?\[([\w-]+)=[\'"]([^\'"]+)[\'"]\]',selector)
            if match and (not match[1] or node['tag']==match[1]) and attrs.get(match[2])==match[3]:matches.append(node)
        return matches[0] if len(matches)==1 else None
    def required(self,node):
        attrs=node['attrs']
        if 'required' in attrs or attrs.get('aria-required')=='true':return True
        names={str(attrs.get(k,'')).casefold() for k in ('name','id','data-srs-field')}
        return any(str(f.get('label','')).casefold() in names and str(f.get('required','')).casefold() in ('true','yes','required') for f in self.screen.get('field_specifications',[]))
    def evidence(self):
        return [{'fields':[{'selector':'#'+n['attrs']['id'] if n['attrs'].get('id') else None,'label':n['attrs'].get('data-srs-field') or n['attrs'].get('name'),'required':self.required(n),'type':n['attrs'].get('type',n['tag'])} for n in f['fields']],
                 'buttons':['#'+n['attrs']['id'] if n['attrs'].get('id') else n['tag']+'[data-srs-field='+json.dumps(n['attrs']['data-srs-field'])+']' for n in f['buttons'] if n['attrs'].get('id') or n['attrs'].get('data-srs-field')]} for f in self.forms]


def mock_roots(files):
    try:roots=set(json.loads(files.get('mock-data.json','{}')))
    except ValueError:roots=set()
    code='\n'.join(v for k,v in files.items() if k.endswith(('.js','.jsx','.tsx')))
    for variable in re.findall(r'\b(?:const|let|var)\s+(\w+)\s*=\s*(?:window\.)?PortalMock\.read\(\s*\)',code):
        roots.update(re.findall(r'\b'+re.escape(variable)+r'\.([A-Za-z_$][\w$]*)',code))
    return roots

def validate_form_inventory(plan,files,specification=None):
    screens={s['route']:s for s in (specification or {}).get('screens',[])};pages=page_sources(files);roots=mock_roots(files)
    try:fixtures=json.loads(files.get('mock-data.json','{}'))
    except ValueError:fixtures={}
    def needs_record(actual,expected):
        if actual==[]:return isinstance(expected,(dict,list)) and bool(expected)
        if isinstance(actual,dict) and isinstance(expected,dict):
            return any(needs_record(actual[key],value) for key,value in expected.items() if key in actual)
        return False
    for case in plan['journeys']:
        if case['status']!='AUTOMATED':continue
        static_write=False
        steps=case.get('steps',[]);scenario=case.get('scenario')
        negative=scenario=='VALIDATION_ERROR' or not scenario and any(s['action'] in ('expect_invalid','expect_validation_error') for s in steps)
        parser=FormInventory(screens.get(case['route']));parser.feed(pages.get(case['route'],''));entered={};checked=set()
        for step in steps:
            action=step['action'];node=parser.resolve(step.get('selector',''))
            if action in ('expect_url','open_record'):
                route=step['route'] if action=='open_record' else navigation_route(step.get('value',''),files)
                if route in pages:
                    parser=FormInventory(screens.get(route));parser.feed(pages[route]);entered={};checked=set()
            if action=='open_record' and not static_write and roots:
                for path in step['record_query'].values():
                    initial=fixtures
                    try:
                        for key in path:initial=initial[key]
                    except (KeyError,IndexError,TypeError):initial=None
                    if initial is None:
                        raise ValueError('Case '+case['case_id']+': the asserted mock collection starts empty. Create the prerequisite record before opening its bound detail page; cases never share storage.')
            if action in ('expect_mock_state','expect_state_text') and roots and step.get('path') and step['path'][0] not in roots:
                raise ValueError('Case '+case['case_id']+': mock path must start at an actual root key '+', '.join(sorted(roots))+'. path is one nested JSON traversal, not a list of field names. Place multiple expected field values together in value at their actual collection/record path.')
            if action in ('fill','select','check') and node and node['tag'] in ('input','select','textarea'):
                static_write=True
            if action=='click' and node and node['tag'] in ('button','input'):
                static_write=True
            if action in ('expect_mock_state','expect_state_text') and not static_write and (step.get('value') or action=='expect_state_text'):
                initial=fixtures;empty_collection=False
                for key in step.get('path',[]):
                    if initial==[]:empty_collection=True;break
                    if isinstance(initial,dict) and key in initial:initial=initial[key]
                    elif isinstance(initial,list) and isinstance(key,int) and 0<=key<len(initial):initial=initial[key]
                    else:break
                if empty_collection or initial==[] or needs_record(initial,step.get('value')):
                    raise ValueError('Case '+case['case_id']+': the asserted mock collection starts empty. Create the prerequisite record with the source form in this same fresh-storage case, navigate to its outcome page and then assert it. A conditional record button cannot create a missing record; cases do not share storage.')
            if action in ('expect_value','expect_checked') and node and node['tag'] not in ('input','select','textarea'):
                raise ValueError('Case '+case['case_id']+': '+action+' targets '+node['tag']+', not a form control. Confirmation messages use expect_visible unless the source mandates exact text; use expect_text only for source-required text. Preserve the required confirmation outcome.')
            if node and action in ('fill','select'):entered[id(node)]=step.get('value','')
            if node and action=='check':checked.add(id(node))
            if action=='click' and node and node['form'] and node in node['form']['buttons'] and not negative:
                if scenario!='SUCCESS' and node['attrs'].get('type','submit')!='submit':continue
                missing=[]
                for field in node['form']['fields']:
                    attrs=field['attrs'];kind=attrs.get('type','text')
                    if not parser.required(field) or kind in ('hidden','submit','button'):continue
                    if field['tag']=='select':
                        options=field.get('options',[])
                        default=next((o for o in options if 'selected' in o),options[0] if options else {})
                        present=bool(str(entered.get(id(field),default.get('value',default.get('_text','')))).strip())
                    else:present=(id(field) in checked or 'checked' in attrs) if kind in ('checkbox','radio') else bool(str(entered.get(id(field),attrs.get('value',''))).strip())
                    if not present:missing.append('#'+attrs['id'] if attrs.get('id') else attrs.get('name','required field'))
                if missing:raise ValueError('Success journey '+case['obligation_id']+' submits before filling required inputs '+', '.join(missing)+'. Enter valid values before submit/custom save. Preserve expected outcomes; each case starts with empty storage.')
            if scenario in ('SUCCESS','STATE') and action in ('expect_visible','expect_text') and node:
                attrs=node['attrs'];identifier=attrs.get('id','')
                if attrs.get('role')=='alert' or identifier.endswith(('-error','_error')):
                    raise ValueError('Valid-input cases cannot expect validation errors. Assert actual value/validity or hidden errors; use a separate source-backed VALIDATION_ERROR case.')


def validate_scenarios(plan,files=None):
    files=files or {};pages=page_sources(files)
    try:fixtures=json.loads(files.get('mock-data.json','{}'))
    except ValueError:fixtures={}
    def scalars(value):
        if isinstance(value,dict):return [s for v in value.values() for s in scalars(v)]
        if isinstance(value,list):return [s for v in value for s in scalars(v)]
        return [str(value)] if type(value) in (str,int,float) else []
    initial_values=set(scalars(fixtures))
    initial_fields={}
    def record_fields(value):
        if isinstance(value,dict):
            for key,child in value.items():
                if type(child) in (str,int,float):initial_fields.setdefault(re.sub(r'[^a-z0-9]','',key.casefold()),set()).add(str(child))
                else:record_fields(child)
        elif isinstance(value,list):
            for child in value:record_fields(child)
    record_fields(fixtures)
    source=' '.join(str(c.get('source_quote','')) for c in plan.get('journeys',[]))
    dynamic_fields=generated_mock_fields(files)
    for case in plan['journeys']:
        if case['status']=='MANUAL':continue
        scenario=case.get('scenario')
        if scenario not in SCENARIOS or not isinstance(case.get('case_id'),str) or not case['case_id']:raise ValueError('New plans require case_id and scenario SUCCESS|VALIDATION_ERROR|STATE|NAVIGATION')
        steps=case['steps'];assertions=[s for s in steps if s['action'].startswith('expect_')]
        entered={str(s.get('value')) for s in steps if s.get('action') in ('fill','select')}
        def generated_literals(value):
            if isinstance(value,dict):
                for key,child in value.items():
                    if child=={'$generated_scalar':True} and key not in dynamic_fields:
                        raise ValueError('Generated scalar markers are allowed only for runtime-generated fields, never required input values or source state literals.')
                    if key in dynamic_fields and type(child) in (str,int,float):yield key,str(child)
                    yield from generated_literals(child)
            elif isinstance(value,list):
                for child in value:yield from generated_literals(child)
        for assertion in assertions:
            if assertion['action']!='expect_mock_state':continue
            expected=list(generated_literals(assertion.get('value')))
            path=assertion.get('path',[])
            if assertion.get('value')=={'$generated_scalar':True} and (not path or path[-1] not in dynamic_fields):
                raise ValueError('Generated scalar marker requires the path of a runtime-generated field')
            if path and path[-1] in dynamic_fields and type(assertion.get('value')) in (str,int,float):expected.append((path[-1],str(assertion['value'])))
            for field,literal in expected:
                source_literal=re.search(r'(?<![\w-])'+re.escape(literal)+r'(?![\w-])',source)
                if literal not in initial_values and literal not in entered and not source_literal:
                    raise ValueError('Case '+case['case_id']+': runtime-generated '+field+' cannot have an invented fixed literal '+literal+'. Preserve source-required input/state assertions and verify displayed generated references with expect_state_text against their actual mock path; never hard-code generated IDs to satisfy a test.')
        def strings(value):
            if isinstance(value,str):yield value
            elif isinstance(value,dict):
                for child in value.values():yield from strings(child)
            elif isinstance(value,list):
                for child in value:yield from strings(child)
        for assertion in assertions:
            if assertion['action']!='expect_mock_state':continue
            for literal in strings(assertion.get('value')):
                conflicts=[value for value in entered if value!=literal and value.rstrip('.;,:!?')==literal.rstrip('.;,:!?')]
                if conflicts and literal not in initial_values and literal not in source:
                    justification=assertion.get('expected_value_source_quote')
                    if justification:
                        from app.services.production_pipeline import bind_source_quote
                        assertion['expected_value_source_quote']=bind_source_quote(source,justification)
                    else:
                        raise ValueError('Case '+case['case_id']+': saved-state literal '+repr(literal)+' differs in punctuation from entered '+repr(conflicts[0])+'. Preserve exact entered data using {$input_value: control_id or selector}; do not rewrite the UI to lose punctuation. A source-required transformation needs expected_value_source_quote citing that exact rule.')
        invalid=any(s['action'] in ('expect_invalid','expect_validation_error') for s in assertions)
        if scenario=='VALIDATION_ERROR' and not invalid:raise ValueError('Case '+case['case_id']+': VALIDATION_ERROR needs expect_invalid on the invalid input, or expect_validation_error with selector identifying that input and error_selector identifying its associated message. expect_visible/expect_text alone is insufficient. Preserve the source-required negative outcome and replace its assertion with the supported action.')
        if scenario in ('STATE','SUCCESS') and invalid:raise ValueError('Successful/state cases cannot assert invalidity; separate negative cases')
        for index,step in enumerate(steps):
            if step['action']!='reload':continue
            before=steps[:index]
            # State can change through controls, autosave or derived record fields.
            # Requiring the same selector/value to be filled is not valid universally.
            # Fresh browser contexts and actual before/after assertions remain mandatory.
            if any(s['action'] in ('click','fill','select','check') for s in before):continue
            route=case['route']
            for prior in before:
                if prior['action']=='expect_url':route=navigation_route(prior.get('value',''),files) or route
                if prior['action']=='open_record':route=prior['route']
            parser=FormInventory();parser.feed(pages.get(route,''))
            for assertion in steps[index+1:]:
                if assertion['action'] not in ('expect_value','expect_checked'):continue
                node=parser.resolve(assertion.get('selector'))
                if assertion['action']=='expect_value' and node and 'readonly' in node['attrs'] and str(assertion.get('value')) in initial_values:
                    # Source fixtures establish readonly record values in fresh storage.
                    # Browser assertions still verify the selected record and actual UI.
                    continue
                label=re.sub(r'[^a-z0-9]','',str(node['attrs'].get('data-srs-field','')).casefold()) if node else ''
                if assertion['action']=='expect_value' and label and str(assertion.get('value')) in initial_fields.get(label,set()):continue
                if assertion['action']=='expect_value' and label:
                    established=False
                    for prior in before:
                        if prior['action']!='expect_mock_state':continue
                        expected=prior.get('value');path=prior.get('path',[])
                        if isinstance(expected,dict):
                            established=any(re.sub(r'[^a-z0-9]','',str(key).casefold())==label and str(value)==str(assertion.get('value')) for key,value in expected.items())
                        elif path:
                            established=re.sub(r'[^a-z0-9]','',str(path[-1]).casefold())==label and str(expected)==str(assertion.get('value'))
                        if established:break
                    if established:continue
                expected_action='check' if assertion['action']=='expect_checked' else ('fill','select')
                allowed=((expected_action,) if isinstance(expected_action,str) else expected_action)+(assertion['action'],)
                if not any(change['action'] in allowed and change.get('selector')==assertion.get('selector') and change.get('value',True)==assertion.get('value') for change in before):
                    raise ValueError('Case '+case['case_id']+': reload persistence must establish the asserted field value in this same fresh-storage case before reload, by entering it or asserting its actual baseline value. Create any prerequisite record and navigate first. Cases do not share saved state.')
        if scenario=='STATE':
            for change in [s for s in steps if s['action'] in ('fill','select','check')]:
                expected='expect_checked' if change['action']=='check' else 'expect_value'
                value=True if expected=='expect_checked' else change['value']
                direct=any(s['action']==expected and s.get('selector')==change['selector'] and s.get('value')==value for s in assertions)
                # Saved-record state and retained-control state are distinct.
                # A reset form can still retain the source-required record.
                def values(item):
                    if isinstance(item,dict):return [v for child in item.values() for v in values(child)]
                    if isinstance(item,list):return [v for child in item for v in values(child)]
                    return [item]
                position=steps.index(change)
                stored=any(s.get('action')=='expect_mock_state' and any(type(v)==type(value) and v==value or expected=='expect_value' and type(v) in (int,float) and str(v)==value for v in values(s.get('value'))) for s in steps[position+1:])
                if not direct and not stored:raise ValueError('Case '+case['case_id']+': STATE must assert actual value: needs '+expected+' for '+change['selector']+' with value '+json.dumps(value)+'. Assert the retained control value, or the exact saved record value through expect_mock_state after the change. Retain all source outcomes and prerequisites. Visibility alone does not prove the value.')

def bind_assertions(plan,files,source_text=None):
    """Resolve declarative API shapes before independent source review and locking."""
    pages=page_sources(files);roots=mock_roots(files);dynamic_fields=generated_mock_fields(files)
    def data_literals(value):
        if isinstance(value,dict):return [literal for v in value.values() for literal in data_literals(v)]
        if isinstance(value,list):return [literal for v in value for literal in data_literals(v)]
        return [str(value)] if type(value) in (str,int,float) else []
    try:fixture_literals=set(data_literals(json.loads(files.get('mock-data.json','{}'))))
    except ValueError:fixture_literals=set()
    for case in plan.get('journeys',[]):
        entered_literals={str(s['value']) for s in case.get('steps',[]) if s.get('action') in ('fill','select') and 'value' in s}
        if source_text is not None and case.get('source_quote'):
            from app.services.production_pipeline import bind_source_quote
            case['source_quote']=bind_source_quote(source_text,case['source_quote'])
        if source_text is not None and isinstance(case.get('case_id'),str) and isinstance(case.get('obligation_id'),str):
            prefix=case['obligation_id']+'/'
            if not case['case_id'].startswith(prefix):case['case_id']=prefix+case['case_id']
        parser=FormInventory();parser.feed(pages.get(case.get('route'),''))
        for step in case.get('steps',[]):
            selector=step.get('selector')
            if isinstance(selector,str) and ':contains(' in selector:
                step['selector']=selector.replace(':contains(',':has-text(')
                case.setdefault('binding_notes',[]).append('Bound unsupported contains text selector to the equivalent Playwright has-text selector; text literal unchanged.')
            if step.get('action')=='click' and isinstance(step.get('selector'),str) and re.fullmatch(r'a\[href=["\'][^"\']+["\']\]',step['selector']) and parser.resolve(step['selector']) is None:
                scoped='nav[aria-label="Main navigation"] '+step['selector']
                if parser.resolve(scoped):
                    step['selector']=scoped
                    case.setdefault('binding_notes',[]).append('Scoped an ambiguous shared navigation link to the unique main-navigation link; destination unchanged.')
            if step.get('action') in ('fill','select','expect_text','expect_value','expect_url') and type(step.get('value')) in (int,float):
                step['value']=str(step['value'])
                case.setdefault('binding_notes',[]).append('Bound numeric DOM value to its equivalent string; literal value unchanged.')
            if source_text is not None and step.get('action','').startswith('expect_') and not step.get('expected_behavior') and case.get('source_quote'):
                step['expected_behavior']='Verify the source-required outcome: '+case['source_quote']
                case.setdefault('binding_notes',[]).append('Filled missing review annotation from the exact case source quote; assertion action, selector and value are unchanged.')
            if step.get('action')=='expect_url':
                value=str(step.get('value',''))
                manifest=json.loads(files.get('pages.json','{"pages":[]}'))
                route=navigation_route(value,files) or (value[1:] if value.startswith('#/') else value).split('?',1)[0]
                if route in pages:
                    query=('?'+value.split('?',1)[1]) if '?' in value else ''
                    react=manifest.get('technology')=='REACT' or any(k.endswith(('.jsx','.tsx')) for k in files)
                    target='index.html#'+route if react else next((p.get('path') for p in manifest['pages'] if p['route']==route),None)
                    if target:step['value']=target+query
                destination=navigation_route(step.get('value',''),files)
                if destination in pages:parser=FormInventory();parser.feed(pages[destination])
            node=parser.resolve(step.get('selector'))
            if step.get('action')=='expect_value' and node and node['tag'] not in ('input','select','textarea') and source_text is not None:
                literal=step.get('value','')
                if not isinstance(literal,str):
                    raise ValueError('expect_value is a DOM control string assertion; structured record subsets use expect_mock_state with the actual path. Preserve the required outcome, selector and expected record values when repairing this action.')
                if literal and (literal.casefold() in source_text.casefold() or literal in entered_literals or literal in fixture_literals):step['action']='expect_text'
                else:step['action']='expect_notice'
                case.setdefault('binding_notes',[]).append('Bound a non-control message to visible nonempty text; exact wording is asserted only when supplied by the source.')
            if step.get('action') in ('expect_mock_state','expect_state_text'):
                if step.get('path') is None:
                    step['path']=[]
                    case.setdefault('binding_notes',[]).append('An omitted JSON path selects the entire mock object; all supplied expected values are retained.')
                value=step.get('value');path=step.get('path',[]);relative=value
                if path and isinstance(value,dict) and len(value)==1 and path[-1] in value:
                    step['value']=value[path[-1]];value=step['value'];relative=value
                    case.setdefault('binding_notes',[]).append('Removed a redundant final target-key wrapper from the expected subset; field values unchanged.')
                if isinstance(value,dict) and isinstance(path,list) and len(path)>1 and all(isinstance(p,str) and p not in ('__proto__','prototype','constructor') for p in path) and set(path)==set(value) and set(path)<=roots:
                    step['path']=[];path=[]
                    case.setdefault('binding_notes',[]).append('Resolved sibling root-field names to a whole-object assertion; expected field values unchanged.')
                for key in path:
                    if isinstance(relative,dict) and len(relative)==1 and key in relative:relative=relative[key]
                    elif isinstance(relative,list) and len(relative)==1 and key==0:relative=relative[0]
                    else:break
                else:
                    if path and relative!=value:
                        step['value']=relative
                        case.setdefault('binding_notes',[]).append('Removed redundant target-path wrapper from mock expectation; field values unchanged.')
            if step.get('action')=='expect_mock_state' and source_text is not None and dynamic_fields:
                def bind_generated(value,key=None):
                    if key in dynamic_fields and type(value) in (str,int,float):
                        literal=str(value)
                        if literal not in fixture_literals and literal not in entered_literals and not re.search(r'(?<![\w-])'+re.escape(literal)+r'(?![\w-])',source_text):
                            return {'$generated_scalar':True}
                    if isinstance(value,dict):return {k:bind_generated(v,k) for k,v in value.items()}
                    if isinstance(value,list):return [bind_generated(v) for v in value]
                    return value
                original=step.get('value');path=step.get('path',[])
                bound=bind_generated(original,path[-1] if path else None)
                if bound!=original:
                    step['value']=bound
                    case.setdefault('binding_notes',[]).append('Bound unsupported invented runtime ID literals to explicit generated-scalar checks before independent source review. Required input/state literals are unchanged; visible reference equality still needs expect_state_text.')
            if step.get('action')=='expect_validation_error':
                error=parser.resolve(step.get('selector'))
                if error and error['tag'] not in ('input','select','textarea'):
                    identifier=error['attrs'].get('id')
                    candidates=[n for n in parser.nodes if n['tag'] in ('input','select','textarea') and identifier and identifier in (n['attrs'].get('aria-describedby','')+' '+n['attrs'].get('aria-errormessage','')).split()]
                    if len(candidates)==1 and candidates[0]['attrs'].get('id'):
                        step['error_selector']=step['selector'];step['selector']='#'+candidates[0]['attrs']['id']
                        case.setdefault('binding_notes',[]).append('Bound error assertion to its uniquely associated input through ARIA metadata.')


def plan_source_journeys(specification,contract,files,configuration,cache_root,usage):
    obligations=[o for o in specification['obligations'] if o['verification']=='USER_JOURNEY']
    # Isolate source obligations before planning. A mixed draft's schema or
    # evidence failure must not regenerate already valid unrelated tasks.
    batch_size=1
    if len(obligations)<=batch_size:return plan_isolated_batch(specification,contract,files,configuration,cache_root,usage)
    from app.services.journey_validation import validate_plan
    other=[o for o in specification['obligations'] if o['verification']!='USER_JOURNEY']
    plans=[]
    for offset in range(0,len(obligations),batch_size):
        batch=obligations[offset:offset+batch_size];routes={r for o in batch for r in o['routes']}
        subset={**specification,'obligations':other+batch,'screens':specification['screens']}
        plan=plan_isolated_batch(subset,contract,files,configuration,cache_root,usage)
        # Namespace already reviewed case IDs without changing steps or expectations.
        for case in plan['journeys']:case['case_id']=str(offset//batch_size)+'/'+case['case_id']
        for decision in plan.get('oracle_review',{}).get('cases',[]):decision['case_id']=str(offset//batch_size)+'/'+decision['case_id']
        plans.append(plan)
    result={'schema_version':2,'journeys':[c for p in plans for c in p['journeys']],'oracle_status':'APPROVED',
            'oracle_review':{'cases':[c for p in plans for c in p.get('oracle_review',{}).get('cases',[])]},'planning_batches':len(plans)}
    validate_plan(result,specification,contract.get('source_text',''),files=files);return result


def compile_case_reviews(review,cases,source):
    """Bind review identity/evidence and derive decisions without clearing gaps."""
    import copy
    review=copy.deepcopy(review)
    keys={case['case_id'] for case in cases}
    review_source_refs={case['case_id']:case['source_quote'] for case in cases}
    decisions=review.get('cases')
    if not isinstance(decisions,list) or {c.get('case_id') for c in decisions}!=keys or len(decisions)!=len(keys):raise ValueError('Review every case exactly once')
    for decision in decisions:
        if not decision.get('reason'):raise ValueError('Every case review needs specific evidence or a corrective reason')
        kind=decision.get('issue_kind')
        if kind not in ('NONE','SOURCE_OUTCOME','MISSING_PRECONDITION','TEST_OPTIMIZATION'):raise ValueError('Classify each decision issue_kind as NONE, SOURCE_OUTCOME, MISSING_PRECONDITION or TEST_OPTIMIZATION.')
        if decision.get('decision') in ('APPROVE','REVISE'):decision.setdefault('reported_decision',decision['decision'])
        decision['decision']='REVISE' if kind in ('SOURCE_OUTCOME','MISSING_PRECONDITION') else 'APPROVE'
        if decision['decision']=='REVISE':
            from app.services.production_pipeline import bind_source_quote
            reference=decision.get('source_ref')
            if reference is not None:
                if reference!=decision['case_id']:raise ValueError('Revision source_ref must select this reviewed case; quote original source explicitly for other prerequisites')
                decision['source_quote']=review_source_refs[reference]
            elif not decision.get('source_quote'):
                decision['source_quote']=review_source_refs[decision['case_id']]
                decision['source_evidence_binding']='Original source evidence of the reviewed case; revision retained.'
            decision['source_quote']=bind_source_quote(source,decision['source_quote'])
    return review


def plan_isolated_batch(specification,contract,files,configuration,cache_root,usage):
    """Reduce an invalid mixed plan to individually reviewed source tasks."""
    try:return plan_batch(specification,contract,files,configuration,cache_root,usage)
    except ValueError as error:
        obligations=[o for o in specification['obligations'] if o['verification']=='USER_JOURNEY']
        if len(obligations)<=1 or not str(error).startswith('verification agent failed validation:'):raise
        other=[o for o in specification['obligations'] if o['verification']!='USER_JOURNEY']
        plans=[]
        for index,obligation in enumerate(obligations):
            subset={**specification,'obligations':other+[obligation]}
            plan=plan_batch(subset,contract,files,configuration,cache_root,usage)
            for case in plan['journeys']:case['case_id']='isolated-'+str(index)+'/'+case['case_id']
            for decision in plan.get('oracle_review',{}).get('cases',[]):decision['case_id']='isolated-'+str(index)+'/'+decision['case_id']
            plans.append(plan)
        return {'schema_version':2,'journeys':[c for p in plans for c in p['journeys']],
            'oracle_status':'APPROVED','oracle_review':{'cases':[c for p in plans for c in p.get('oracle_review',{}).get('cases',[])]},
            'planning_fallback':'Individually reviewed source obligations after invalid mixed plan.', 'planning_batches':len(plans)}

def bind_linked_source_evidence(plan,evidence,source):
    from app.services.production_pipeline import bind_source_quote
    for case in plan.get('journeys',[]):
        reference=case.get('source_ref')
        if reference is not None:
            references={case.get('obligation_id','')+'/source/'+str(i):quote for i,quote in enumerate(evidence.get(case.get('obligation_id'),[]))}
            if reference not in references:raise ValueError('source_ref must select evidence linked to this source obligation')
            case['source_quote']=bind_source_quote(source,references[reference])
        submitted=case.get('source_quote')
        try:bind_source_quote(source,submitted)
        except ValueError:
            normalized=' '.join(str(submitted).casefold().split())
            matches=[quote for quote in evidence.get(case.get('obligation_id'),[]) if
                len(quote.split())>=3 and ' '.join(quote.casefold().split()) in normalized]
            if not matches:raise
            bound=bind_source_quote(source,max(matches,key=len))
            case['source_quote']=bound
            case['source_quote_correction']={'submitted':submitted,'bound':bound,
                'reason':'Selected the complete verbatim linked-source sentence contained in a composite quotation; test steps and outcomes unchanged.'}


def plan_batch(specification,contract,files,configuration,cache_root,usage):
    from app.services.journey_validation import validate_plan
    obligations=[o for o in specification['obligations'] if o['verification']=='USER_JOURNEY']
    if not obligations:return {'schema_version':2,'journeys':[]}
    source=contract.get('source_text','');evidence={};forms={};pages=page_sources(files)
    from app.services.ui_bindings import binding_registry,compile_bound_actions
    bindings=binding_registry(files)
    for o in obligations:
        ids=o.get('source_reference',{}).get('requirement_ids',[])
        quotes=[p.get('source_reference',{}).get('quote','') for p in specification['obligations'] if p.get('requirement_id') in ids and p.get('kind')=='UI']
        if o.get('source_reference',{}).get('feedback_change'):quotes.append(o['description'])
        evidence[o['id']]=list(dict.fromkeys(q for q in quotes if q and ' '.join(q.split()) in ' '.join(source.split())))
    for screen in specification['screens']:
        parser=FormInventory(screen);parser.feed(pages.get(screen['route'],''));forms[screen['route']]=parser.evidence()
    routes={s['route'] for s in specification['screens']}
    paths={p.get('path') for p in json.loads(files.get('pages.json','{"pages":[]}'))['pages'] if p['route'] in routes}
    frontend={k:v for k,v in files.items() if k.endswith(('.js','.jsx','.tsx')) or k in paths}
    for name,markup in list(frontend.items()):
        if name.endswith(('.jsx','.tsx')):
            match=re.search(r'const pages\s*=\s*',markup)
            if match:
                try:
                    entries,end=json.JSONDecoder().raw_decode(markup[match.end():])
                    frontend[name]=markup[:match.end()]+json.dumps([p for p in entries if p['route'] in routes])+markup[match.end()+end:]
                except (ValueError,TypeError,KeyError):pass
    payload={'source':source,'current_date':date.today().isoformat(),'source_evidence':evidence,'forms':forms,'obligations':obligations,'screens':[s for s in specification['screens'] if s['route'] in routes],
        'ui_bindings':bindings,
        'record_binding_protocol':{'type':'record_query values MUST be JSON arrays of actual mock property keys/indexes. A record code string is invalid.', 'valid_shape':{'record_query':{'ACTUAL_PARAMETER':['ACTUAL_ROOT','ACTUAL_COLLECTION',0,'ACTUAL_IDENTITY_FIELD']}},'invalid_shape':{'record_query':{'ACTUAL_PARAMETER':'ITEM001'}},'selection':'Use the exact storage structure in mock_data or creation code. Runtime reads the selected scalar and encodes it into the URL. This is prerequisite context only; list navigation requirements must use the real list UI.'},
        'dynamic_text_assertion':{'action':'expect_state_text','selector':'visible source-required reference or detail element','path':['actual','mock','reference']},
        'dynamic_text_instruction':'Use expect_state_text for runtime-generated IDs/references or other record values: it compares visible text against the actual scalar at the declared mock path. Create the record first. Do not invent a fixed reference or exact confirmation message. expect_notice proves nonempty message only; it does not establish that the correct generated reference is shown.',
        'task_scope':'Plan only the supplied obligation descriptions. A case assigned to an obligation must assert that description on its target route. Other source requirements and screens are context for prerequisites, not permission to assign their outcomes to this ID. Do not add create/duplicate/error/reload cases to a display/navigation obligation unless those actions are prerequisites for its own outcome. After prerequisite setup, navigate to and verify the requested outcome. A source quote from an unrelated task does not justify a case. Do not assume another case supplied saved records. Every expectation uses literal DOM strings or typed mock JSON subsets as defined below.',
        'scenario_scope':'Choose only scenarios actually required by this assigned source task; SUCCESS, STATE, NAVIGATION and VALIDATION_ERROR are options, not a checklist to generate for every obligation. Do not invent reload persistence or add empty automated cases. A source-required unsupported qualitative scenario needs an actionable manual procedure, never an empty automated steps array.',
        'mock_data':files.get('mock-data.json'),'actual_mock_root_keys':sorted(mock_roots(files)),
        'cross_page_prerequisites':'Every case starts with fresh storage. A list/detail/cancel/update case may START on a different known source route to create its own prerequisite record, then navigate to the required outcome route. Include expect_url with the actual HTML path or index.html#/React-route after each navigation. Never assume another case created a record. All source screens and forms are supplied for prerequisite setup.',
        'mock_assertion_protocol':{'root':'path [] selects PortalMock.read() as a whole object; value must include actual root structure.',
            'source_scope':'Prefer the specific collection/record path and source-required input/state values. Do not invent assertions about unrelated global metadata or initial role definitions. A cancellation prerequisite must create its own record using source form inputs; do not assume a nonempty collection through a whole-object assertion.',
            'generated_scalar':'The system may bind an invented fixed ID to {"$generated_scalar":true} only for a field actually generated at runtime. It asserts a finite number or nonempty string, not an arbitrary fixed ID. This never establishes a visible confirmation reference; use expect_state_text for that source-required outcome. All input values and state transitions remain literal assertions.',
            'collection_example':{'action':'expect_mock_state','path':['collections','EXACT_KEY_FROM_IMPLEMENTATION'],'value':{'ACTUAL_FIELD':'entered literal'}},
            'restriction':'Use only the actual storage shape in the supplied frontend and fixtures, never a route/page title as a key. When selecting a collection, value is a record subset, not another object wrapping the collection name. If the screen stores root fields, use [] and those actual field keys. Each persistence case must fill/select, save, check stored state, reload and assert the entered values in that SAME case.'},
        'negative_assertion_shape':{'action':'expect_validation_error','selector':'CSS selector of invalid input','error_selector':'CSS selector of associated error message','expected_behavior':'Source-required invalid-input error is present'},
        'state_assertion_rule':'Every changed input in a STATE case must be verified through expect_value/expect_checked on the same control, or expect_mock_state with its exact saved record value after the change. Record persistence across reload is not form-input retention: a reset form can be correct while saved records persist. Use input references for saved values. Visibility alone is insufficient.',
        'state_assertion_shape':{'action':'expect_value','selector':'CSS selector of changed field','value':'the exact filled or selected value','expected_behavior':'Source-required chosen value is retained'},
        'frontend':frontend,
        'assertion_rules':'Source is the oracle; frontend locates selectors and state paths only. Copy source_evidence verbatim, never paraphrased interactions. Fresh storage for each case. STATE uses expect_value/expect_checked, never error visibility after valid input. SUCCESS fills ALL required inputs and selects valid options BEFORE native submit OR custom buttons. Negative cases use VALIDATION_ERROR and expect_invalid/expect_validation_error. Browser persistence requires expect_mock_state after save, reload, then expect_mock_state again. A mock-state assertion uses a literal property path and expected JSON subset; no arbitrary script. Confirmation uses expect_notice to assert a visible nonempty message unless SOURCE mandates exact copy. Visual-only feedback is MANUAL with an actionable procedure. Never invent required errors, exact confirmation text, official facts or real services.',
        'output_contract':'Return {"schema_version":2,"journeys":[{"case_id":"unique stable name","obligation_id":"supplied ID","route":"supplied route","source_quote":"verbatim source evidence","status":"AUTOMATED|MANUAL","scenario":"SUCCESS|VALIDATION_ERROR|STATE|NAVIGATION","reason":"required manual procedure","steps":[{"action":"click|fill|select|check|reload|expect_visible|expect_notice|expect_hidden|expect_text|expect_value|expect_checked|expect_valid|expect_url|expect_invalid|expect_validation_error|expect_mock_state|expect_state_text","selector":"unique CSS except reload/expect_url/expect_mock_state","value":"literal string; boolean for checked; JSON subset for mock state","path":["literal mock keys/indexes for expect_mock_state"],"error_selector":"actual associated custom error when needed","expected_behavior":"source-required assertion outcome"}]}]}. Cover every obligation. Success/negative cases may share obligation_id; case_id is unique. Each automated case has an outcome assertion; at most 100 cases and 30 steps each. Unsupported/external outcomes are MANUAL with required evidence. No scripts/network/real services.'}
    def validate(result):
        from app.services.journey_compiler import compile_journeys
        compiled=compile_journeys(result,source);result.clear();result.update(compiled)
        if result.get('schema_version')!=2:raise ValueError('Return schema_version 2')
        tasks={o['id']:o['description'] for o in obligations}
        for case in result.get('journeys',[]):
            if case.get('obligation_id') in tasks:case['source_task']=tasks[case['obligation_id']]
        bind_linked_source_evidence(result,evidence,source)
        bind_assertions(result,files,source)
        compiled=compile_bound_actions(result,bindings);result.clear();result.update(compiled)
        validate_plan(result,specification,source,allow_partial=True,files=files)
        for _ in range(min(len(result.get('journeys',[])),5)):
            try:
                validate_form_inventory(result,files,specification)
                break
            except ValueError as error:
                from app.services.journey_setup import add_missing_setup
                repaired=add_missing_setup(result,error,source,forms,files,configuration,cache_root,usage,specification=specification)
                # Revalidate the preserved outcomes and all compiled actions.
                bind_assertions(repaired,files,source)
                repaired=compile_bound_actions(repaired,bindings)
                validate_plan(repaired,specification,source,allow_partial=True,files=files)
                result.clear();result.update(repaired)
        validate_form_inventory(result,files,specification)
    payload['output_contract'] += ' You may also return setup_library:[{setup_id,route,source_quote,steps}] and reference setup_id on automated cases. The compiler prepends that source-backed recipe in each fresh case and uses its starting route. Keep only target actions and outcome assertions in case steps; include navigation to the outcome route. Recipes are copied independently, never shared runtime state. Recipe source_quote must be verbatim. Do not invent source requirements.'
    payload['output_contract'] += ' Route must be the exact declared source route. Record parameters belong in a separate query object with literal string values, e.g. query:{"record_id":"supplied fixture ID"}. For detail records prefer actual list navigation. Never paraphrase source quotations; copy from source_evidence. Every expect_url needs a concrete value.'
    payload['source_references']={key+'/source/'+str(i):quote for key,quotes in evidence.items() for i,quote in enumerate(quotes)}
    payload['output_contract'] += ' Prefer source_ref selecting an ID from source_references for each case; the system resolves that exact source quotation. Only references linked to the case obligation_id are allowed.'
    payload['input_literal_protocol']='Inside expect_mock_state values, use {"$input_value":"the exact prior fill/select control_id or selector"} to preserve the entered string, including punctuation. For numeric storage use {"$input_value":"that numeric control","as":"number"}. The compiler resolves only inputs previously entered in this same case. Do not repeat freehand input values with changed punctuation. Source-required transformations may instead use literal expectations plus expected_value_source_quote quoting their explicit rule.'
    payload['output_contract'] += ' Use control_id from ui_bindings.controls instead of inventing a selector for registered elements. Navigation uses {action:"navigate",route:"registered destination"}; the compiler chooses its actual UI link. Record-detail/update prerequisites use {action:"open_record",route:"detail route",record_query:{"registered parameter":["collections","actual collection",0,"registered identity field"]}}; this opens the selected stored record and does NOT prove list navigation. Navigation requirements must click a real list record control and assert its destination. Never use reload for navigation or a generic detail header link to select a record. Preserve source-required assertions after prerequisites.'
    previous=None;rejected_ids=set();accepted_decisions=[]
    for attempt in range(2):
        def validate_targeted(result):
            validate(result)
            if previous is not None:
                from app.services.journey_compiler import merge_targeted_cases
                merge_targeted_cases(previous,result,rejected_ids)
        proposed=checked_request(configuration,'verification',payload,validate_targeted,cache_root,usage,max_attempts=2)
        if previous is not None:
            from app.services.journey_compiler import merge_targeted_cases
            draft=merge_targeted_cases(previous,proposed,rejected_ids)
        else:draft=proposed
        missing=[o for o in obligations if o['id'] not in {c['obligation_id'] for c in draft['journeys']}]
        if missing:
            subset={**specification,'obligations':missing}
            existing={c['case_id'] for c in draft['journeys']}
            def validate_missing(result):
                from app.services.journey_compiler import compile_journeys
                compiled=compile_journeys(result,source);result.clear();result.update(compiled)
                if result.get('schema_version')!=2:raise ValueError('Return schema_version 2')
                bind_linked_source_evidence(result,evidence,source)
                bind_assertions(result,files,source)
                compiled=compile_bound_actions(result,bindings);result.clear();result.update(compiled)
                validate_plan(result,subset,source,files=files);validate_form_inventory(result,files,specification)
                if existing.intersection(c['case_id'] for c in result['journeys']):raise ValueError('Use case IDs distinct from existing_case_ids; append the obligation ID to disambiguate.')
            supplement=checked_request(configuration,'verification',{**payload,'obligations':missing,'existing_case_ids':sorted(existing),
                'reconciliation_instruction':'Provide only cases for every listed omitted obligation. Preserve the source-required outcomes and all prerequisites. Existing cases are retained; choose distinct case IDs.'},validate_missing,cache_root,usage,max_attempts=3)
            draft={**draft,'journeys':draft['journeys']+supplement['journeys'],'coverage_reconciliation':'Added omitted obligations through one targeted source-derived planning stage.'}
        validate_plan(draft,specification,source,files=files)
        review_draft={**draft,'journeys':[c for c in draft['journeys'] if previous is None or c['case_id'] in rejected_ids]}
        keys={c['case_id'] for c in review_draft['journeys']}
        review_source_refs={case['case_id']:case['source_quote'] for case in review_draft['journeys']}
        def review_validate(review):
            compiled=compile_case_reviews(review,review_draft['journeys'],source)
            review.clear();review.update(compiled)
        review=checked_request(configuration,'journey-review',{'source':source,'source_evidence':evidence,'obligations':obligations,'screens':specification['screens'],'test_plan':review_draft,'source_refs':review_source_refs,
            'generated_scalar_protocol':'A {"$generated_scalar":true} expectation is a restricted assertion that the actual runtime-generated field is a nonempty string or finite number. Only compiler-detected generated fields may use it. Required input/state literals stay exact. It does NOT prove a displayed reference or its equality with storage: that source outcome must independently use expect_state_text on the visible element and actual record property. Review source outcome coverage as usual.',
            'mechanical_checks':'Case coverage, supported action bindings and form prerequisites passed. Each case source_task is its assigned obligation description: judge that outcome, using other requirements for genuine prerequisites, rather than substituting another task. Extra navigation AFTER the requested outcome has been asserted does not negate that outcome. Redundant correct cases are permitted and are not source failures. Concrete valid input satisfying the source constraints establishes a submission prerequisite; do not demand a redundant expect_valid step in each positive case. Negative-case coverage is reviewed under its own source obligation. Source fixtures or prior actual mock-state assertions can establish detail field values in fresh storage; do not require users to edit them merely to test reload.',
            'output_contract':'Return {"cases":[{"case_id":"supplied ID","issue_kind":"NONE|SOURCE_OUTCOME|MISSING_PRECONDITION|TEST_OPTIMIZATION","source_ref":"this case_id selects its original source quote; alternatively source_quote copies exact original text for prerequisites","reason":"specific evidence"}]}. The application derives REVISE from SOURCE_OUTCOME/MISSING_PRECONDITION and APPROVE from NONE/TEST_OPTIMIZATION; report concrete gaps, not a redundant aggregate decision. Independently review the TEST PLAN before UI repair. SOURCE, not existing implementation, is the oracle. Each case executes in fresh storage: a source-backed record must be created first when a later view/update/cancel task depends on it and no initial fixture exists. Necessary setup AND assertions proving that setup are allowed, even when their behavior belongs to another source requirement. Do not reject correct creation prerequisites for a display/cancel task or insist that it test the outcome without creating its own record. Judge each case against its assigned source_task, not a different obligation. Navigation after the required outcome was already asserted does not invalidate that outcome. Check prerequisites for successful form submission; valid concrete values satisfy source input constraints without an obligatory redundant expect_valid step. Valid input must not be expected to show an error. State cases assert actual values. Source-required persistence asserts stored data across reload. Confirmation copy must not be invented; runtime-generated references may be verified with expect_state_text against actual mock state. REVISE invented outcomes, genuinely missing prerequisites or persistence tested only through a message. Do not change source expectations to accommodate incorrect UI. Review every case exactly once. Repeated valid source-backed steps and setup assertions are allowed: this review checks correctness, not test optimisation. Unsupported visual/external cases may be manual with an actionable procedure. Preserve coverage of every obligation.'},review_validate,cache_root,usage)
        rejected=[c for c in review['cases'] if c['decision']=='REVISE']
        if not rejected:return {**draft,'oracle_review':{'cases':accepted_decisions+review['cases']},'oracle_status':'APPROVED'}
        accepted_decisions += [c for c in review['cases'] if c['decision']=='APPROVE']
        previous=draft;rejected_ids={c['case_id'] for c in rejected}
        repaired_obligations={c['obligation_id'] for c in draft['journeys'] if c['case_id'] in rejected_ids}
        payload={**payload,'obligations':[o for o in obligations if o['id'] in repaired_obligations],
            'test_plan_corrections':rejected,'previous_test_plan':{**review_draft,'journeys':[c for c in draft['journeys'] if c['case_id'] in rejected_ids]},
            'targeted_repair':'Return ONLY these rejected case IDs: '+', '.join(sorted(rejected_ids))+'. Preserve their source obligation IDs and required outcomes. Accepted cases are retained unchanged by the compiler.'}
    raise ValueError('Independent source review rejected test plan; no UI repair attempted: '+'; '.join(c['reason'] for c in rejected)[:1200])




