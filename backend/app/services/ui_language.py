"""Translate authored interface copy; never translate/invent organisation facts."""
import json

HINDI_UI = {
    'Home':'मुखपृष्ठ', 'Application':'आवेदन', 'Profile':'प्रोफ़ाइल', 'Contact':'संपर्क', 'Login':'लॉगिन',
    'Services':'सेवाएँ', 'About':'परिचय', 'Help':'सहायता', 'Feedback':'प्रतिक्रिया',
    'Website Policies':'वेबसाइट नीतियाँ', 'Privacy Policy':'गोपनीयता नीति', 'Terms of Use':'उपयोग की शर्तें',
    'Hyperlink Policy':'हाइपरलिंक नीति', 'Copyright Policy':'कॉपीराइट नीति', 'Sitemap':'साइटमैप',
    'Related Links':'संबंधित लिंक', 'Explore':'देखें', 'Support':'सहायता', 'Policies':'नीतियाँ',
    'Skip to content':'मुख्य सामग्री पर जाएँ', 'Menu':'मेनू', 'Search':'खोजें',
    'Search this portal':'इस पोर्टल पर खोजें', 'Name':'नाम', 'Email':'ईमेल', 'Details':'विवरण',
    'Continue':'आगे बढ़ें', 'Your feedback':'आपकी प्रतिक्रिया', 'Share your feedback':'अपनी प्रतिक्रिया दें',
    'Sign in':'साइन इन करें', 'Email address':'ईमेल पता', 'Password':'पासवर्ड',
    'Decrease text size':'अक्षर का आकार घटाएँ', 'Reset text size':'अक्षर का आकार रीसेट करें',
    'Increase text size':'अक्षर का आकार बढ़ाएँ', 'Before you begin':'शुरू करने से पहले',
    'Enter your information':'अपनी जानकारी भरें', 'Review your details':'अपने विवरण जाँचें',
    'Check your details carefully before continuing.':'आगे बढ़ने से पहले अपने विवरण ध्यान से जाँचें।',
    'Need help?':'सहायता चाहिए?', 'Get help':'सहायता लें', 'View details':'विवरण देखें',
    'Start application':'आवेदन शुरू करें', 'Explore services':'सेवाएँ देखें', 'Contact us':'हमसे संपर्क करें',
    'How can we help?':'हम आपकी कैसे सहायता कर सकते हैं?', 'YOUR SERVICE PORTAL':'आपका सेवा पोर्टल',
    'Access services.':'सेवाओं का उपयोग करें।', 'Find your next step.':'अपना अगला कदम चुनें।',
    'START HERE':'यहाँ से शुरू करें', 'What would you like to do?':'आप क्या करना चाहते हैं?',
    'PEOPLE & SERVICES':'लोग और सेवाएँ', 'Find information for you':'अपने लिए जानकारी खोजें',
    'A little help goes a long way':'सहायता से आपका काम आसान होता है',
    'Finding information':'जानकारी खोजना', 'Accessibility':'सुगम्यता',
    'SERVICES':'सेवाएँ', 'Find your next step':'अपना अगला कदम चुनें',
    'Need help choosing?':'चुनने में सहायता चाहिए?', 'No pages found.':'कोई पृष्ठ नहीं मिला।',
    'This service is currently unavailable. Please try again later.':'यह सेवा अभी उपलब्ध नहीं है। कृपया बाद में फिर प्रयास करें।',
}


def language_script() -> str:
    # A fresh React route starts in English markup. URL state also works in the
    # sandboxed iframe, where localStorage may be inaccessible.
    return """(()=>{
const dictionary=__DICTIONARY__;
const uiLocale=new URLSearchParams(location.search).get('ui_lang')==='hi'?'hi':'en';
const translate=locale=>{
 document.documentElement.lang=locale;document.documentElement.dataset.uiLocale=locale;
 document.querySelectorAll('header,main,footer').forEach(e=>e.lang='en');
 document.querySelectorAll('[data-ui-copy]').forEach(e=>{e.textContent=locale==='hi'?dictionary[e.dataset.uiCopy]:e.dataset.uiCopy;e.lang=locale});
 const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);const nodes=[];while(walker.nextNode())nodes.push(walker.currentNode);
 nodes.forEach(node=>{const parent=node.parentElement;if(!parent||parent.closest('script,style,textarea,select,[data-ui-copy],.language-control,.brand-title,.footer-brand,[data-untranslated]'))return;const original=node.textContent.trim();if(!dictionary[original])return;const span=document.createElement('span');span.dataset.uiCopy=original;span.lang=locale;span.textContent=locale==='hi'?dictionary[original]:original;node.replaceWith(span)});
 document.querySelectorAll('[placeholder],[aria-label]').forEach(e=>{for(const attribute of ['placeholder','aria-label']){const key='ui'+attribute.replace('-','');const original=e.dataset[key]||e.getAttribute(attribute);if(original&&dictionary[original]){e.dataset[key]=original;e.setAttribute(attribute,locale==='hi'?dictionary[original]:original)}}});
 document.querySelectorAll('[data-language]').forEach(e=>e.value=locale);
 document.querySelectorAll('[data-language-note]').forEach(e=>e.hidden=locale!=='hi');
 document.querySelectorAll('a[href]').forEach(a=>{const raw=a.getAttribute('href');if(raw==='#main'||!raw||/^(https?:|mailto:|tel:)/.test(raw))return;if(!raw.startsWith('#/')&&!/\\.html(?:[?#]|$)/.test(raw))return;const target=new URL(raw,location.href);if(locale==='hi')target.searchParams.set('ui_lang','hi');else target.searchParams.delete('ui_lang');a.setAttribute('href',target.pathname+target.search+target.hash)});
};
translate(uiLocale);
document.querySelectorAll('[data-language]').forEach(select=>select.onchange=()=>{const locale=select.value==='hi'?'hi':'en';const target=new URL(location.href);if(locale==='hi')target.searchParams.set('ui_lang','hi');else target.searchParams.delete('ui_lang');try{history.replaceState(null,'',target)}catch(error){location.href=target.href;return}translate(locale)});
})();""".replace('__DICTIONARY__', json.dumps(HINDI_UI, ensure_ascii=False))


def language_report() -> dict:
    return {'supported_interface_locales':['en','hi'], 'translation_scope':'Authored interface labels only',
            'official_hindi_identity':'NOT_PROVIDED', 'approved_page_translations':'NOT_PROVIDED',
            'status':'PARTIAL_TRANSLATION_REVIEW_REQUIRED',
            'notes':['Untranslated identity and page content remain marked as English.',
                     'Hindi interface wording and regional font coverage require review; this is not a complete Hindi website.']}
