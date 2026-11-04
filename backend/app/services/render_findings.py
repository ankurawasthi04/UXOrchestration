"""Convert measured evidence to bounded source-clause subchecks."""
import re


def measured_findings(result,rules,tokens,mode):
    findings=[]
    wcag={}
    for r in rules.values():
        if r.get('standard')=='gigw':
            match=re.search(r'Reference:\s*WCAG[^\n]*?(\d\.\d\.\d)',r['text'])
            if match:wcag['wcag'+match[1].replace('.','')]=r['reference']
    def add(standard,ref,page,viewport,title,status,expected,observed,suggestion,elements=None):
        findings.append({'standard':standard,'clause':ref,'page':page,'viewport':viewport,'title':title+' · '+viewport,'status':status,'expected':expected,'observed':observed,'suggestion':suggestion,'elements':elements or [],'method':'Rendered Chromium measurement','base_title':title})
    def rgb_hex(value):
        nums=re.findall(r'[\d.]+',value or '')
        if len(nums)<3 or (len(nums)>3 and float(nums[3])<1):return None
        return '#'+''.join(f'{int(float(n)):02X}' for n in nums[:3])
    group=next((g for g in tokens['primary_palettes'].values() if result.get('theme_primary') in g),[])
    allowed=set(group)|{t['hex'].upper() for t in tokens.get('functional_colours',[]) if t.get('hex')}
    for test in result.get('results',[]):
        page=test['page'];view=test['viewport'];s=test['snapshot']
        for probe in test.get('layout_probes',[]):
            ref={'Text spacing':'5.2.19','Text resize 200 percent':'5.2.15','Stylesheet disabled':'5.1.16','A4 print layout':'5.1.20'}[probe['name']]
            suspicious=(len(probe.get('clipped',[]))>probe.get('baseline_clipped_count',0) or probe.get('new_horizontal_overflow') or probe.get('overflow') or not probe.get('text_preserved',True) or not probe.get('visible_controls_preserved',True))
            add('GIGW',ref,page,view,probe['name']+' layout probe','MANUAL_REVIEW' if suspicious else 'PASSED',
                'Retain content and usable controls in the tested layout state.',
                str({k:v for k,v in probe.items() if k not in ('name','clipped')})+'. Candidate clipping count: '+str(len(probe.get('clipped',[]))),
                'Review the measured candidates in this state, fix unintended clipping or lost controls, and verify interactions and source exceptions.',probe.get('clipped',[]))
        add('GIGW','5.2.17',page,view,'Horizontal reflow','NON_COMPLIANT' if s['overflow'] else 'PASSED','Content reflows without horizontal page scrolling; source exceptions must be reviewed.',f'Document width {s["documentWidth"]}px; viewport {s["viewport"]}px.','Remove unintended fixed widths/overflow. Review essential two-dimensional-content exceptions.')
        broken=[i for i in s['images'] if not i['loaded']]
        add('DBIM' if mode=='DBIM' else 'GIGW','6.1.1' if mode=='DBIM' else '5.1.18',page,view,'Rendered image loading','NON_COMPLIANT' if broken else 'PASSED','Referenced visible images load successfully.',f'{len(s["images"])} visible images; {len(broken)} broken. This is a resource check, not all imagery requirements.','Correct image paths, supply the files and preserve approved assets.',broken)
        if mode=='DBIM' and view in ('desktop','mobile','reflow'):
            platform='desktop' if view=='desktop' else 'mobile';ref='4.3.1' if platform=='desktop' else '4.3.2'
            sizes=[t['size_px'] for t in tokens['typography'] if t['platform']==platform]
            expected={'H1':sizes[0],'H2':sizes[1],'H3':sizes[2]}
            bad=[{**h,'expected_px':expected[h['tag']]} for h in s['headings'] if abs(h['size']-expected[h['tag']])>0.5]
            add('DBIM',ref,page,view,'Desktop typography sizes' if platform=='desktop' else 'Mobile typography sizes','NON_COMPLIANT' if bad else 'PASSED',f'Visible h1/h2/h3: {expected["H1"]}/{expected["H2"]}/{expected["H3"]}px.',f'{len(s["headings"])} visible headings measured; {len(bad)} differ from the source heading scale. Semantic role/weight review remains required.','Apply the source heading sizes at this viewport, reviewing semantic headings.',bad)
            paragraphs=[p for p in s['paragraphs'] if not any(abs(p['size']-value)<0.5 for value in sizes[3:])]
            add('DBIM',ref,page,view,'Paragraph type scale','MANUAL_REVIEW' if paragraphs else 'PASSED','Use the source paragraph/small-text scale for each semantic text role.',f'Allowed paragraph/small-text sizes: {sizes[3:]}; {len(paragraphs)} paragraph elements use other sizes. Their intended semantic roles require review.','Assign the correct source text role and size.',paragraphs)
        if mode=='DBIM' and group:
            mismatches=[];seen=set()
            for color in s.get('colors',[]):
                value=rgb_hex(color['value']);key=(color['selector'],color['property'],value)
                if value and value not in allowed and key not in seen:
                    seen.add(key);mismatches.append({**color,'hex':value})
            add('DBIM','2.1',page,view,'Rendered solid UI colors','NON_COMPLIANT' if mismatches else 'PASSED','Rendered solid text/background colors use the selected group or functional tokens.',f'{len(mismatches)} distinct selector/color combinations outside the selected tokens. Gradients, imagery and functional context need separate review.','Use permitted colors and verify functional color context.',mismatches[:30])
            footer=rgb_hex(s.get('footerColor'))
            add('DBIM','5.6',page,view,'Rendered footer background','PASSED' if footer==group[0] else 'NON_COMPLIANT','Footer uses the darkest shade of the selected primary group: '+group[0]+'.','Computed footer background: '+str(footer)+'.','Apply the darkest selected primary shade to the footer.',[{'selector':'footer','observed':footer,'expected':group[0]}])
        # axe results are checks with limited scope; passes never certify full WCAG/GIGW clauses.
        for a in test.get('axe',[]):
            refs={wcag[tag] for tag in a['tags'] if tag in wcag}
            for ref in refs:
                status={'violations':'NON_COMPLIANT','passes':'PASSED','incomplete':'MANUAL_REVIEW','inapplicable':'NOT_APPLICABLE'}[a['kind']]
                add('GIGW',ref,page,view,'Accessibility: '+a['help'],status,'Meet '+a['help']+' in the cited GIGW clause.',f'axe-core {a["id"]}: {a["kind"]}; {a["count"]} elements evaluated. Automated rule scope only.','Correct the reported elements; review incomplete checks and alternate states.',a['nodes'])
        for interaction in test.get('interactions',[]):
            ref='5.4.10' if 'Language' in interaction['control'] else '5.2.21'
            add('GIGW',ref,page,view,interaction['control'],'PASSED' if interaction['passed'] else 'NON_COMPLIANT','The tested control responds to its stated UI action.',interaction['observed'],'Repair this control and verify its accessibility and all interaction states.')
        samples=test.get('focus_samples',[])
        moved=len({(x['tag'],x['label']) for x in samples if x['tag']!='BODY'})>1
        add('GIGW','5.2.21',page,view,'Sampled Tab navigation','PASSED' if moved else 'MANUAL_REVIEW','Keyboard focus moves through interactive controls.',f'{len(samples)} Tab presses sampled; focus movement detected: {moved}. Full keyboard behavior is not established.','Review all controls, focus order and keyboard interactions.',samples)
        if test.get('console_errors'):
            add('GIGW','5.2.49',page,view,'Runtime exceptions','MANUAL_REVIEW','Interactive pages should operate without uncaught runtime errors.',' | '.join(test['console_errors']),'Inspect the runtime exceptions and repair affected components.')
    for error in result.get('errors',[]):
        add('GIGW','5.1.13',error['page'],error['viewport'],'Page test could not complete','NOT_CHECKED','The generated page can be loaded and tested.',error['error'],'Fix loading/test errors and rerun validation.')
    return findings
