(() => {
  'use strict';
  const D = window.MovieDemoData;
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const state = {
    city: localStorage.getItem('reelhouse-city') || 'New Delhi', filter: 'all', language: 'all', format: 'all', cinemaFilter: 'all', search: '',
    movieId: 'monsoon', dateIndex: 0, show: null, selectedSeats: [], holdSeconds: 480, timerId: null,
    holdActive: false, promo: null, outcome: 'success', selectedAdmin: 'overview', adminRole: 'Cinema Manager',
    bookingFilter: 'all', authMode: 'signin', supportCategory: 'Booking issue', bookings: null, adminRows: null
  };
  state.bookings = JSON.parse(localStorage.getItem('reelhouse-bookings') || 'null') || [
    { ref:'RH-8K4P2D', movie:'The Monsoon Letters', cinema:'PVR Select Citywalk', time:'Fri, 23 Oct · 6:20 PM', seats:['C5','C6'], amount:682, status:'Confirmed', kind:'upcoming' },
    { ref:'RH-5D3L1A', movie:'Dhoop Kinare', cinema:'INOX Nehru Place', time:'12 Oct · 3:10 PM', seats:['D7','D8'], amount:520, status:'Cancelled · refund completed', kind:'past' }
  ];
  state.adminRows = JSON.parse(localStorage.getItem('reelhouse-admin') || 'null') || structuredClone(D.adminRows);
  let currentAdminRows = [];

  function money(value) { return new Intl.NumberFormat('en-IN', { style:'currency', currency:'INR', maximumFractionDigits:0 }).format(value); }
  function toast(message, kind = '') {
    const region = $('#toast-region'), item = document.createElement('div');
    item.className = `toast ${kind}`; item.setAttribute('role', 'status'); item.textContent = message;
    region.append(item); setTimeout(() => item.remove(), 3400);
  }
  function movieById(id = state.movieId) { return D.movies.find(m => m.id === id) || D.movies[0]; }
  function posterMarkup(movie, extra = '') {
    return `<div class="poster ${movie.tone} ${extra}" data-movie="${movie.id}" role="img" aria-label="Illustrative artwork for ${movie.title}">
      <div class="poster-top"><span class="format-pill">${movie.formats[0]}</span><span class="rating-pill">${movie.rating}</span></div>
      <div class="poster-art-symbol" aria-hidden="true">${movie.symbol}</div><div><div class="poster-title-art">${movie.title}</div><div class="poster-foot">A REELHOUSE ORIGINAL MOOD</div></div></div>`;
  }
  function movieCard(movie) {
    return `<article class="movie-card" tabindex="0" role="link" data-open-movie="${movie.id}" aria-label="View ${movie.title}">${posterMarkup(movie)}<div class="movie-meta"><div class="movie-title-row"><h3>${movie.title}</h3><span class="score">★ ${movie.score}</span></div><div class="movie-subtitle">${movie.genre} · ${movie.language}</div><div class="movie-meta-bottom"><span>${movie.duration} · ${movie.rating}</span><button class="mini-book" data-book-movie="${movie.id}">Book</button></div></div></article>`;
  }
  function renderMovies(target, options = {}) {
    const el = $(target); if (!el) return;
    const q = (state.search || '').trim().toLowerCase();
    let list = D.movies.filter(m => (state.filter === 'all' || m.genre === state.filter) && (state.language === 'all' || m.language === state.language) && (state.format === 'all' || m.formats.includes(state.format)) && (!q || `${m.title} ${m.genre} ${m.language} ${m.cast.join(' ')}`.toLowerCase().includes(q)));
    const sort = options.sort || 'featured';
    if (sort === 'title') list = [...list].sort((a,b) => a.title.localeCompare(b.title));
    if (sort === 'rating') list = [...list].sort((a,b) => Number(b.score)-Number(a.score));
    el.innerHTML = list.map(movieCard).join('');
    const empty = $('#movie-empty'); if (empty) empty.hidden = list.length > 0;
    $('#movie-count') && ($('#movie-count').textContent = `${String(list.length).padStart(2,'0')} films`);
  }
  function renderUpcoming() {
    $('#upcoming-grid').innerHTML = D.upcoming.map(item => `<article class="upcoming-card"><div class="upcoming-poster ${item.tone}" aria-hidden="true">${item.symbol}</div><div><h3>${item.title}</h3><p>${item.genre} · New story</p><span>${item.date}</span></div></article>`).join('');
  }
  function renderCinemas(){
    $('#cinema-city-label').textContent=state.city;
    $('#cinema-directory').innerHTML=D.cinemas.map((c,i)=>`<article class="cinema-card"><div class="cinema-art cinema-art-${i+1}" aria-hidden="true"><span>${['PVR','INOX','CINÉ'][i]}</span><i>${['✦','◉','⌂'][i]}</i></div><div class="cinema-card-copy"><span class="eyebrow muted-eyebrow">${c.screens} SCREENS · ${c.area.toUpperCase()}</span><h2>${c.name}</h2><p>${c.address}</p><div class="venue-facilities">${c.facilities.map(x=>`<span>${x}</span>`).join('')}</div><div class="cinema-card-actions"><span>Tonight’s shows from <b>${money(210+i*20)}</b></span><button class="button button-primary" data-action="cinema-shows">Browse shows →</button></div></div></article>`).join('');
  }
  function navigate(route, replace = false) {
    let clean = (route || 'home').replace(/^#\/?/, '').split('?')[0] || 'home';
    if (clean === 'admin') state.selectedAdmin ||= 'overview';
    if (!['home','movies','movie','seats','checkout','payment','result','bookings','profile','help','auth','admin','cinemas'].includes(clean)) clean = 'home';
    const url = `#${clean}`;
    if (replace) history.replaceState(null, '', url); else if (location.hash !== url) history.pushState(null, '', url);
    $$('.page-view').forEach(v => v.classList.toggle('active', v.dataset.view === clean));
    $('#site-footer').hidden = clean === 'admin' || clean === 'auth' || clean === 'seats' || clean === 'payment' || clean === 'result';
    $('#mobile-menu').hidden = true; $('#mobile-menu-button').setAttribute('aria-expanded','false');
    $$('.top-links a').forEach(a => a.classList.toggle('active', a.dataset.nav === clean || (clean === 'movie' && a.dataset.nav === 'movies')));
    if (clean === 'home') { $('#language-filter').value=state.language;$('#format-filter').value=state.format;renderMovies('#movie-grid'); renderUpcoming(); }
    if (clean === 'movies') { $('#language-filter-page').value=state.language;$('#format-filter-page').value=state.format;renderMovies('#movie-grid-page', {sort: $('#sort-movies')?.value}); }
    if (clean === 'cinemas') renderCinemas();
    if (clean === 'movie') renderMovieDetail();
    if (clean === 'seats') renderSeats();
    if (clean === 'checkout') renderCheckout();
    if (clean === 'payment') renderPayment();
    if (clean === 'result') renderPaymentResult();
    if (clean === 'bookings') renderBookings();
    if (clean === 'admin') renderAdmin();
    window.scrollTo({ top:0, behavior:matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
    setTimeout(() => $('#main-content')?.focus({preventScroll:true}), 30);
  }
  function goMovie(id, toBooking = false) {
    state.movieId = id; state.dateIndex = 0;
    if (toBooking) { navigate('movie'); setTimeout(() => $('#show-list')?.scrollIntoView({behavior:'smooth',block:'start'}), 120); }
    else navigate('movie');
  }
  function renderMovieDetail() {
    const movie = movieById();
    $('#movie-detail').innerHTML = `<div class="detail-hero-bg ${movie.tone}" style="background-image:linear-gradient(135deg,rgba(17,17,25,.1),rgba(17,17,25,.4)),url('https://images.unsplash.com/photo-1489599849927-2ee91cede3ba?auto=format&fit=crop&w=1800&q=80')"></div><div class="detail-hero-content"><div class="detail-art ${movie.tone}" role="img" aria-label="Illustrative artwork for ${movie.title}">${movie.title}</div><div class="detail-copy"><span class="eyebrow">${movie.release.toUpperCase()} · ${movie.genre.toUpperCase()}</span><h1>${movie.title}</h1><p>${movie.synopsis}</p><div class="detail-facts"><span>★ ${movie.score} audience score</span><span>${movie.duration}</span><span>${movie.language}</span><span>${movie.rating}</span>${movie.formats.map(x=>`<span>${x}</span>`).join('')}</div><p><b>Cast</b> · ${movie.cast.join(' · ')}<br><b>${movie.crew}</b></p><div class="detail-buttons"><button class="button button-primary" data-action="scroll-shows">Choose a show <span>↓</span></button><button class="button button-secondary" data-action="share-movie">Share film</button></div></div></div>`;
    $('#show-city-caption').textContent = `Available in ${state.city}`;
    $('#cinema-filter').innerHTML='<option value="all">All cinemas</option>'+D.cinemas.map(c=>`<option value="${c.id}">${c.name}</option>`).join('');
    $('#cinema-filter').value=state.cinemaFilter;
    const dates = Array.from({length:5},(_,i)=>{const d=new Date();d.setDate(d.getDate()+i);return d;});
    $('#date-selector').innerHTML = dates.map((d,i)=>`<button class="date-option ${i===state.dateIndex?'selected':''}" data-date-index="${i}"><small>${i===0?'TODAY':d.toLocaleDateString('en-IN',{weekday:'short'}).toUpperCase()}</small><strong>${d.toLocaleDateString('en-IN',{day:'2-digit'})}</strong></button>`).join('');
    renderShowList();
  }
  function renderShowList() {
    const movie = movieById();
    const list = D.cinemas.filter(c=>state.cinemaFilter==='all'||c.id===state.cinemaFilter).map((cinema, ci) => {
      const shows = D.shows.filter((_, i) => (i + ci) % 2 === 0).slice(0, ci === 0 ? 3 : 2);
      return `<article class="show-group"><div class="show-venue"><strong>${cinema.name}</strong><p>${cinema.area} · ${cinema.address}</p><div class="venue-facilities">${cinema.facilities.map(f=>`<span>${f}</span>`).join('')}</div></div><span class="cinema-screen-count">${cinema.screens} screens</span><div class="showtimes">${shows.map((show,i)=>`<button class="showtime-button" data-show-index="${D.shows.indexOf(show)}"><strong>${show.time}</strong><small>${movie.language} · ${show.screen}</small><em>${show.format.split(' · ')[0]} · from ${money(show.price)}</em></button>`).join('')}</div></article>`;
    }).join('');
    $('#show-list').innerHTML = list || `<div class="empty-state"><h3>No showtimes available</h3><p>Try another date or cinema.</p><button class="button button-secondary" data-action="next-date">Try next date</button></div>`;
  }
  function createSeatRows() {
    const rows = 'ABCDEFGHIJ'.split('');
    const booked = new Set(['A2','A3','B7','C4','C8','D2','E9','F5','G4','H8','I1','I2','J7']);
    const held = new Set(['B2','F8']);
    const blocked = new Set(['A10','G1']);
    const parts = [];
    for (let ri=0;ri<rows.length;ri++) {
      const row=rows[ri]; let buttons='';
      for (let n=1;n<=10;n++) {
        const id=`${row}${n}`, cls=blocked.has(id)?'blocked':booked.has(id)?'booked':held.has(id)?'held':((n===1&&ri>6)?'accessible':'available');
        const selected=state.selectedSeats.includes(id);
        const disabled=['blocked','booked','held'].includes(cls);
        const label=cls==='booked'?'Booked':cls==='held'?'Held temporarily':cls==='blocked'?'Blocked / unavailable':(selected?'Selected':'Available');
        const seatClass=selected?'selected':cls;
        buttons+=`<button class="seat ${seatClass}" data-seat="${id}" ${disabled?'disabled':''} aria-label="Row ${row}, seat ${n}, ${label}${cls==='accessible'?', accessible':''}" aria-pressed="${selected}">${cls==='accessible'?'♿':n}</button>`;
        if ([3,7].includes(n)) buttons+='</div><div class="seat-group aisle-gap">';
      }
      // Break rows into three blocks at two aisles.
      let rowHTML=`<div class="seat-row"><span class="row-label">${row}</span><div class="seat-group">`;
      for(let n=1;n<=10;n++){
        const id=`${row}${n}`,cls=blocked.has(id)?'blocked':booked.has(id)?'booked':held.has(id)?'held':((n===1&&ri>6)?'accessible':'available'),selected=state.selectedSeats.includes(id),disabled=['blocked','booked','held'].includes(cls),label=cls==='booked'?'Booked':cls==='held'?'Held temporarily':cls==='blocked'?'Blocked / unavailable':selected?'Selected':'Available';
        rowHTML+=`<button class="seat ${selected?'selected':cls}" data-seat="${id}" ${disabled?'disabled':''} aria-label="Row ${row}, seat ${n}, ${label}${cls==='accessible'?', accessible':''}" aria-pressed="${selected}">${cls==='accessible'?'♿':n}</button>`;
        if(n===3||n===7) rowHTML+='</div><div class="seat-group aisle-gap">';
      }
      rowHTML+='</div></div>';parts.push(rowHTML);
    }
    return parts.join('');
  }
  function renderSeats() {
    if (!state.show) state.show=D.shows[0];
    $('#seat-show-caption').textContent=`${movieById().title} · ${state.show.cinema} · ${state.show.time} · choose up to 6 seats`;
    $('#seat-map').innerHTML=createSeatRows();
    $('#seat-categories').innerHTML=`<div class="seat-category"><i></i><span>Classic</span><strong>${money(state.show.price)}</strong></div><div class="seat-category"><i></i><span>Prime</span><strong>${money(state.show.price+80)}</strong></div><div class="seat-category"><i></i><span>Recliner</span><strong>${money(state.show.price+180)}</strong></div>`;
    updateSeatSummary(); updateTimerText();
  }
  function seatPrice(id){const n=Number(id.slice(1));return state.show.price+(n>=8?180:n>=5?80:0);}
  function updateSeatSummary(){
    const seats=state.selectedSeats, total=seats.reduce((a,id)=>a+seatPrice(id),0);
    $('#selected-seat-label').textContent=seats.length?seats.join(', '):'No seats selected';
    $('#selected-seat-total').textContent=seats.length?`${seats.length} ${seats.length===1?'seat':'seats'} · ${money(total)} before fees`:'Choose a seat to see your total';
    $('#continue-seats').disabled=!seats.length;
  }
  function startHold(){state.holdActive=true;state.holdSeconds=480;clearInterval(state.timerId);state.timerId=setInterval(()=>{if(!state.holdActive)return;state.holdSeconds--;updateTimerText();if(state.holdSeconds<=0){expireHold();}},1000);updateTimerText();}
  function updateTimerText(){const value=`${String(Math.floor(state.holdSeconds/60)).padStart(2,'0')}:${String(state.holdSeconds%60).padStart(2,'0')}`;if($('#timer-display'))$('#timer-display').textContent=value;if($('#checkout-timer'))$('#checkout-timer').textContent=value;}
  function expireHold(){state.holdActive=false;state.selectedSeats=[];clearInterval(state.timerId);showDialog('Your seat hold expired','The demo hold timer ran out. In a real booking, the server would release your seats. Choose them again to continue.','Return to seat selection',()=>navigate('seats'));}
  function calculatePrice(){const subtotal=state.selectedSeats.reduce((a,id)=>a+seatPrice(id),0);const discount=state.promo?Math.min(200,Math.round(subtotal*.2)):0;const fee=state.selectedSeats.length?Math.round(state.selectedSeats.length*24):0;const tax=Math.round((subtotal+fee-discount)*.05);return {subtotal,discount,fee,tax,total:subtotal+fee+tax-discount};}
  function renderCheckout(){if(!state.selectedSeats.length){navigate('seats');return;}if(!state.holdActive)startHold();const movie=movieById(),p=calculatePrice();$('#checkout-movie-card').innerHTML=`<div class="summary-poster ${movie.tone}">${movie.symbol}</div><div class="summary-copy"><span class="eyebrow muted-eyebrow">YOUR SHOW</span><h2>${movie.title}</h2><p>${state.show.cinema} · ${state.show.screen}</p><p>${state.show.time} · ${movie.language} · ${state.city}</p><div class="seat-tags">${state.selectedSeats.map(s=>`<span>${s}</span>`).join('')}</div></div>`;
    $('#price-breakdown').innerHTML=`<div class="price-line"><span>Tickets (${state.selectedSeats.length})</span><span>${money(p.subtotal)}</span></div><div class="price-line"><span>Convenience fee</span><span>${money(p.fee)}</span></div><div class="price-line"><span>Estimated taxes (5% demo)</span><span>${money(p.tax)}</span></div>${p.discount?`<div class="price-line discount"><span>Promo · CINE20</span><span>−${money(p.discount)}</span></div>`:''}<div class="price-line total"><span>Total payable</span><span>${money(p.total)}</span></div>`;
    $('#grand-total').textContent=money(p.total);$('#checkout-timer').textContent=$('#timer-display')?.textContent||'08:00';
  }
  function renderPayment(){if(!state.holdActive||state.holdSeconds<=0){expireHold();return;}const p=calculatePrice(),movie=movieById();$('#pay-amount').textContent=money(p.total);$('#payment-order').innerHTML=`<span class="eyebrow muted-eyebrow">ORDER SUMMARY</span><h3>${movie.title}</h3><p>${state.show.cinema}<br>${state.show.time} · ${state.show.screen}</p><div class="seat-tags">${state.selectedSeats.map(s=>`<span>${s}</span>`).join('')}</div><div class="price-breakdown" style="margin-top:15px"><div class="price-line"><span>Tickets & fees</span><span>${money(p.subtotal+p.fee)}</span></div><div class="price-line"><span>Tax / discount</span><span>${money(p.tax-p.discount)}</span></div><div class="price-line total"><span>Payable</span><span>${money(p.total)}</span></div></div>`;}
  function renderPaymentResult(){const root=$('#payment-result'),p=calculatePrice(),movie=movieById();if(state.outcome==='success'&&!state.resultRef)state.resultRef=`RH-${Math.random().toString(36).slice(2,8).toUpperCase()}`;const states={success:{title:'You’re all set!',copy:'Your movie night is confirmed. Your digital ticket is ready.',icon:'✓',ref:state.resultRef,status:'CONFIRMED',cls:''},failure:{title:'Payment didn’t go through',copy:'No confirmed booking was created in this demo. You can retry this failed attempt while your displayed hold time remains.',icon:'!',ref:'Attempt not confirmed',status:'PAYMENT_FAILED',cls:'failed'},pending:{title:'Payment is processing',copy:'The result is not final yet. Check booking status before retrying to avoid a duplicate payment.',icon:'◷',ref:'RH-PENDING',status:'PAYMENT_PENDING',cls:'pending'},timeout:{title:'We’re checking your payment',copy:'The provider did not respond in time. Do not pay again until the first attempt is resolved.',icon:'···',ref:'RH-CHECK',status:'PAYMENT_UNKNOWN',cls:'pending'}};const r=states[state.outcome];
    const resultActions=state.outcome==='success'?'<button class="button button-primary" data-action="view-bookings">View my bookings →</button>':state.outcome==='failure'?'<button class="button button-primary" data-action="retry-payment">Retry failed payment</button><button class="button button-secondary" data-action="view-bookings">Booking history</button>':'<button class="button button-primary" data-action="check-payment-status">Check mock status</button><button class="button button-secondary" data-action="view-bookings">Booking history</button>';
    root.innerHTML=`<article class="result-card"><div class="result-icon ${r.cls}">${r.icon}</div><span class="eyebrow muted-eyebrow">${r.status.replaceAll('_',' ')}</span><h1>${r.title}</h1><p>${r.copy}</p>${state.outcome==='success'?`<div class="ticket-code" role="img" aria-label="Illustrative QR placeholder, not scannable"></div>`:''}<div class="ticket-details"><div><span>Booking reference</span><strong>${r.ref}</strong></div><div><span>Movie</span><strong>${movie.title}</strong></div><div><span>Cinema & show</span><strong>${state.show.cinema}<br>${state.show.time}</strong></div><div><span>Seats · amount</span><strong>${state.selectedSeats.join(', ')||'—'} · ${money(p.total)}</strong></div></div><div class="prototype-note" style="margin-top:16px;text-align:left">${state.outcome==='success'?'Illustrative ticket only. Payment and booking confirmation require authoritative backend verification.':'This mock outcome does not contact a payment provider or charge money.'}</div><div class="result-actions">${resultActions}<button class="button button-secondary" data-action="home">Back to discover</button></div></article>`;
    if(state.outcome==='success'&&state.lastAddedRef!==r.ref){const booking={ref:r.ref,movie:movie.title,cinema:state.show.cinema,time:`Today · ${state.show.time}`,seats:[...state.selectedSeats],amount:p.total,status:'Confirmed',kind:'upcoming'};state.bookings.unshift(booking);state.lastAddedRef=r.ref;localStorage.setItem('reelhouse-bookings',JSON.stringify(state.bookings));}
  }
  function showCancelDialog(ref){const b=state.bookings.find(x=>x.ref===ref);if(!b)return;showDialog('Review cancellation',`<p><b>${b.movie}</b><br>${b.cinema} · ${b.time}<br>Seats ${b.seats.join(', ')}</p><p>Demo estimate: ${money(Math.round(b.amount*.8))} refund after an illustrative 20% cancellation fee. The SRS leaves policy and eligibility configurable; a production service must calculate this from the approved cinema policy.</p><label class="dialog-field"><span>Reason for cancellation (demo)</span><select id="cancel-reason"><option>Change of plans</option><option>Showtime no longer works</option><option>Booked by mistake</option></select></label><label class="dialog-field"><span>Mock refund outcome</span><select id="refund-outcome"><option value="pending">Processing</option><option value="success">Successful</option><option value="failure">Failed / delayed</option></select></label>`, 'Confirm cancellation',()=>{const refund=$('#refund-outcome')?.value||'pending';b.status=refund==='success'?'Cancelled · refund completed':refund==='failure'?'Cancelled · refund failed':'Cancelled · refund processing';b.kind='past';b.refund=refund==='success'?'Refund completed':refund==='failure'?'Refund failed · contact support':'Refund pending';localStorage.setItem('reelhouse-bookings',JSON.stringify(state.bookings));renderBookings();toast(refund==='success'?'Cancellation and refund completed':refund==='failure'?'Cancellation saved · refund needs support':'Cancellation requested · refund processing',refund==='failure'?'error':'success');},'Keep booking');}
  function renderBookings(){const filtered=state.bookings.filter(b=>state.bookingFilter==='all'||(state.bookingFilter==='upcoming'?b.kind==='upcoming':b.kind==='past'));$('#booking-list').innerHTML=filtered.length?filtered.map(b=>`<article class="booking-card"><div class="summary-poster ${D.movies.find(m=>m.title===b.movie)?.tone||'plum'}">${D.movies.find(m=>m.title===b.movie)?.symbol||'✦'}</div><div><span class="booking-status ${b.status.toLowerCase().includes('cancel')?'cancelled':''}">${b.status}</span><h3>${b.movie}</h3><p>${b.cinema} · ${b.time}<br>Seats ${b.seats.join(', ')} · ${money(b.amount)}</p><p>Booking ref · ${b.ref}${b.refund?`<br>${b.refund}`:''}</p></div><div class="booking-card-actions">${b.kind==='upcoming'&&b.status==='Confirmed'?`<button class="button button-secondary" data-cancel-ref="${b.ref}">Cancel booking</button>`:''}<button class="button button-secondary" data-booking-detail="${b.ref}">Details</button></div></article>`).join(''):'<div class="empty-state"><div class="empty-icon">▣</div><h3>No bookings here yet</h3><p>When you book a show, your ticket and status will appear here.</p><a class="button button-primary" href="#movies">Find a movie</a></div>';}
  function showDialog(title, body, confirmText, onConfirm, cancelText='Cancel'){
    const dialog=$('#app-dialog');$('#dialog-content').innerHTML=`<span class="eyebrow muted-eyebrow">REELHOUSE</span><h2 id="dialog-title">${title}</h2><div>${body}</div><div class="dialog-actions"><button class="button button-secondary" type="button" data-dialog-cancel>${cancelText}</button><button class="button button-primary" type="button" data-dialog-confirm>${confirmText}</button></div>`;
    dialog.showModal();const confirm=$('[data-dialog-confirm]',dialog);confirm.onclick=()=>{dialog.close();onConfirm?.();};$('[data-dialog-cancel]',dialog).onclick=()=>dialog.close();
  }

  const adminNav = [
    {id:'overview',label:'Overview',icon:'⌂',group:'MAIN'}, {id:'movies',label:'Movie catalogue',icon:'▣',group:'CONTENT'},
    {id:'cinemas',label:'Cinemas & screens',icon:'⌂',group:'CONTENT'}, {id:'shows',label:'Show schedule',icon:'◷',group:'CONTENT'},
    {id:'pricing',label:'Pricing & seat maps',icon:'₹',group:'CONTENT'}, {id:'promotions',label:'Promotions',icon:'✦',group:'CONTENT'},
    {id:'bookings',label:'Bookings',icon:'▤',group:'OPERATIONS',badge:'12'}, {id:'payments',label:'Payments & refunds',icon:'↔',group:'OPERATIONS'},
    {id:'support',label:'Support cases',icon:'♧',group:'OPERATIONS',badge:'3'}, {id:'reports',label:'Reports & exports',icon:'▥',group:'INSIGHTS'},
    {id:'users',label:'Users & roles',icon:'♙',group:'ADMINISTRATION'}, {id:'audit',label:'Audit log',icon:'◷',group:'ADMINISTRATION'},
    {id:'settings',label:'System configuration',icon:'⚙',group:'ADMINISTRATION'}
  ];
  const roleSections={
    'Cinema Manager':['overview','cinemas','shows','pricing','promotions','bookings','support','reports'],
    'Content Administrator':['overview','movies','shows','reports'],
    'Operations Administrator':adminNav.map(x=>x.id).filter(x=>x!=='users'),
    'Customer Support Agent':['overview','bookings','payments','support'],
    'Finance / Auditor':['overview','payments','reports','audit'],
    'System Administrator':adminNav.map(x=>x.id)
  };
  const adminMeta={overview:['Operations overview','Your cinemas, shows and bookings at a glance.'],movies:['Movie catalogue','Manage film metadata, artwork, language and publication state.'],cinemas:['Cinemas & screens','Manage venue details, auditorium records, layouts and availability.'],shows:['Show schedule','Review scheduled screenings, sales windows and show status.'],pricing:['Pricing & seat maps','Manage category prices, seat maps and saleable inventory rules.'],promotions:['Promotions','Configure offers, eligibility windows and redemption rules.'],bookings:['Booking lookup','Find bookings and review their current state.'],payments:['Payments & refunds','Review provider attempts, refunds and pending reconciliation.'],support:['Customer support','Track customer cases and support actions.'],reports:['Reports & exports','View sales, payment, refund and occupancy reports.'],users:['Users & roles','Manage representative operational users and role assignments.'],audit:['Audit log','Review illustrative material-change records.'],settings:['System configuration','Market, provider, inventory and demo configuration overview.']};
  function renderAdminNav(){const allowed=roleSections[state.adminRole]||roleSections['Cinema Manager'];let previous='';$('#admin-nav').innerHTML=adminNav.filter(x=>allowed.includes(x.id)).map(x=>{const group=x.group!==previous?`<div class="sidebar-caption">${(previous=x.group)}</div>`:'';return `${group}<button class="admin-nav-item ${state.selectedAdmin===x.id?'selected':''}" data-admin-page="${x.id}"><span class="admin-nav-icon">${x.icon}</span>${x.label}${x.badge?`<span class="nav-badge">${x.badge}</span>`:''}</button>`;}).join('');}
  function adminStatus(value){let cls='';if(/pending|review|processing/i.test(value))cls='pending';if(/suspend|paused|draft|failed/i.test(value))cls='suspended';return `<span class="status-chip ${cls}">${value}</span>`;}
  function renderAdmin(){renderAdminNav();const id=state.selectedAdmin;const meta=adminMeta[id]||adminMeta.overview;$('#admin-current-label').textContent=meta[0];$('#admin-content').innerHTML=id==='overview'?adminOverview():adminTablePage(id,meta);}
  function adminOverview(){const recent=[['▣','New booking confirmed','RH-8K4P2D · PVR Select Citywalk','2 min ago'],['↔','Refund needs review','RH-4J9B6K · ₹746','14 min ago'],['◷','Show schedule updated','The Blackout Hour · Screen 01','32 min ago'],['♧','Support case opened','CS-2904 · Refund status','51 min ago']];const today=new Intl.DateTimeFormat('en-IN',{weekday:'long',day:'2-digit',month:'long',year:'numeric'}).format(new Date()).toUpperCase();return `<div class="admin-page-heading"><div><span class="eyebrow muted-eyebrow">${today}</span><h1>Good evening, Ananya <span style="color:var(--primary)">✦</span></h1><p>Here’s what’s happening across your workspace.</p></div><div class="admin-date">▦ &nbsp; Today <button class="icon-button" aria-label="More date options">⌄</button></div></div><div class="metric-grid"><article class="metric-card"><div>Gross sales today <span class="metric-icon">₹</span></div><strong>₹4,82,640</strong><small>↑ 12.8% vs yesterday</small></article><article class="metric-card"><div>Confirmed bookings <span class="metric-icon">▤</span></div><strong>1,248</strong><small>↑ 8.2% vs yesterday</small></article><article class="metric-card"><div>Show occupancy <span class="metric-icon">▦</span></div><strong>68.4%</strong><small>Across 143 active shows</small></article><article class="metric-card"><div>Refunds to review <span class="metric-icon">↔</span></div><strong>03</strong><small style="color:var(--amber)">Needs attention</small></article></div><div class="admin-grid-two"><section class="admin-panel"><div class="admin-panel-heading"><h2>Sales overview</h2><button data-admin-view="reports">View report →</button></div><div class="chart-area" role="img" aria-label="Illustrative daily sales trend for the last seven days">${[40,58,46,73,64,88,68].map((v,i)=>`<div class="chart-column"><i style="--height:${v}%"></i><small>${['M','T','W','T','F','S','S'][i]}</small></div>`).join('')}</div></section><section class="admin-panel"><div class="admin-panel-heading"><h2>Recent activity</h2><button data-admin-view="audit">View audit log →</button></div><div class="activity-list">${recent.map(x=>`<div class="activity-row"><span class="activity-icon">${x[0]}</span><p>${x[1]}<small>${x[2]}</small></p><time>${x[3]}</time></div>`).join('')}</div></section></div><section class="admin-panel" style="margin-top:14px"><div class="admin-panel-heading"><h2>Shows needing attention</h2><button data-admin-view="shows">All shows →</button></div>${renderAdminTable('shows',state.adminRows.shows.slice(0,3))}</section>`;}
  function renderAdminTable(id,rows){const columns={movies:['Movie ID','Title','Genre · language','Availability','Status'],cinemas:['Venue ID','Cinema','City · area','Screens','Status'],shows:['Show ID','Movie','Cinema · screen','Showtime','Status'],pricing:['Rule ID','Rule','Range','Applies to','Status'],promotions:['Code','Offer','Eligibility','Valid until','Status'],bookings:['Booking ref','Customer','Movie','Amount · method','Status'],payments:['Transaction','Booking','Provider · amount','Created','Status'],support:['Case ID','Booking','Category','Assigned to','Status'],reports:['Report','Contents','Range','Status'],users:['User ID','Name','Role','Scope','Status'],audit:['Event','Actor','Action','Target','Time'],settings:['Setting','Current value','Description','State']};const heads=columns[id]||columns.movies;currentAdminRows=rows;return `<div class="table-wrap"><table class="admin-table"><thead><tr>${heads.map(h=>`<th>${h}</th>`).join('')}<th></th></tr></thead><tbody>${rows.map((row,i)=>`<tr>${row.map((cell,ci)=>`<td>${ci===0?`<span class="record-primary">${cell}</span>`:(ci===row.length-1?adminStatus(cell):cell)}</td>`).join('')}<td><button class="row-action" data-row-action="${i}" aria-label="Actions for ${row[0]}">···</button></td></tr>`).join('')}</tbody></table></div>`;}
  function adminTablePage(id,meta){let rows=state.adminRows[id]||[];return `<div class="admin-page-heading"><div><span class="eyebrow muted-eyebrow">REELHOUSE OPERATIONS</span><h1>${meta[0]}</h1><p>${meta[1]}</p></div>${['movies','cinemas','shows','pricing','promotions','users'].includes(id)?`<button class="button button-primary" data-admin-add="${id}">＋ &nbsp; Add ${id==='movies'?'movie':id==='cinemas'?'cinema':id==='shows'?'show':id==='pricing'?'pricing rule':id==='promotions'?'promotion':'user'}</button>`:''}</div><div class="admin-panel"><div class="table-toolbar"><input class="table-search" type="search" placeholder="Search ${meta[0].toLowerCase()}..." data-admin-search><div class="table-filters"><select data-admin-status><option value="all">All statuses</option><option>Active</option><option>Pending</option><option>Confirmed</option><option>On sale</option><option>Open</option></select><button class="button button-secondary" data-action="admin-export">Export view</button></div></div><div id="admin-table-host">${renderAdminTable(id,rows)}</div><div class="admin-panel-heading" style="margin:14px 0 0"><span style="font-size:8px;color:var(--muted)">Showing <b>${rows.length}</b> demo records · 1–${rows.length} of ${Math.max(rows.length, 27)}</span><div class="admin-inline-actions"><button class="button button-secondary" data-page-change="prev">←</button><span style="font-size:9px">1 / 3</span><button class="button button-secondary" data-page-change="next">→</button></div></div></div>${id==='reports'?`<div class="admin-grid-two"><section class="admin-panel"><div class="admin-panel-heading"><h2>Report filters</h2></div><div class="table-filters"><select><option>Last 7 days</option><option>Today</option><option>Last 30 days</option></select><select><option>All cities</option><option>New Delhi</option></select><select><option>All cinemas</option></select></div><p class="admin-modal-hint" style="margin-top:14px">Exports run asynchronously in production. This demo table has no data service.</p></section><section class="admin-panel"><div class="admin-panel-heading"><h2>Data access</h2></div><p class="admin-modal-hint">Role-based visibility is shown for demonstration. Export permissions and access to customer-level data require server-side enforcement.</p></section></div>`:''}${id==='settings'?`<div class="prototype-note" style="margin-top:14px">Provider credentials, inventory source-of-truth, authentication, and approved policy values are intentionally not collected in this mock interface.</div>`:''}`;}
  function persistAdmin(){localStorage.setItem('reelhouse-admin',JSON.stringify(state.adminRows));}
  function adminAdd(id){const noun={movies:'movie',cinemas:'cinema',shows:'show',pricing:'pricing rule',promotions:'promotion',users:'user'}[id]||'record';showDialog(`Add ${noun}`,`<p>Enter demo details. This only updates this browser’s local prototype data.</p><label class="dialog-field"><span>Name / title</span><input id="admin-new-name" required placeholder="Enter ${noun} name"></label><label class="dialog-field"><span>Reference / details</span><input id="admin-new-detail" placeholder="Optional details"></label><label class="dialog-field"><span>Reason for change</span><input id="admin-new-reason" placeholder="Required for this demo action"></label>`, 'Add record',()=>{const name=$('#admin-new-name')?.value.trim();if(!name){toast('Enter a record name first','error');return;}const rows=state.adminRows[id];const ref=`DEMO-${Math.random().toString(36).slice(2,7).toUpperCase()}`;rows.unshift([ref,name,$('#admin-new-detail')?.value||'Demo entry',new Date().toLocaleDateString('en-IN'),id==='movies'?'Draft':'Active']);persistAdmin();renderAdmin();toast(`${noun[0].toUpperCase()+noun.slice(1)} added to demo data`,'success');});}
  function filterAdminTable(){const id=state.selectedAdmin,all=state.adminRows[id]||[];const query=$('[data-admin-search]')?.value.toLowerCase()||'',status=$('[data-admin-status]')?.value||'all';const rows=all.filter(row=>(!query||row.join(' ').toLowerCase().includes(query))&&(status==='all'||row.some(x=>x.toLowerCase()===status.toLowerCase())));$('#admin-table-host').innerHTML=rows.length?renderAdminTable(id,rows):'<div class="admin-record-empty">No records match these filters.</div>';}
  function adminRowMenu(index){const row=currentAdminRows[index];if(!row)return;showDialog(`Record ${row[0]}`,`<p>${row.slice(1).join(' · ')}</p><p class="admin-modal-hint">This action is a local UI simulation. Privileged changes require server-side permission checks and an audit record.</p><label class="dialog-field"><span>Reason for action</span><input id="admin-action-reason" placeholder="Enter a reason"></label>`, 'Mark reviewed',()=>{if(!$('#admin-action-reason')?.value.trim()){toast('A reason is required for this demo action','error');return;}toast(`${row[0]} marked reviewed · demo only`,'success');});}

  document.addEventListener('click', e => {
    const book=e.target.closest('[data-book-movie]');if(book){e.stopPropagation();goMovie(book.dataset.bookMovie,true);return;}
    const movie=e.target.closest('[data-open-movie]');if(movie){goMovie(movie.dataset.openMovie);return;}
    const filter=e.target.closest('[data-filter]');if(filter){state.filter=filter.dataset.filter;$$('[data-filter]').forEach(b=>b.classList.toggle('selected',b.dataset.filter===state.filter));renderMovies('#movie-grid');renderMovies('#movie-grid-page',{sort:$('#sort-movies')?.value});return;}
    const seat=e.target.closest('[data-seat]');if(seat){const id=seat.dataset.seat;if(state.selectedSeats.includes(id))state.selectedSeats=state.selectedSeats.filter(s=>s!==id);else if(state.selectedSeats.length>=6){toast('You can select up to 6 seats per booking','error');return;}else{state.selectedSeats.push(id);if(!state.holdActive)startHold();}renderSeats();$(`#seat-map [data-seat="${id}"]`)?.focus({preventScroll:true});return;}
    const show=e.target.closest('[data-show-index]');if(show){state.show=D.shows[Number(show.dataset.showIndex)];state.selectedSeats=[];state.promo=null;state.resultRef=null;startHold();navigate('seats');return;}
    const date=e.target.closest('[data-date-index]');if(date){state.dateIndex=Number(date.dataset.dateIndex);$$('.date-option').forEach(b=>b.classList.toggle('selected',Number(b.dataset.dateIndex)===state.dateIndex));renderShowList();return;}
    const outcome=e.target.closest('[data-outcome]');if(outcome){state.outcome=outcome.dataset.outcome;$$('[data-outcome]').forEach(b=>b.classList.toggle('selected',b===outcome));return;}
    const admin=e.target.closest('[data-admin-page]');if(admin){state.selectedAdmin=admin.dataset.adminPage;renderAdmin();return;}
    const adminJump=e.target.closest('[data-admin-view]');if(adminJump){state.selectedAdmin=adminJump.dataset.adminView;renderAdmin();return;}
    const add=e.target.closest('[data-admin-add]');if(add){adminAdd(add.dataset.adminAdd);return;}
    const rowAction=e.target.closest('[data-row-action]');if(rowAction){adminRowMenu(Number(rowAction.dataset.rowAction));return;}
    const cancel=e.target.closest('[data-cancel-ref]');if(cancel){showCancelDialog(cancel.dataset.cancelRef);return;}
    const detail=e.target.closest('[data-booking-detail]');if(detail){const b=state.bookings.find(x=>x.ref===detail.dataset.bookingDetail);showDialog('Booking details',`<p><b>${b.movie}</b><br>${b.cinema}<br>${b.time}<br>Seats ${b.seats.join(', ')}<br>Amount ${money(b.amount)}<br>Status: ${b.status}<br>Reference: ${b.ref}</p><p class="admin-modal-hint">Ticket validation and payment state are illustrative only.</p>`,'Done',null);return;}
    const bf=e.target.closest('[data-booking-filter]');if(bf){state.bookingFilter=bf.dataset.bookingFilter;$$('[data-booking-filter]').forEach(b=>b.classList.toggle('selected',b===bf));renderBookings();return;}
    const act=e.target.closest('[data-action]')?.dataset.action;
    if(act==='explore')navigate('movies');
    if(act==='choose-city')$('#city-button').click();
    if(act==='cinema-shows')goMovie('monsoon',true);
    if(act==='clear-filters'){state.filter='all';state.language='all';state.format='all';state.search='';$('#global-search').value='';$('#language-filter').value='all';$('#language-filter-page').value='all';$('#format-filter').value='all';$('#format-filter-page').value='all';$$('[data-filter]').forEach(b=>b.classList.toggle('selected',b.dataset.filter==='all'));renderMovies('#movie-grid');renderMovies('#movie-grid-page');}
    if(act==='scroll-shows')$('#show-list').scrollIntoView({behavior:'smooth',block:'start'});
    if(act==='how-it-works')showDialog('A booking, made simple','<p>Choose a film, pick a cinema and showtime, select seats, review the price, and choose a mock payment outcome. The demo never charges money.</p>','Got it',null);
    if(act==='back-seats')navigate('seats');if(act==='back-checkout')navigate('checkout');
    if(act==='simulate-conflict'){const chosen=state.selectedSeats[0];if(!chosen){toast('Select a seat first to simulate an inventory conflict');return;}state.selectedSeats=state.selectedSeats.filter(x=>x!==chosen);renderSeats();showDialog('Seat no longer available',`<p>Seat ${chosen} was taken by another customer while you were choosing. The demo removed it from your selection. Pick another available seat to continue.</p>`,'Choose another seat',()=>{});}
    if(act==='simulate-expiry'){if(!state.holdActive)state.holdActive=true;clearInterval(state.timerId);state.holdSeconds=2;updateTimerText();state.timerId=setInterval(()=>{state.holdSeconds--;updateTimerText();if(state.holdSeconds<=0)expireHold();},1000);toast('Demo hold will expire in 2 seconds');}
    if(act==='recovery'){state.authMode='recovery';setAuthMode('recovery');}
    if(act==='guest-continue'){toast('Continuing as guest · demo mode','success');navigate('home');}
    if(act==='save-profile')toast('Profile changes saved in this demo','success');
    if(act==='view-bookings')navigate('bookings');if(act==='home')navigate('home');if(act==='retry-payment'){if(state.holdSeconds<=0){expireHold();return;}state.outcome='success';state.resultRef=null;startHold();navigate('payment');}
    if(act==='check-payment-status')showDialog('Payment status is still unresolved','<p>The demo has no payment provider to query. In production, show the verified provider status and keep the customer from starting a duplicate payment until reconciliation completes.</p>','Understood',null);
    if(act==='simulate-session-expired')showDialog('Your session expired','<p>For your security, sign in again before viewing protected account information. Your current page and booking state are only illustrative.</p>','Sign in',()=>navigate('auth'),'Stay here');
    if(act==='policies')showDialog('Terms & privacy notice','<p>This prototype uses synthetic sample data and does not process bookings or payments. Production terms, privacy notices, consent, retention and data-subject processes must be approved for the launch market.</p>','Close',null);
    if(act==='loading-state'){showDialog('Finding your next show','<div class="loading-demo" role="status"><i class="loading-spinner" aria-hidden="true"></i><p>Checking demo movies and showtimes…</p></div>','Continue',()=>toast('Demo movies and showtimes are ready','success'));setTimeout(()=>{const heading=$('#dialog-title');if(heading?.closest('dialog').open)$('#dialog-content').querySelector('.loading-demo p').textContent='Demo availability is ready. Choose a film to continue.';},1200);}
    if(act==='service-outage')showDialog('Movies are temporarily unavailable','<div class="service-error"><span aria-hidden="true">!</span><p><strong>We couldn’t load the catalogue right now.</strong><br>Your booking has not been changed. Please retry in a moment.</p></div>','Retry',()=>toast('Catalogue reconnected in this demo','success'),'Close');
    if(act==='share-movie'){if(navigator.clipboard?.writeText)navigator.clipboard.writeText(location.href).then(()=>toast('Movie link copied','success')).catch(()=>toast('Share link ready: '+location.href));else toast('Share link: '+location.href);}
    if(act==='admin-export')toast('Demo export prepared · no file was generated','success');
    if(act==='admin-notifications')showDialog('Workspace notifications','<p>3 items need review: one refund, one support case and one suspended show. These are synthetic demo records.</p>','Done',null);
    if(act==='next-date'){state.dateIndex++;renderMovieDetail();}
    if(e.target.closest('[data-dialog-cancel]'))$('#app-dialog').close();
  });
  function setAuthMode(mode){state.authMode=mode;const recovery=mode==='recovery',verify=mode==='verify';$('#auth-heading').textContent=mode==='signup'?'Create your account':recovery?'Recover your account':verify?'Verify your contact':'Sign in';$('#auth-copy').textContent=mode==='signup'?'A few details and you’re ready for your next movie night.':recovery?'We’ll show a demo recovery confirmation. No message is sent.':verify?'Enter the demo code sent to your verified contact.':'Pick up right where your next great night begins.';$('#auth-password-wrap').hidden=recovery||verify;$('#auth-verify-wrap').hidden=!verify;$('#auth-code').required=verify;$('#auth-verify-message').hidden=!verify;$('#auth-submit').textContent=mode==='signup'?'Create account →':recovery?'Send recovery link →':verify?'Verify code →':'Continue →';$('[data-auth-tab="signin"]').classList.toggle('selected',mode==='signin');$('[data-auth-tab="signup"]').classList.toggle('selected',mode==='signup');}
  document.addEventListener('click',e=>{const tab=e.target.closest('[data-auth-tab]');if(tab)setAuthMode(tab.dataset.authTab);const cat=e.target.closest('[data-category]');if(cat){state.supportCategory=cat.dataset.category;$$('[data-category]').forEach(x=>x.classList.toggle('selected',x===cat));}const page=e.target.closest('[data-page-change]');if(page)toast('Pagination is illustrative; this demo dataset fits on one page.');});
  $('#city-button').addEventListener('click',()=>{const options=D.cities.map(c=>`<button class="city-choice ${c===state.city?'selected':''}" data-city-choice="${c}">${c}${c===state.city?' ✓':''}</button>`).join('');showDialog('Choose your city',`<p>Find films and showtimes near you.</p><div class="city-list">${options}</div>`,'Done',null);});
  document.addEventListener('click',e=>{const city=e.target.closest('[data-city-choice]');if(city){state.city=city.dataset.cityChoice;localStorage.setItem('reelhouse-city',state.city);$('#city-label').textContent=state.city;$('#show-city-caption').textContent=`Available in ${state.city}`;$('#app-dialog').close();if($('#view-movie').classList.contains('active'))renderShowList();toast(`Showing movie nights in ${state.city}`,'success');}});
  $('#search-form').addEventListener('submit',e=>{e.preventDefault();state.search=$('#global-search').value;state.filter='all';navigate('movies');renderMovies('#movie-grid-page');});
  $('#global-search').addEventListener('input',e=>{state.search=e.target.value;if($('#view-home').classList.contains('active'))renderMovies('#movie-grid');});
  $('#language-filter').addEventListener('change',e=>{state.language=e.target.value;$('#language-filter-page').value=state.language;renderMovies('#movie-grid');});
  $('#language-filter-page').addEventListener('change',e=>{state.language=e.target.value;$('#language-filter').value=state.language;renderMovies('#movie-grid-page');});
  $('#format-filter').addEventListener('change',e=>{state.format=e.target.value;$('#format-filter-page').value=state.format;renderMovies('#movie-grid');});
  $('#format-filter-page').addEventListener('change',e=>{state.format=e.target.value;$('#format-filter').value=state.format;renderMovies('#movie-grid-page');});
  $('#cinema-filter').addEventListener('change',e=>{state.cinemaFilter=e.target.value;renderShowList();});
  $('#sort-movies').addEventListener('change',()=>renderMovies('#movie-grid-page',{sort:$('#sort-movies').value}));
  $('#mobile-menu-button').addEventListener('click',()=>{const menu=$('#mobile-menu'),open=menu.hidden;menu.hidden=!open;$('#mobile-menu-button').setAttribute('aria-expanded',String(open));});
  $('#account-button').addEventListener('click',()=>navigate('profile'));
  $('#continue-seats').addEventListener('click',()=>{if(!state.selectedSeats.length)return;if(!state.holdActive||state.holdSeconds<=0){expireHold();return;}navigate('checkout');});
  $('#go-payment').addEventListener('click',()=>{if(!state.holdActive||state.holdSeconds<=0){expireHold();return;}navigate('payment');});
  $('#pay-now').addEventListener('click',()=>{if(!state.holdActive||state.holdSeconds<=0){expireHold();return;}clearInterval(state.timerId);state.holdActive=false;navigate('result');});
  $('#promo-form').addEventListener('submit',e=>{e.preventDefault();const value=$('#promo-code').value.trim().toUpperCase(),msg=$('#promo-message');if(value==='CINE20'&&calculatePrice().subtotal>=499){state.promo='CINE20';msg.textContent='CINE20 applied: 20% off, up to ₹200.';msg.className='field-message success';renderCheckout();}else{state.promo=null;msg.textContent=value==='CINE20'?'This code requires a ₹499 ticket subtotal.':'That code is not valid. Try CINE20 on eligible demo orders.';msg.className='field-message error';renderCheckout();}});
  $('#support-form').addEventListener('submit',e=>{e.preventDefault();const desc=$('#support-description').value.trim();if(desc.length<8){$('#support-message').textContent='Add a little more detail so the team can help.';$('#support-message').className='field-message error';return;}const ref=`CS-${Math.floor(2905+Math.random()*900)}`,channel=new FormData(e.target).get('contact-channel');$('#support-message').textContent=`Demo case ${ref} created for “${state.supportCategory}”. Contact preference: ${channel}.`;$('#support-message').className='field-message success';e.target.reset();toast(`Support case ${ref} created`,'success');});
  $('#auth-form').addEventListener('submit',e=>{e.preventDefault();if(state.authMode==='recovery'){setAuthMode('signin');toast('Demo recovery instructions prepared; no email was sent','success');return;}if(state.authMode==='signup'){setAuthMode('verify');return;}if(state.authMode==='verify'){if($('#auth-code').value!=='246810'){toast('Enter the displayed demo code 246810','error');$('#auth-code').focus();return;}toast('Demo contact verified','success');navigate('profile');return;}toast('Signed in for this demo session','success');navigate('profile');});
  $('#admin-role').addEventListener('change',e=>{state.adminRole=e.target.value;if(!(roleSections[state.adminRole]||[]).includes(state.selectedAdmin))state.selectedAdmin='overview';renderAdmin();});
  $('#admin-menu-toggle').addEventListener('click',()=>$('.admin-sidebar').classList.toggle('open'));
  document.addEventListener('input',e=>{if(e.target.matches('[data-admin-search]'))filterAdminTable();});
  document.addEventListener('change',e=>{if(e.target.matches('[data-admin-status]'))filterAdminTable();if(e.target.matches('input[name="payment-method"]'))$$('.payment-method').forEach(x=>x.classList.toggle('selected',x.contains(e.target)));});
  window.addEventListener('hashchange',()=>navigate(location.hash.replace('#',''),true));
  window.addEventListener('keydown',e=>{if(e.key==='/'&&!e.target.matches('input,textarea,select')){e.preventDefault();$('#global-search').focus();}if(e.key==='Escape'&&$('.admin-sidebar.open'))$('.admin-sidebar').classList.remove('open');});
  $('#admin-role').value=state.adminRole;$('#city-label').textContent=state.city;renderUpcoming();navigate(location.hash.replace('#','')||'home',true);
})();
