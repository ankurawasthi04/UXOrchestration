const $ = (selector, root = document) => root.querySelector(selector);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const readData = async () => {
  try {
    const response = await fetch('./data.json');
    if (!response.ok) throw new Error('Content file not available');
    return await response.json();
  } catch {
    document.querySelector('main').innerHTML = '<section class="section"><h1>Sample content could not be loaded</h1><p>Serve this folder over HTTP so the sample can read its content file.</p></section>';
    return null;
  }
};

function render(data) {
  document.title = `${data.organisation} — ministry homepage sample`;
  document.querySelectorAll('[data-bind="organisation"]').forEach(node => node.textContent = data.organisation);
  const nav = $('#primary-navigation');
  nav.innerHTML = data.navigation.map((item, index) => `<a href="${escapeHtml(item.href)}"${index === 0 ? ' aria-current="page"' : ''}>${escapeHtml(item.label)}</a>`).join('');
  $('#footer-explore').innerHTML = data.navigation.slice(0, 5).map(item => `<a href="${escapeHtml(item.href)}">${escapeHtml(item.label)}</a>`).join('');
  $('#footer-ownership').textContent = data.identity_footer;

  const slides = Array.isArray(data.slides) ? data.slides : [];
  let currentSlide = 0;
  let timer = null;
  const showSlide = index => {
    if (!slides.length) return;
    currentSlide = (index + slides.length) % slides.length;
    const slide = slides[currentSlide];
    $('#hero-copy').innerHTML = `<p class="eyebrow">${escapeHtml(slide.eyebrow)}</p><h1>${escapeHtml(slide.title)}</h1><p>${escapeHtml(slide.text)}</p><div class="hero-actions"><a class="button-link" href="${escapeHtml(slide.href)}">${escapeHtml(slide.action)} <svg viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-arrow-right"></use></svg></a><a class="text-link" href="#about">About this ministry</a></div>`;
    $('#slide-count').textContent = `${currentSlide + 1} of ${slides.length}`;
    $('#slide-dots').innerHTML = slides.map((item, dot) => `<button type="button" aria-label="Show slide ${dot + 1}" aria-current="${dot === currentSlide}" data-slide="${dot}">${dot + 1}</button>`).join('');
  };
  showSlide(0);
  const slidePlay = $('#slide-play');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reducedMotion) {
    slidePlay.disabled = true;
    slidePlay.textContent = 'Automatic playback disabled';
    slidePlay.title = 'Use the slide navigation controls to change slides';
  }
  $('#slide-prev').addEventListener('click', () => showSlide(currentSlide - 1));
  $('#slide-next').addEventListener('click', () => showSlide(currentSlide + 1));
  $('#slide-dots').addEventListener('click', event => {
    const button = event.target.closest('[data-slide]');
    if (button) showSlide(Number(button.dataset.slide));
  });
  $('#slide-play').addEventListener('click', event => {
    const button = event.currentTarget;
    const playing = button.getAttribute('aria-pressed') !== 'true';
    button.setAttribute('aria-pressed', String(playing));
    button.textContent = playing ? 'Pause slides' : 'Play slides';
    clearInterval(timer);
    timer = playing && !reducedMotion ? setInterval(() => showSlide(currentSlide + 1), 7000) : null;
  });

  $('#announcement-copy').textContent = data.announcement;
  $('#about-copy').textContent = data.about;
  const leadership = Array.isArray(data.leadership) ? data.leadership : [];
  if (leadership.length) {
    $('#leadership').hidden = false;
    $('#leadership-grid').innerHTML = leadership.map(profile => `<article class="leadership-card"><span class="leadership-portrait"><svg viewBox="0 0 48 48" aria-hidden="true"><use href="#icon-person"></use></svg></span><div><strong>${escapeHtml(profile.name)}</strong><span>${escapeHtml(profile.role)}</span>${profile.profile_route ? `<a href="${escapeHtml(profile.profile_route)}">Profile details</a>` : ''}</div></article>`).join('');
  }
  if (data.event) {
    $('#event-feature').hidden = false;
    $('#event-title').textContent = data.event.title;
    $('#event-copy').textContent = data.event.summary;
    $('#event-link').href = data.event.href || '#';
  }
  const tablist = $('#offering-tabs');
  const panel = $('#offering-panel');
  const offerings = Array.isArray(data.offerings) ? data.offerings : [];
  const renderOffering = active => {
    const group = offerings[active];
    if (!group) return;
    [...tablist.querySelectorAll('[role=tab]')].forEach((tab, index) => {
      const selected = index === active;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
    });
    panel.setAttribute('aria-labelledby', `tab-${group.id}`);
    panel.innerHTML = group.items.map(item => `<article class="offering-card"><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.text)}</p><a href="${escapeHtml(item.href)}">View information</a></article>`).join('');
  };
  tablist.innerHTML = offerings.map((group, index) => `<button role="tab" id="tab-${escapeHtml(group.id)}" aria-controls="offering-panel" aria-selected="${index === 0}" tabindex="${index === 0 ? 0 : -1}" type="button">${escapeHtml(group.label)}</button>`).join('');
  tablist.addEventListener('click', event => {
    const tab = event.target.closest('[role=tab]');
    if (tab) renderOffering([...tablist.querySelectorAll('[role=tab]')].indexOf(tab));
  });
  tablist.addEventListener('keydown', event => {
    const tabs = [...tablist.querySelectorAll('[role=tab]')];
    const index = tabs.indexOf(document.activeElement);
    const next = event.key === 'ArrowRight' ? (index + 1) % tabs.length : event.key === 'ArrowLeft' ? (index - 1 + tabs.length) % tabs.length : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : -1;
    if (next >= 0) { event.preventDefault(); tabs[next].focus(); tabs[next].click(); }
  });
  renderOffering(0);

  $('#updates-list').innerHTML = data.updates.map(item => `<article class="update-card"><span class="update-type">${escapeHtml(item.type)}</span><h3><a href="${escapeHtml(item.href)}">${escapeHtml(item.title)}</a></h3><div class="update-meta"><span>${item.date ? `Content date: ${escapeHtml(item.date)}` : 'Content date not supplied'}</span><span>${escapeHtml(item.file || 'File details not supplied')}</span></div></article>`).join('');
  const documents = Array.isArray(data.recent_documents) ? data.recent_documents : [];
  if (documents.length) {
    $('#recent-documents').hidden = false;
    const groups = [...new Set(documents.map(item => item.category))];
    $('#document-groups').innerHTML = groups.map(category => `<section class="document-group"><h3>${escapeHtml(category)}</h3>${documents.filter(item => item.category === category).map(item => `<a href="${escapeHtml(item.href)}">${escapeHtml(item.title)}</a><span class="update-meta">${item.date ? escapeHtml(item.date) : 'Date not supplied'} · ${escapeHtml(item.file || 'File details not supplied')}</span>`).join('')}</section>`).join('');
  }
  const personaIcons = { person:'icon-person', building:'icon-building', document:'icon-document', shield:'icon-shield' };
  $('#persona-grid').innerHTML = data.personas.map(persona => `<a class="persona-card" href="${escapeHtml(persona.href || '#important-links')}"><span class="persona-icon"><svg viewBox="0 0 48 48" aria-hidden="true"><use href="#${personaIcons[persona.icon] || 'icon-person'}"></use></svg></span><span><strong>${escapeHtml(persona.title)}</strong><span>${escapeHtml(persona.text)}</span></span></a>`).join('');
  $('#important-grid').innerHTML = data.important_links.map(link => `<a class="important-card" href="${escapeHtml(link.href)}"><span>${escapeHtml(link.label)}</span><svg viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-arrow-right"></use></svg></a>`).join('');
  const socialLinks = Array.isArray(data.social_links) ? data.social_links : [];
  if (socialLinks.length) {
    $('#social-media').hidden = false;
    $('#social-grid').innerHTML = socialLinks.map(item => `<a class="social-link" href="${escapeHtml(item.href)}"><strong>${escapeHtml(item.platform)}</strong>${escapeHtml(item.label)}</a>`).join('');
  }
  $('#updated-date').textContent = data.page_content_updated ? `Page content updated: ${data.page_content_updated}` : 'Page content update date not supplied';

  const menuButton = $('#menu-toggle');
  menuButton.addEventListener('click', () => {
    const open = menuButton.getAttribute('aria-expanded') !== 'true';
    menuButton.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('is-open', open);
  });
  nav.addEventListener('click', event => {
    if (event.target.closest('a') && matchMedia('(max-width: 650px)').matches) {
      nav.classList.remove('is-open');
      menuButton.setAttribute('aria-expanded', 'false');
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && nav.classList.contains('is-open')) {
      nav.classList.remove('is-open'); menuButton.setAttribute('aria-expanded', 'false'); menuButton.focus();
    }
  });

  const accessibilityButton = $('#accessibility-toggle');
  const accessibilityPanel = $('#accessibility-panel');
  accessibilityButton.addEventListener('click', () => {
    const open = accessibilityButton.getAttribute('aria-expanded') !== 'true';
    accessibilityButton.setAttribute('aria-expanded', String(open));
    accessibilityPanel.hidden = !open;
  });
  let textScale = 1;
  accessibilityPanel.addEventListener('click', event => {
    const action = event.target.closest('[data-size]')?.dataset.size;
    if (!action) return;
    textScale = action === 'reset' ? 1 : Math.max(.9, Math.min(1.2, textScale + (action === 'up' ? .05 : -.05)));
    document.documentElement.style.setProperty('--sample-text-scale', String(textScale));
  });

  const searchable = [
    ...data.navigation.map(item => ({ title:item.label, href:item.href, text:item.label })),
    ...data.slides.map(item => ({ title:item.title, href:item.href, text:`${item.title} ${item.text}` })),
    ...data.offerings.flatMap(group => group.items.map(item => ({ title:item.title, href:item.href, text:`${group.label} ${item.title} ${item.text}` }))),
    ...data.updates.map(item => ({ title:item.title, href:item.href, text:`${item.type} ${item.title}` })),
    ...data.important_links.map(item => ({ title:item.label, href:item.href, text:item.label }))
  ];
  const searchForm = $('#site-search');
  searchForm.addEventListener('submit', event => {
    event.preventDefault();
    const query = $('#search-query').value.trim().toLocaleLowerCase();
    const resultPanel = $('#search-results');
    resultPanel.hidden = false;
    if (!query) { resultPanel.innerHTML = '<strong>Enter a word or phrase to search this sample.</strong>'; return; }
    const results = searchable.filter(item => item.text.toLocaleLowerCase().includes(query));
    resultPanel.innerHTML = results.length ? `<strong>${results.length} sample result${results.length === 1 ? '' : 's'} for “${escapeHtml(query)}”</strong><ul>${results.map(item => `<li><a href="${escapeHtml(item.href)}">${escapeHtml(item.title)}</a></li>`).join('')}</ul>` : `<strong>No sample results for “${escapeHtml(query)}”. Try another phrase.</strong>`;
  });

  const cookieBanner = $('#cookie-banner');
  if (data.cookie_consent_required && !localStorage.getItem('dbim-sample-cookie-choice')) cookieBanner.hidden = false;
  $('#cookie-settings').addEventListener('click', () => { $('#cookie-options').hidden = !$('#cookie-options').hidden; });
  const saveCookieChoice = choice => { localStorage.setItem('dbim-sample-cookie-choice', choice); cookieBanner.hidden = true; };
  $('#cookie-decline').addEventListener('click', () => saveCookieChoice('necessary-only'));
  $('#cookie-accept').addEventListener('click', () => saveCookieChoice('all'));
  $('#cookie-save').addEventListener('click', () => saveCookieChoice($('#optional-cookies').checked ? 'optional-enabled' : 'necessary-only'));
}

readData().then(data => { if (data) render(data); });
