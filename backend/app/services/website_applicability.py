"""Website scope and conditional applicability, separate from conformity."""

def website_applicability(rule, identity, page_count):
    standard=rule.get('standard');ref=rule['reference'];label=rule.get('label','')
    if standard=='gigw':
        # GIGW statements cover websites and apps. Mixed-platform wording does
        # not exclude their website obligations.
        return 'APPLICABLE','GIGW website requirement; feature-specific exceptions still need evaluation.'
    if ref=='C' or ref.startswith('C.'):
        return 'EXCLUDED','DBIM Annexure C governs social-media publishing, not this generated website. Website social links remain covered by website clauses.'
    if ref=='D' or ref.startswith('D.') or (ref=='3.0' and 'D.1.11' in label):
        return 'EXCLUDED','DBIM Annexure D governs mobile applications. Responsive website/mobile-viewport requirements remain included.'
    org=identity.get('organisation_type','')
    if ref=='5.4.1' and org=='central':return 'APPLICABLE','The supplied organisation type is central ministry/department; Header 1 applies.'
    if ref in ('5.4.2','5.4.3') and org=='central':return 'EXCLUDED','Alternative header for other organisation categories. Header 1 (5.4.1) applies to the supplied central ministry/department category.'
    if ref.startswith('A'):
        if org=='central':
            if ref=='A.4.1.1' and page_count>1:return 'EXCLUDED','Single-page ministry layout; generated website is multi-page. A.4.1.2 is retained.'
            if ref=='A.4.1.2' and page_count==1:return 'CONDITIONAL','Confirm whether the intended website is single-page or has missing routes before choosing the homepage variant.'
            return 'APPLICABLE','Ministry/department website annexure applies to the supplied central organisation. Section-level exceptions require review.'
        return 'CONDITIONAL','Ministry/department annexure: confirm organisation category before determining applicability; requirement retained.'
    if ref.startswith('5.2.') or ref in ('5.4.1','5.4.2','5.4.3'):
        return 'CONDITIONAL','Select the applicable identity/header variant using organisation category, emblem entitlement and approved artwork.'
    if ref.startswith(('6.','7.4','7.6','10.6')) or ref=='B':
        return 'CONDITIONAL','Feature/content-dependent website requirement. Confirm the SRS and actual usage; absence in generated output does not establish non-applicability.'
    return 'APPLICABLE','General DBIM digital-platform requirement applies to the website, including responsive mobile views.'

def requires_external_evidence(rule):
    standard=rule.get('standard');ref=rule['reference']
    return (standard=='gigw' and ref.startswith(('5.3.','5.4.'))) or (standard=='dbim' and (ref in ('6.1.3','7.3','7.4.4') or ref=='E'))
