"""Source-backed ownership of shared layout and page-body elements."""
import copy
import hashlib
import json
from app.services.production_pipeline import checked_request,bind_source_quote

COLLECTIONS=('sections','fields','controls')

def plan_component_ownership(contract,configuration,cache_root,usage,progress=None):
    result=copy.deepcopy(contract);entries=[]
    for screen in result['screens']:
        screen['element_ownership']=[]
        for collection in COLLECTIONS:
            for index,label in enumerate(screen.get(collection,[])):
                entries.append({'element_ref':'element-'+hashlib.sha256(json.dumps([screen['route'],collection,index,label]).encode()).hexdigest()[:16],'route':screen['route'],'collection':collection,'index':index,'label':label})
    by_route={s['route']:s for s in result['screens']}
    for offset in range(0,len(entries),8):
        batch=entries[offset:offset+8];expected={e['element_ref'] for e in batch}
        ids={i for e in batch for i in by_route[e['route']].get('requirement_ids',[])}
        source=[{k:v for k,v in r.items() if k in ('id','text','kind','routes')} for r in contract.get('requirements',[]) if r['id'] in ids]
        def validate(output):
            assignments=output.get('assignments') if isinstance(output,dict) else None
            if not isinstance(assignments,list) or len(assignments)!=len(expected) or {a.get('element_ref') for a in assignments}!=expected:raise ValueError('Assign every supplied element_ref exactly once')
            for a in assignments:
                if a.get('owner') not in ('SHARED_LAYOUT','PAGE_BODY'):raise ValueError('Use SHARED_LAYOUT or PAGE_BODY')
                if a['owner']=='SHARED_LAYOUT':
                    if a.get('region') not in ('header','nav','footer'):raise ValueError('Shared element needs header, nav or footer region')
                    a['source_quote']=bind_source_quote(contract['source_text'],a.get('source_quote'))
                    a['required_behavior']='Implement the '+a['region']+' component described by the original source: '+a['source_quote']
        output=checked_request(configuration,'layout-planning',{'elements':batch,'source_requirements':source,
            'output_contract':'Return assignments:[{element_ref:exact supplied reference,owner:PAGE_BODY|SHARED_LAYOUT,region:header|nav|footer,source_quote:verbatim source evidence,required_behavior:semantic component requirement}]. Determine ownership from source and user task, never a particular domain or source ID. Shared site identity, navigation and footer belong to shared layout, while a screen for editing/configuring those items has its controls in PAGE_BODY. Do not move forms or screen-specific content to the header. Preserve every planned element. PAGE_BODY needs only reference and owner; uncertain ownership stays PAGE_BODY. A shared abstract section label describes a component; it is not mandatory visible text. Quote source evidence for every SHARED_LAYOUT assignment; never invent approved assets or identity.'},validate,cache_root,usage,progress)
        lookup={a['element_ref']:a for a in output['assignments']}
        for entry in batch:by_route[entry['route']]['element_ownership'].append({**entry,**lookup[entry['element_ref']]})
    result['component_ownership_version']=1
    return result

def page_body_contract(screen):
    result=copy.deepcopy(screen)
    shared={(e['collection'],e['index']) for e in screen.get('element_ownership',[]) if e['owner']=='SHARED_LAYOUT'}
    for collection in COLLECTIONS:result[collection]=[label for index,label in enumerate(screen.get(collection,[])) if (collection,index) not in shared]
    return result

def shared_task_contract(screen):
    return {'route':screen['route'],'scope':'FRONTEND_ONLY','criteria':[{'id':e['element_ref'],'description':e['required_behavior'],'planned_label':e['label'],'source_reference':{'quote':e['source_quote']},'review_scope':'SCREEN_BEHAVIOR','acceptance':'Check the actual shared component semantics and source-required assets/controls, not literal display of this abstract planning label.'} for e in screen.get('element_ownership',[]) if e['owner']=='SHARED_LAYOUT']}

def split_page_shell(markup):
    import re
    match=re.search(r'<main\b[^>]*>.*?</main>',markup,re.I|re.S)
    if not match:raise ValueError('Assembled page needs its main region')
    return markup[:match.start()],match.group(),markup[match.end():]

def apply_shared_patches(markup,patches):
    if not isinstance(patches,list) or not patches:raise ValueError('Shared correction needs concrete unique fragment patches')
    before,main,after=split_page_shell(markup)
    for patch in patches:
        old=patch.get('old');new=patch.get('new')
        if not isinstance(old,str) or not old or not isinstance(new,str) or old==new:raise ValueError('Shared correction needs changed old/new fragments')
        import re
        if re.search(r'<\s*(?:script|style)\b',new,re.I):raise ValueError('Shared correction cannot add scripts or style blocks')
        if before.count(old)+after.count(old)!=1:raise ValueError('Shared correction fragment must match exactly once outside main')
        if before.count(old):before=before.replace(old,new,1)
        else:after=after.replace(old,new,1)
    revised=before+main+after
    if split_page_shell(revised)[1]!=main:raise ValueError('Shared correction must preserve page body')
    if nested_site_landmarks(revised):raise ValueError('Shared correction would create nested site landmarks; patch the existing shell element without wrapping it again')
    return revised


def nested_site_landmarks(markup):
    """Report invalid header/footer/main nesting while allowing nav inside header."""
    from html.parser import HTMLParser
    void={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    landmarks={'header','footer','main'}
    class Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True);self.stack=[];self.errors=[]
        def handle_starttag(self,tag,attrs):
            tag=tag.casefold()
            if tag in landmarks:
                parents=[name for name in self.stack if name in landmarks]
                # A header/footer inside main can be a legitimate article
                # heading/footer; shared patches cannot alter the preserved main.
                if tag=='main' and parents or tag in {'header','footer'} and any(name in {'header','footer'} for name in parents):
                    self.errors.append(tag)
            if tag not in void:self.stack.append(tag)
        def handle_startendtag(self,tag,attrs):
            self.handle_starttag(tag,attrs)
            if tag.casefold() not in void:self.handle_endtag(tag)
        def handle_endtag(self,tag):
            tag=tag.casefold()
            for index in range(len(self.stack)-1,-1,-1):
                if self.stack[index]==tag:
                    del self.stack[index:]
                    break
    parser=Parser();parser.feed(markup);parser.close()
    return parser.errors
