"""User-facing actions derived from evidence, never from inferred conformity."""
import hashlib
import re
from html import unescape


def capture_action_baseline(state, technology, mode):
    from app.services.compatibility import compatibility_report
    report=compatibility_report(state,technology,mode)
    plan=report['action_plan']
    fields=('id','title','category','pages','viewports','references','check_keys','instructions','observed','correction','location','feedback','source_links')
    return {'source_fingerprint':report['source_fingerprint'],
            'issues':[{k:g[k] for k in fields if k in g} for g in plan['issues']+plan['resolved_issues']]}


def build_action_plan(findings, checklist, state, fingerprint, runtime_complete):
    groups={}
    for f in findings:
        if f['status'] not in ('MISSING','NON_COMPLIANT'): continue
        title=f['title'].split(' · ')[0]
        family='heading-size' if title in ('Desktop typography sizes','Mobile typography sizes') else f['standard']+':'+f['clause']+':'+title
        group=groups.setdefault(family,{'id':hashlib.sha256(family.encode()).hexdigest()[:16], 'title':title,
            'category':'UI_FIX','pages':[],'viewports':[],'references':[],'measurements':[],
            'check_keys':[],'instructions':[],'observed':f['observed'],'correction':f['suggestion'],
            'source_links':[]})
        for key,value in [('pages',f['page']),('viewports',f.get('viewport','source')),
                          ('references',f['standard']+' '+f['clause']),('check_keys',[f['standard'],f['clause'],title])]:
            if value not in group[key]:group[key].append(value)
        link={'label':f['standard']+' '+f['clause'],'url':f['source_url']}
        if link not in group['source_links']:group['source_links'].append(link)
        for e in f.get('elements',[]):
            row={**e,'viewport':f.get('viewport','source')}
            if row not in group['measurements']:group['measurements'].append(row)
        if family=='heading-size':
            group['title']='Headings use the wrong text size'
            group['observed']='The measured headings differ from the DBIM text-size scale.'
            group['correction']='Set the affected headings to the required sizes shown below, keeping their text and heading roles.'
            for e in f.get('elements',[]):
                platform='Desktop' if f.get('viewport')=='desktop' else 'Mobile / narrow screens'
                step=f'{platform}: change “{e.get("text",e.get("tag","heading"))}” from {e.get("size")}px to {e.get("expected_px")}px.'
                if step not in group['instructions']:group['instructions'].append(step)
        elif title=='Footer: last updated information':
            group.update(title='Last-updated information is missing',category='PROVIDE_INFORMATION',
                observed='The footer does not show when the page content was last updated.',
                correction='Provide the actual content-update date for each affected page, then display it in the footer. Do not use today’s date unless the content was actually updated today.')
        elif f['standard']=='GIGW' and f['clause']=='5.2.36':
            group.update(title='Button labels do not match their accessible names',
                observed='Some visible button text is missing from the name read by assistive technology.',
                correction='Include the visible button text in its accessible name, together with its purpose. Keep translated labels consistent.')
            for e in f.get('elements',[]):
                html=e.get('html','');label=re.search(r'aria-label=["\']([^"\']+)',html)
                visible=unescape(re.sub('<[^>]+>','',html)).strip()
                if label and visible:
                    step=f'For “{visible}”, change the accessible name from “{unescape(label[1])}” to include “{visible}”, for example “{visible} {unescape(label[1])}”.'
                    if step not in group['instructions']:group['instructions'].append(step)
        elif title=='Horizontal reflow':
            group.update(title='Content needs horizontal scrolling',correction='Remove unintended fixed widths or overflowing content at the affected screen sizes. Review essential table/map exceptions before changing them.')
        elif title=='Rendered image loading':
            group.update(title='Images are not loading',correction='Supply the missing image files or correct their paths. Preserve approved logos and artwork.')
        elif title=='Rendered footer background':
            group.update(title='Footer uses the wrong background colour')
            for e in f.get('elements',[]):
                step=f'Change footer background from {e.get("observed")} to {e.get("expected")}.'
                if step not in group['instructions']:group['instructions'].append(step)
        elif title=='Rendered solid UI colors':
            group.update(title='Some UI colours are outside the selected palette')
        elif title.startswith('Footer: '):
            group['title']=title.replace('Footer: ','The footer is missing ')
    baseline=state.get('compatibility_baseline',{})
    previous={g['id']:g for g in baseline.get('issues',[])}
    issues=list(groups.values())
    for g in issues:
        if g['id']==hashlib.sha256(b'heading-size').hexdigest()[:16]:
            texts={e.get('text') for e in g['measurements'] if e.get('text')}
            source='\n'.join(state.get('generated_files',{}).values())
            footer_blocks=re.findall(r'<footer\b[^>]*>(.*?)</footer>',source,re.S|re.I)
            outside=re.sub(r'<footer\b[^>]*>.*?</footer>','',source,flags=re.S|re.I)
            outside_headings=re.findall(r'<h[123]\b[^>]*>.*?</h[123]>',outside,re.S|re.I)
            if texts and all(any(text in block for block in footer_blocks) and not any(text in h for h in outside_headings) for text in texts):
                g['title']='Footer headings use the wrong text size'
                g['correction']='Change only the affected footer headings to the sizes shown below. Preserve other headings, content and interactions.'
        g['status']='RECHECKED' if runtime_complete and g['id'] in previous else 'UPDATED' if g['id'] in previous and baseline.get('source_fingerprint')!=fingerprint else 'OPEN'
        g['location']='All generated pages' if '*' in g['pages'] else f'{len(g["pages"])} affected pages'
        g['feedback']='\n'.join([g['correction'],*g['instructions'],'Affected routes: '+', '.join(g['pages']),
            *(['Affected screen sizes: '+', '.join(v for v in g['viewports'] if v != 'source')] if any(v != 'source' for v in g['viewports']) else []),'Preserve other content, approved identity assets and interactions.'])
    resolved=[]
    for old in previous.values():
        if old['id'] in {g['id'] for g in issues}:continue
        # Absence of a failure is insufficient: require current positive evidence
        # for every old named check on each previously affected route.
        cleared=runtime_complete and bool(old.get('check_keys'))
        for standard,ref,title in old.get('check_keys',[]):
            matching=[f for f in findings if f['standard']==standard and f['clause']==ref and f['title'].split(' · ')[0]==title and f['page'] in old['pages']]
            covered={f['page'] for f in matching}
            cleared=cleared and bool(matching) and set(old['pages'])<=covered and all(f['status'] in ('PASSED','NOT_APPLICABLE') for f in matching)
        resolved.append({**old,'status':'RESOLVED' if cleared else 'AWAITING_RECHECK',
                         'resolution_note':'Previous detected issue cleared by the named checks; full clause review remains required.' if cleared else 'The previous failure is no longer listed, but sufficient passing evidence is unavailable. Recheck or complete the manual review.'})
    if state.get('rendered_validation',{}).get('status')=='RUNNING':
        # Keep prior findings visible while the replacement result is pending.
        # They are explicitly labelled as being rechecked, not newly verified.
        for old in previous.values():
            if old['id'] not in {g['id'] for g in issues}:issues.append({**old,'status':'RECHECKING'})
        for g in issues:g['status']='RECHECKING'
        resolved=[]
    queues={'PROVIDE_INFORMATION':[],'MANUAL_REVIEW':[],'CHECK_UNAVAILABLE':[]}
    for e in checklist['entries']:
        if not e['manual_review_required']:continue
        category='PROVIDE_INFORMATION' if e['external_evidence_required'] else 'CHECK_UNAVAILABLE' if e['automation_gap'] or e['automation_coverage']=='AVAILABLE_NOT_EXECUTED' else 'MANUAL_REVIEW'
        queues[category].append({'id':e['id'],'title':e['title'],'standard':e['standard'],'clause':e['clause'],
            'action':e['review_steps'][1],'evidence':e['evidence_required'],'owner':e['review_owner'],
            'limitation':e['automation_limit'],'source_url':e['source_url'],
            'observed_candidates':[{'page':f['page'],'viewport':f.get('viewport','source'),'check':f['title'],'observed':f['observed'],
                'action':f['suggestion'],'elements':f.get('elements',[])} for f in findings if f['standard']==e['standard'] and f['clause']==e['clause'] and f['status']=='MANUAL_REVIEW']})
    return {'issues':issues,'resolved_issues':resolved,'review_queues':queues,
            'detected_problem_count':len(issues),'ui_fix_count':sum(g['category']=='UI_FIX' for g in issues),
            'information_issue_count':sum(g['category']=='PROVIDE_INFORMATION' for g in issues),
            'source_fingerprint':fingerprint,'full_compatibility_verified':False}
