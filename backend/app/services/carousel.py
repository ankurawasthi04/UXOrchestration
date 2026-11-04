"""Accessible manual carousel using existing public content and selected assets."""
import html
import json
import re
from app.services.refinement import embedded_pages

CAROUSEL_WORD = r'(?:carousel|carrousel|carosel|carousal|crarousel|carasousel)'


def requests_carousel(feedback):
    return bool(re.search(r'\b(?:add|create|include|insert)\b[^.!?\n]*\b'+CAROUSEL_WORD+r'\b',feedback,re.I))


def simple_carousel_request(feedback):
    return bool(re.fullmatch(r'\s*(?:please\s+)?(?:add|create|include|insert)\s+(?:(?:a|an|the|working|image|banner)\s+)*'+CAROUSEL_WORD+r'(?:\s+(?:at|on|to|in))?\s+(?:the\s+)?home(?:page)?[.!]?\s*',feedback,re.I))


CSS = """
.gov-carousel{margin-bottom:40px;border:1px solid var(--muted,#ddd);border-radius:16px;overflow:hidden}.gov-carousel [data-carousel-slide][hidden]{display:none!important}.gov-carousel .hero{border-radius:0;min-height:360px}.gov-carousel-controls{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;padding:16px 24px;background:var(--surface,white)}.gov-carousel-controls button{width:auto;min-height:44px;display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:8px 14px;cursor:pointer}.gov-carousel-controls button .ui-icon{filter:brightness(0) invert(1)}.gov-carousel-controls [data-carousel-prev] .ui-icon{transform:rotate(180deg)}.gov-carousel-dots{display:flex;gap:12px}.gov-carousel-dots button[aria-pressed=true]{outline:3px solid var(--primary);outline-offset:3px}.gov-carousel-status{font-size:14px}.gov-carousel-controls button:focus-visible{outline:3px solid var(--primary);outline-offset:3px}@media(max-width:700px){.gov-carousel .hero{padding:24px;min-height:0}.gov-carousel-controls{padding:16px;justify-content:center}.gov-carousel-status{width:100%;text-align:center}}
"""

RUNTIME = """
/* Application carousel interaction runtime */
(()=>{if(window.__govCarouselInstalled)return;window.__govCarouselInstalled=true;
function show(root,index){const slides=[...root.querySelectorAll('[data-carousel-slide]')];if(!slides.length)return;const next=(index+slides.length)%slides.length;root.dataset.carouselIndex=String(next);slides.forEach((slide,i)=>{slide.hidden=i!==next;slide.setAttribute('aria-hidden',String(i!==next))});root.querySelectorAll('[data-carousel-to]').forEach(button=>button.setAttribute('aria-pressed',String(Number(button.dataset.carouselTo)===next)));const status=root.querySelector('[data-carousel-status]');if(status)status.textContent=document.documentElement.lang==='hi'?`स्लाइड ${next+1} / ${slides.length}`:`Slide ${next+1} of ${slides.length}`;}
document.addEventListener('click',event=>{const button=event.target.closest('[data-carousel-prev],[data-carousel-next],[data-carousel-to]');if(!button)return;const root=button.closest('[data-carousel]');if(!root)return;event.preventDefault();const current=Number(root.dataset.carouselIndex||0);show(root,button.hasAttribute('data-carousel-to')?Number(button.dataset.carouselTo):current+(button.hasAttribute('data-carousel-next')?1:-1));});
document.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight'].includes(event.key)||event.target.matches('input,textarea,select'))return;const root=event.target.closest('[data-carousel]');if(!root)return;event.preventDefault();show(root,Number(root.dataset.carouselIndex||0)+(event.key==='ArrowRight'?1:-1));});
})();
"""


def carousel_markup(content,assets):
    # Replace incomplete model carousel markup rather than keep nonexistent image references.
    content=re.sub(r'<section\b[^>]*class=["\'][^"\']*\bcarousel\b[^"\']*["\'][^>]*>.*?</section>','',content,flags=re.S|re.I)
    hero=re.search(r'<section\b[^>]*class=["\']hero["\'][^>]*>.*?</section>',content,re.S|re.I)
    cards=re.findall(r'<a\b[^>]*class="service-card"[^>]*href="([^"]+)"[^>]*>.*?<h3>(.*?)</h3>.*?<p>(.*?)</p>.*?</a>',content,re.S)
    if not hero or len(cards)<2:
        raise ValueError('Carousel needs existing homepage hero and at least two public service cards; add approved slide content first')
    personas=[a for a in assets if a.get('category')=='persona']
    arrow=next((a for a in assets if a.get('role')=='arrow'),None)
    icon='<img class="ui-icon" src="'+html.escape(arrow['path'],quote=True)+'" alt="">' if arrow else ''
    slides=[hero[0]]
    for index,(href,title,copy) in enumerate(cards[:2]):
        picture='<img class="hero-persona" src="'+html.escape(personas[index%len(personas)]['path'],quote=True)+'" alt="">' if personas else ''
        slides.append('<section class="hero"><div class="hero-copy"><h2>'+title+'</h2><p>'+copy+'</p><div class="hero-actions"><a class="button-link" href="'+html.escape(href,quote=True)+'">'+title+' '+icon+'</a></div></div><div class="hero-art" aria-hidden="true">'+picture+'</div></section>')
    markup='<section class="gov-carousel" data-carousel data-carousel-index="0" role="region" aria-roledescription="carousel" aria-label="Featured information">'
    for i,slide in enumerate(slides):
        markup+='<div data-carousel-slide role="group" aria-roledescription="slide" aria-label="'+str(i+1)+' of '+str(len(slides))+'" aria-hidden="'+('false' if i==0 else 'true')+'"'+(' hidden' if i else '')+'>'+slide+'</div>'
    markup+='<div class="gov-carousel-controls"><button type="button" data-carousel-prev aria-label="Previous slide">'+icon+' Previous</button><div class="gov-carousel-dots" role="group" aria-label="Choose slide">'+''.join('<button type="button" data-carousel-to="'+str(i)+'" aria-label="Go to slide '+str(i+1)+'" aria-pressed="'+('true' if i==0 else 'false')+'">'+str(i+1)+'</button>' for i in range(len(slides)))+'</div><button type="button" data-carousel-next aria-label="Next slide">Next '+icon+'</button><span class="gov-carousel-status" data-carousel-status role="status" aria-live="polite">Slide 1 of '+str(len(slides))+'</span></div></section>'
    return content[:hero.start()]+markup+content[hero.end():]


def add_home_carousel(files,assets,technology,routes):
    if routes is not None and '/' not in routes:
        raise ValueError('Select the homepage to add its carousel')
    result=dict(files)
    if technology=='REACT':
        entry=next((k for k,v in files.items() if k.endswith(('.jsx','.tsx')) and re.search(r'const pages\s*=',v)),None)
        if not entry:raise ValueError('Carousel refinement requires the existing React page template')
        pages,start,end=embedded_pages(files[entry]);home=next(p for p in pages if p['route']=='/')
        if 'data-carousel-slide' not in home['content']:
            home['content']=carousel_markup(home['content'],assets)
        result[entry]=files[entry][:start]+json.dumps(pages)+files[entry][end:]
        if 'Application carousel interaction runtime' not in result[entry]:result[entry]+='\n'+RUNTIME
    else:
        manifest=json.loads(files['pages.json'])['pages'];path=next(p['path'] for p in manifest if p['route']=='/')
        if 'data-carousel-slide' not in result[path]:result[path]=carousel_markup(result[path],assets)
        if 'app.js' not in result:raise ValueError('Carousel needs the existing application script')
        if 'Application carousel interaction runtime' not in result['app.js']:result['app.js']+='\n'+RUNTIME
    stylesheet=next((k for k in result if k.endswith('.css')),None)
    if not stylesheet:raise ValueError('Carousel needs the existing stylesheet')
    if '.gov-carousel-controls' not in result[stylesheet]:result[stylesheet]+='\n'+CSS
    return result
