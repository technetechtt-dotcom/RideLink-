const app = document.querySelector('#app');
const nav = document.querySelector('#nav');
const menuBtn = document.querySelector('#menu');
const PAGES = ['home', 'request', 'offer', 'guest', 'login', 'register', 'dashboard', 'account', 'inbox', 'admin', 'trip', 'booking', 'how', 'safety', 'help', 'terms', 'privacy', 'contact', 'verify', 'recover', 'security', 'documents', 'share', 'company', 'market', 'discover', 'wallet', 'programmes'];
const ICONS = {search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',pin:'<path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/>',car:'<path d="m5 11 2-6h10l2 6M3 12v6h18v-6l-2-1H5l-2 1Zm3 6v2m12-2v2M6 14h2m8 0h2"/>',ticket:'<path d="M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4Z M14 5v3m0 3v2m0 3v3"/>',user:'<circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/>',shield:'<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m8 12 3 3 5-6"/>',arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',plus:'<path d="M12 5v14M5 12h14"/>',clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'};
const ico = name => '<svg class="ui-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(ICONS[name]||ICONS.arrow)+'</svg>';
const TITLES = {home:'Find a ride', request:'Request a lift', offer:'Offer a ride', guest:'Track a booking', login:'Sign in', register:'Create an account', dashboard:'Dashboard', account:'Account', inbox:'Inbox', admin:'Verification', trip:'Trip', booking:'Booking', how:'How it works', safety:'Safety', help:'Help', terms:'Terms', privacy:'Privacy', contact:'Contact', verify:'Verify contact', recover:'Recovery', security:'Administrator MFA', documents:'Documents', share:'Shared journey', company:'Company', market:'Schedules', discover:'Discover', wallet:'Payments', programmes:'Programmes'};
const INT = ['seats', 'trip', 'vehicle', 'id', 'request', 'booking', 'company', 'driver', 'score', 'weekday', 'hour', 'minute', 'payment', 'user', 'enabled'];
const MONEY = ['price', 'budget', 'amount'];
let me = null, cache = {}, renderGen = 0;

const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = v => new Intl.NumberFormat('en-ZA', {style:'currency', currency:'ZAR'}).format((Number(v) || 0) / 100);
const when = v => esc(String(v ?? '').replace('T', ' '));
const field = (name, label, type = 'text', extra = '') => `<label>${label}<input name="${name}" type="${type}" ${extra} required></label>`;
const optionalField = (name, label, type = 'text', extra = '') => `<label>${label}<input name="${name}" type="${type}" ${extra}></label>`;
const area = (name, label, opts = {}) => `<label>${label}<textarea name="${name}" maxlength="${opts.max || 1000}"${opts.required === false ? '' : ' required'}${opts.placeholder ? ` placeholder="${esc(opts.placeholder)}"` : ''}></textarea></label>`;
const opt = (name, label, values, current = '') => `<label>${label}<select name="${name}">${values.map(v => `<option${v === current ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></label>`;
const form = (endpoint, content, label, danger = false) => `<form data-endpoint="${endpoint}">${content}<button${danger ? ' class="danger"' : ''}>${label}</button></form>`;
const hidden = (n, v) => `<input type="hidden" name="${n}" value="${esc(v)}">`;
const act = (endpoint, id, action, label = action, confirm = '') => `<button type="button" class="secondary" data-action="${endpoint}" data-id="${id}" data-value="${esc(action)}"${confirm ? ` data-confirm="${esc(confirm)}"` : ''}>${esc(label)}</button>`;
const tag = text => `<span class="tag">${esc(text)}</span>`;
function pill(status) {
  const label = String(status ?? 'unknown');
  const key = label.toLowerCase();
  const kind = ['approved', 'open', 'accepted', 'completed', 'recorded', 'matched', 'active'].includes(key) ? 'ok' : ['rejected', 'suspended', 'cancelled', 'closed', 'disabled'].includes(key) ? 'bad' : 'warn';
  return `<span class="pill ${kind}">${esc(label)}</span>`;
}
function place(name, label, value) {
  return field(name, label, 'text', `${value ? `value="${esc(value)}"` : ''} list="places" maxlength="200" autocomplete="off"`);
}
function routeFields(values = {}) {
  const dep = values.departure ? `value="${esc(String(values.departure).slice(0, 16))}"` : '';
  const seats = /^\d+$/.test(String(values.seats || '')) ? String(Number(values.seats)) : '1';
  return `<div class="grid">${place('origin', 'Leaving from', values.origin)}${place('destination', 'Going to', values.destination)}${field('departure', 'Departure (SAST)', 'datetime-local', dep)}${field('seats', 'Passenger seats', 'number', `min="1" max="22" value="${seats}"`)}</div>`;
}
function guestFields() {
  if (me) return '';
  return field('name', 'Full name', 'text', 'autocomplete="name" maxlength="200"') + field('phone', 'Mobile number', 'tel', 'autocomplete="tel" maxlength="30" placeholder="082 000 0000"');
}
function offerHref(r) {
  const q = new URLSearchParams({request:String(r.id), origin:r.origin, destination:r.destination, departure:r.departure, seats:String(r.seats)});
  return '#offer?' + q.toString();
}
function safeHash(href) {
  return /^#[a-z0-9/-]+$/.test(String(href || '')) ? href : '#inbox';
}
function toCents(raw) {
  const s = String(raw).trim().replace(',', '.');
  if (!/^\d+(\.\d{1,2})?$/.test(s)) throw Error('Enter a valid amount in rands');
  const [w, f = ''] = s.split('.');
  return Number(w) * 100 + Number((f + '00').slice(0, 2));
}
async function api(path, body) {
  let r;
  try {
    r = await fetch('/api/' + path, body === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
  } catch {
    throw Error('Network error. Check your connection and try again.');
  }
  let d = null;
  try { d = await r.json(); } catch { throw Error('Unexpected server response'); }
  if (!r.ok) throw Error((d && d.error) || 'Request failed');
  return d;
}
function notify(t) {
  const e = document.querySelector('#toast');
  e.textContent = t;
  e.style.display = 'block';
  clearTimeout(e.timer);
  e.timer = setTimeout(() => { e.style.display = 'none'; }, 5000);
}
function parseRoute() {
  const raw = (location.hash || '#home').slice(1);
  const i = raw.indexOf('?');
  const path = i === -1 ? raw : raw.slice(0, i);
  const params = Object.fromEntries(new URLSearchParams(i === -1 ? '' : raw.slice(i + 1)));
  const bits = path.split('/').filter(Boolean);
  return {page:(bits[0] || 'home').toLowerCase(), id:bits[1] || '', params};
}
function go(hash) {
  if (!hash.startsWith('#')) hash = '#' + hash;
  if (location.hash === hash) render();
  else location.hash = hash;
}
function bounce() {
  sessionStorage.setItem('next', location.hash || '#home');
  go('#login');
  return null;
}
function navigation(page) {
  const tr = (key, label) => window.RL ? RL.t(key) : label;
  if (window.RL) RL.applyChrome();
  const link = (href, label) => `<a href="${href}"${page === href.slice(1) ? ' class="active" aria-current="page"' : ''}>${label}</a>`;
  const inbox = me && me.unseen ? `Inbox (${me.unseen})` : 'Inbox';
  const mobile = document.querySelector('#mobileNav');
  const shortcut = (href,label,icon) => '<a href="'+href+'"'+(page===href.slice(1)?' aria-current="page"':'')+'>'+ico(icon)+'<span>'+label+'</span></a>';
  mobile.innerHTML = shortcut('#home','Explore','search')+shortcut('#request','Request','pin')+shortcut('#offer','Offer','plus')+shortcut('#guest','Track','ticket')+(me?shortcut('#dashboard','My trips','grid'):shortcut('#login','Account','user'));
  nav.innerHTML = `${link('#home', tr('find', 'Find a ride'))}${link('#request', tr('request', 'Request a lift'))}${link('#offer', tr('offer', 'Offer a ride'))}${link('#guest', tr('track', 'Track booking'))}${link('#discover', tr('map', 'Map'))}${me ? `${link('#dashboard', tr('dashboard', 'Dashboard'))}${link('#inbox', inbox)}${link('#account', tr('account', 'Account'))}${link('#programmes', tr('more', 'Programmes'))}${me.role === 'admin' ? link('#admin', tr('admin', 'Verification')) : ''}<button type="button" class="secondary" data-action="logout">${tr('signout', 'Sign out')}</button>` : `${link('#login', tr('signin', 'Sign in'))}${link('#register', tr('register', 'Register'))}`}`;
}
function notFound() {
  return `<section class="card compact"><h1>This page is not available</h1><p>That link does not match a RideLink page.</p><a class="btn" href="#home">Find a ride</a><a class="btn secondary" href="#help">Help</a></section>`;
}
function tripCard(t) {
  const book = t.available > 0 && me?.id !== t.uid ? `<details><summary>Request seats</summary><p class="muted">Your name and phone are shared with the driver after you request a seat. They are not shown on the public board.</p>${form('book', hidden('trip', t.id) + guestFields() + field('seats', 'Seats', 'number', `min="1" max="${t.available}" value="1"`), 'Send booking request')}</details>` : '';
  return `<article class="card trip-card"><div class="row">${tag(t.kind)}<span class="review-label">${ico('shield')} Manual review</span></div><div class="route-line"><div class="route-points"><i></i><i></i></div><div><strong>${esc(t.origin)}</strong><strong>${esc(t.destination)}</strong></div></div><p class="trip-meta">${ico('clock')} ${when(t.departure)} SAST</p><p class="trip-meta">${ico('car')} ${esc(t.driver)} · ${esc(t.make)}</p>${t.notes ? `<p class="muted">${esc(t.notes)}</p>` : ''}<div class="row"><span class="money">${money(t.price)} <small>/ seat</small></span><b>${t.available} seats left</b></div><a class="btn secondary" href="#trip/${t.id}">View trip</a>${book}</article>`;
}
function paymentForm(b) {
  if (!['accepted', 'boarded', 'completed'].includes(b.status)) return '';
  const methods = b.total === 0 ? ['Free'] : ['Cash', 'PayShap', 'EFT', 'Card (external)'];
  return `<details><summary>${b.payment === 'recorded' ? 'Update recorded payment' : 'Record external payment'}</summary><p class="muted">RideLink does not collect this money. Record only what was exchanged outside the app.</p>${form('payment', hidden('id', b.id) + opt('method', 'Method', methods, methods.includes(b.method) ? b.method : ''), 'Save payment')}</details>`;
}
function bookingActions(b, role) {
  let html = '';
  if (role === 'passenger' && ['pending', 'accepted'].includes(b.status)) html += act('booking-action', b.id, 'cancelled', 'Cancel booking', 'Cancel this booking?');
  if (role === 'driver' && b.status === 'pending') html += act('booking-action', b.id, 'accepted', 'Accept') + act('booking-action', b.id, 'rejected', 'Decline', 'Decline this request?');
  if (role === 'driver' && b.status === 'accepted') html += form('booking-action',hidden('id',b.id)+hidden('action','boarded')+field('pin','Passenger boarding code','text','inputmode="numeric" pattern="[0-9]{6}" maxlength="6" autocomplete="off"'),'Confirm boarding') + act('booking-action', b.id, 'cancelled', 'Cancel', 'Cancel this booking?');
  if (role === 'driver' && b.status === 'boarded') html += act('booking-action', b.id, 'completed', 'Complete booking');
  if (role === 'driver') html += paymentForm(b);
  return html;
}
function messageThread(messages, endpoint, hiddenHtml, label) {
  const list = (messages || []).map(m => `<div class="bubble${m.mine ? ' mine' : ''}"><strong>${esc(m.name)}</strong>${esc(m.body)}<small>${when(m.created)}</small></div>`).join('') || '<p class="muted">No messages yet.</p>';
  return `<div id="thread" data-count="${(messages || []).length}"><h3>Messages</h3>${list}${form(endpoint, hiddenHtml + area('body', label, {placeholder:'Pickup point, delays, or luggage'}), 'Send message')}</div>`;
}
function matchTrip(t, p) {
  const from = (p.from || '').trim().toLowerCase();
  const to = (p.to || '').trim().toLowerCase();
  const date = (p.date || '').trim();
  const type = (p.type || '').trim();
  if (p.seats && Number(t.available) < Number(p.seats)) return false;
  if (from && !t.origin.toLowerCase().includes(from)) return false;
  if (to && !t.destination.toLowerCase().includes(to)) return false;
  if (date) {
    const day = String(t.departure || '').slice(0, 10);
    if (p.flex === '1') {
      const target = new Date(date + 'T12:00:00');
      const actual = new Date(day + 'T12:00:00');
      if (!day || Number.isNaN(target.getTime()) || Math.abs(target - actual) > 86400000) return false;
    } else if (!String(t.departure).startsWith(date)) return false;
  }
  if (type && type !== 'All' && t.kind !== type) return false;
  return true;
}
function siteLinks() {
  return `<ul class="links"><li><a href="#home">Find a ride</a></li><li><a href="#request">Request a lift</a></li><li><a href="#offer">Offer a ride</a></li><li><a href="#guest">Track a booking</a></li><li><a href="#login">Sign in</a></li><li><a href="#register">Register</a></li><li><a href="#dashboard">Dashboard</a></li><li><a href="#account">Account</a></li><li><a href="#inbox">Inbox</a></li><li><a href="#admin">Verification admin</a></li><li><a href="#verify">Verify contact</a></li><li><a href="#recover">Recovery</a></li><li><a href="#security">Administrator MFA</a></li><li><a href="#documents">Documents</a></li><li><a href="#share">Shared journey</a></li><li><a href="#company">Company</a></li><li><a href="#market">Schedules</a></li><li><a href="#discover">Discover</a></li><li><a href="#wallet">Payments</a></li><li><a href="#programmes">Programmes</a></li><li><a href="#how">How it works</a></li><li><a href="#safety">Safety</a></li><li><a href="#help">Help</a></li><li><a href="#contact">Contact</a></li><li><a href="#terms">Terms</a></li><li><a href="#privacy">Privacy</a></li></ul>`;
}
const INFO = {
  how: {title:'How RideLink works', html:`<p>RideLink lists seats between towns. It does not sell tickets or move money.</p><h2>Passengers</h2><ol class="links"><li><a href="#home">Search open trips</a> or <a href="#request">publish a lift request</a>. An account is optional.</li><li>Request the seats you need. Save the private access code if you are not signed in, then <a href="#guest">track the booking</a>.</li><li>The driver accepts, meets you, and records any payment you make directly to them.</li><li>After boarding, the driver completes the booking. Cancel while it is still pending or accepted.</li></ol><h2>Drivers</h2><ol class="links"><li><a href="#register">Create an account</a> and register a vehicle from the dashboard.</li><li>An administrator approves it only after their own offline checks. Until then, trips cannot be published.</li><li><a href="#offer">Offer a ride</a> or answer a public request with a matching trip.</li><li>Accept passengers, mark boarding, record the external payment, and complete the trip. Add fuel and tolls to see recorded earnings.</li></ol>`},
  safety: {title:'Safety', html:`<p>Approval in RideLink means a person reviewed what the driver submitted. It is not a government identity, licence, or roadworthiness check.</p><ul class="links"><li>Meet in a public place and tell someone your route and departure.</li><li>Compare the vehicle registration with the listing before you get in.</li><li>Share your phone only through a booking. It is not on the public board.</li><li>Keep guest access codes private. Anyone with the code can view or cancel that booking.</li><li>Do not pay anyone who claims to be RideLink. The app never takes card or bank payments.</li><li>Use <a href="#contact">Contact</a> for a safety concern. If you are in danger, contact local emergency services first.</li></ul><p><a href="#terms">Terms</a> · <a href="#privacy">Privacy</a></p>`},
  help: {title:'Help', html:`<div class="faq"><details open><summary>I booked without an account. How do I track it?</summary><p>Open <a href="#guest">Track booking</a> and paste the private access code from the confirmation. From there you can read the status, message the driver, or cancel while the booking is pending or accepted.</p></details><details><summary>Why can I not publish a trip?</summary><p>The vehicle must be approved and the approval date must cover the departure. Register it on the <a href="#dashboard">dashboard</a>, then ask the administrator to record the offline review.</p></details><details><summary>How do prices work?</summary><p>Prices are rand per seat. Zero means a free lift. RideLink stores cents and does not transfer the money.</p></details><details><summary>How do I answer a lift request?</summary><p>On <a href="#offer">Offer a ride</a>, choose Offer this trip. The towns stay tied to that request. Publishing the trip marks the request as matched.</p></details><details><summary>How do I cancel?</summary><p>Passengers cancel pending or accepted bookings from the dashboard, the booking page, or the guest tracker. Drivers can cancel an open trip before anyone is marked boarded. Withdrawing a lift request is on the dashboard.</p></details><details><summary>I forgot my password.</summary><p>Use <a href="#recover">Recovery</a> to reset a password or to replace a guest access code. Email and SMS are sent when the server is configured for them. A development server shows the code once. Signed-in people can also change a password under <a href="#account">Account</a>.</p></details></div><h2>Every page</h2>${siteLinks()}<p>Search results and the dashboard link to the trip and the booking those buttons open. A removed trip or booking shows a not-available message instead of a blank page.</p>`},
  terms: {title:'Terms', html:`<p>These terms apply to this RideLink server. Last updated 26 November 2026.</p><h2>What RideLink is</h2><p>RideLink is a listing and coordination tool. It is not a bus operator, taxi association, insurer, bank, or identity authority. Drivers and passengers make their own arrangements.</p><h2>Accounts</h2><p>Keep your password private. You are responsible for bookings made with your account or with a guest access code you hold. An administrator may suspend an account that is misused.</p><h2>Listings</h2><p>Do not publish a seat you cannot honour. Vehicle approval is a manual record entered by the operator. It does not certify a licence, permit, or insurance policy.</p><h2>Money</h2><p>Fares are paid outside RideLink. Payment records are notes the driver enters. They are not receipts from a payment provider and they are not a payout.</p><h2>Cancellations</h2><p>Pending and accepted bookings can be cancelled in the app. Completing a trip marks boarded passengers completed and cancels bookings that were still pending or only accepted.</p><h2>Acceptable use</h2><p>Do not post another person's identity number, card number, or password. Do not use the contact form to harass anyone.</p><p>Questions go through <a href="#contact">Contact</a>.</p>`},
  privacy: {title:'Privacy', html:`<p>This server stores only what the RideLink operator needs to run listings, bookings, and support. Last updated 26 November 2026.</p><h2>What is stored</h2><ul class="links"><li>Account name, email, phone, and a hashed password.</li><li>Vehicle details and the notes you type for review. Do not put identity numbers in those notes.</li><li>Trips, lift requests, bookings, messages, expenses, and support messages.</li><li>A session cookie named sid. It is HttpOnly, lasts seven days, and is not used for advertising.</li></ul><h2>Who can see it</h2><p>Trip search shows the driver first name, towns, time, vehicle, and notes the driver chose to publish. Phone numbers are shared between the passenger and the driver on a booking, not on the public board. Guest access codes are shown once and are not stored in the browser by RideLink.</p><h2>Your choices</h2><p>Signed-in people can update their name and phone, change their password, or <a href="#account">delete the account</a>. Deletion removes sign-in and the phone number. Bookings already shared with someone else stay, with the name shown as Deleted user, so their record still makes sense.</p><p>Privacy requests can also be sent through <a href="#contact">Contact</a>. The operator of this server is the responsible party for the database on this machine.</p>`}
};

function showGuest(r) {
  const box = document.querySelector('#guestResult');
  if (!box) return;
  const booking = Object.prototype.hasOwnProperty.call(r, 'total');
  const cancellable = !!r.cancellable;
  box.innerHTML = `${r.boarding_code?`<div class="notice"><b>Boarding code: ${esc(r.boarding_code)}</b><p>Show this only to your driver when entering the vehicle.</p></div>`:''}<div class="record"><b>${esc(r.origin)} → ${esc(r.destination)}</b><p>${when(r.departure)} · ${pill(r.status)} · ${esc(r.seats)} seats</p>${booking ? `<p>${money(r.total)} · ${esc(r.payment)}</p>` : `<p>Budget ${money(r.budget)} per seat</p>`}${r.driver ? `<p>Driver: ${esc(r.driver)}${r.driver_phone ? ' · ' + esc(r.driver_phone) : ''}</p>` : ''}${r.driver && !r.driver_phone && booking ? '<p class="muted">The driver phone number appears here after the booking is accepted.</p>' : ''}</div>${cancellable ? '<button type="button" class="secondary" data-action="guest-action" data-value="cancelled" data-confirm="Cancel this request?">Cancel</button>' : ''}${booking ? messageThread(r.messages, 'guest-message', '', 'Message to the driver') : ''}`;
}

async function viewHome(params) {
  const trips = await api('trips');
  cache.trips = trips;
  const shown = trips.filter(t => matchTrip(t, params));
  const empty = !trips.length ? '<p>No rides advertised yet. <a href="#request">Request a lift</a> or <a href="#offer">offer a journey</a>.</p>' : '<p>No matching rides. <a href="#request">Request a lift</a> or clear the search.</p>';
  const active = Object.values(params).some(Boolean);
  const quickRoutes = [['Johannesburg','Pretoria'],['Kimberley','Bloemfontein'],['Cape Town','George'],['Durban','Johannesburg']];
  return `<section class="hero"><div class="hero-copy"><span class="eyebrow">THE ROAD IS BETTER TOGETHER</span><h1>Every journey.<br><em>More possibilities.</em></h1><p>Find your next ride across South Africa. Share a seat, connect with a driver, or offer a journey of your own.</p><div class="hero-links"><a class="btn hero-primary" href="#offer">${ico('plus')} Offer a ride</a><a class="hero-text" href="#discover">Map ${ico('arrow')}</a><a class="hero-text" href="#how">How it works ${ico('arrow')}</a></div></div><div class="hero-art" aria-hidden="true"><svg viewBox="0 0 480 280" fill="none"><defs><linearGradient id="land" x2="0" y2="1"><stop stop-color="#396b57"/><stop offset="1" stop-color="#163e35"/></linearGradient></defs><circle cx="360" cy="67" r="44" fill="#e9c785"/><path d="M0 180 100 88l83 75 80-98 112 104 105-52v163H0Z" fill="#32604e"/><path d="M0 210 95 145l90 40 117-66 178 66v95H0Z" fill="#47745d"/><path d="M0 226Q165 150 263 206T480 197v83H0Z" fill="#183e35"/><path d="M93 280Q320 214 276 191T310 147" stroke="#c8d9c8" stroke-width="42"/><path d="M93 280Q320 214 276 191T310 147" stroke="#3c4b48" stroke-width="32"/><path d="M93 280Q320 214 276 191T310 147" stroke="#f2d49b" stroke-width="2.5" stroke-dasharray="13 12"/><path d="M212 224h65l12 14v14h-94v-15l17-13Z" fill="#d5ecb3"/><path d="m219 224 11-15h31l12 15Z" fill="#a9d7c8"/><circle cx="214" cy="251" r="9" fill="#142c28"/><circle cx="271" cy="251" r="9" fill="#142c28"/></svg><span class="art-label">MADE FOR THE JOURNEY</span></div></section>
  <section class="card search-card"><div class="search-heading"><div><span class="section-kicker">PLAN YOUR NEXT MOVE</span><h2>Where are you going?</h2></div><span class="guest-note">${ico('ticket')} No account needed to book</span></div><form data-search="rides"><div class="search-fields">${optionalField('from','Leaving from','text',`list="places" placeholder="e.g. Kimberley" value="${esc(params.from || '')}"`)}${optionalField('to','Going to','text',`list="places" placeholder="e.g. Bloemfontein" value="${esc(params.to || '')}"`)}${optionalField('date','Travel date','date',`value="${esc(params.date || '')}"`)}${opt('type','Transport type',['All','Private motorist','Long-distance taxi','Seven-seater','Shuttle'],params.type || 'All')}${optionalField('seats','Seats needed','number',`min="1" max="22" value="${esc(params.seats||'')}"`)}<label class="check"><input name="flex" type="checkbox" value="1"${params.flex === '1' ? ' checked' : ''}> Flexible date, one day either side</label><button>${ico('search')} Search rides</button></div></form></section>
  <div class="quick-routes"><span>Explore routes</span>${quickRoutes.map(([from,to])=>`<a href="#home?${new URLSearchParams({from,to})}">${esc(from)} ${ico('arrow')} ${esc(to)}</a>`).join('')}</div>
  <section class="departures"><div class="section-heading"><div><span class="section-kicker">FIND YOUR SEAT</span><h2>${active?'Search results':'Upcoming departures'}</h2><p class="muted">${shown.length} matching ${shown.length===1?'journey':'journeys'}</p></div>${active?'<a class="btn secondary" href="#home">Clear filters</a>':''}</div><div class="grid trip-grid" id="trips">${shown.map(tripCard).join('') || `<section class="card empty-state"><div class="empty-icon">${ico('car')}</div><h3>${trips.length?'No matching journeys':'Your next journey starts here'}</h3><p>${empty}</p><a class="btn" href="#request">Request a lift</a></section>`}</div></section>
  <section class="feature-grid"><a class="feature-card" href="#request"><span class="feature-icon">${ico('pin')}</span><h3>Need a lift?</h3><p>Tell drivers where you want to go.</p><span>Request a lift ${ico('arrow')}</span></a><a class="feature-card" href="#offer"><span class="feature-icon">${ico('car')}</span><h3>Have a spare seat?</h3><p>Offer a journey and share travel costs.</p><span>Offer a ride ${ico('arrow')}</span></a><a class="feature-card" href="#safety"><span class="feature-icon">${ico('shield')}</span><h3>Travel informed</h3><p>Understand vehicle reviews and safer travel practices.</p><span>Safety guide ${ico('arrow')}</span></a></section>`;

}
function viewAuth(page) {
  const register = page === 'register';
  return `<section class="card compact"><h1>${register ? 'Create your account' : 'Welcome back'}</h1><p>One account covers commuting and offering rides. You can also <a href="#home">continue without an account</a>.</p>${form(page, (register ? field('name', 'Full name', 'text', 'autocomplete="name" maxlength="200"') + field('phone', 'Mobile number', 'tel', 'autocomplete="tel" maxlength="30"') + optionalField('referral', 'Referral code', 'text', 'maxlength="32"') : '') + field('email', 'Email', 'email', 'autocomplete="email" maxlength="200"') + field('password', 'Password', 'password', `${register ? 'minlength="10" autocomplete="new-password"' : 'autocomplete="current-password"'} maxlength="128"`) + (register ? '' : optionalField('otp', 'Administrator authentication code (if required)', 'text', 'inputmode="numeric" maxlength="6" autocomplete="one-time-code"')), register ? 'Create account' : 'Sign in')}${register ? '<p>By creating an account you agree to the <a href="#terms">Terms</a> and <a href="#privacy">Privacy policy</a>.</p>' : '<p><a href="#recover">Forgot password or guest access code?</a></p>'}</section>`;
}
function viewRequest() {
  return `<section class="card"><h1>Request a lift</h1><p>Tell drivers where you need to go. Your name and phone stay off the public board.</p>${form('request', routeFields() + guestFields() + field('budget', 'Maximum price per seat (R)', 'number', 'min="0" step="0.01" value="0" inputmode="decimal"'), 'Publish request')}</section>`;
}
function viewGuest() {
  return `<section class="card compact"><h1>Track a guest booking or request</h1><p>Enter the private access code from your confirmation. Signed-in bookings are also on the <a href="#dashboard">dashboard</a>.</p>${form('guest', field('secret', 'Private access code', 'text', 'autocomplete="off" maxlength="200"'), 'View status')}<div id="guestResult"></div></section>`;
}
async function viewOffer(params) {
  const requests = await api('requests');
  const demand = await api('demand');
  const linked = params.request && /^\d+$/.test(params.request) ? `<div class="notice">This journey answers public request #${esc(params.request)}. Keep the same departure and arrival towns.</div>` : '';
  let publish;
  if (!me) publish = `<section class="card"><h2>Publish a journey</h2><p>Create an account and get a vehicle approved before a trip can go live.</p><a class="btn" href="#register" data-next="1">Create account</a><a class="btn secondary" href="#login" data-next="1">Sign in</a></section>`;
  else {
    const d = await api('dashboard');
    const approved = d.vehicles.filter(v => v.status === 'approved');
    publish = `<section class="card"><h2>Publish a journey</h2>${linked}${approved.length ? form('trip', `<label>Vehicle<select name="vehicle">${approved.map(v => `<option value="${v.id}">${esc(v.make)} · ${esc(v.plate)}</option>`).join('')}</select></label>` + (params.request && /^\d+$/.test(params.request) ? hidden('request', params.request) : '') + routeFields(params) + field('price', 'Price per seat (R, zero for a free lift)', 'number', 'min="0" step="0.01" value="0" inputmode="decimal"') + optionalField('pickup', 'Pickup point', 'text', 'maxlength="200"') + optionalField('dropoff', 'Drop-off point', 'text', 'maxlength="200"') + optionalField('region', 'Region code', 'text', 'maxlength="16" placeholder="National"') + area('notes', 'Pickup details / journey notes', {required:false, placeholder:'Pickup point, luggage, stops'}), 'Publish journey') : '<p>No approved vehicle covers new trips yet.</p><a class="btn" href="#dashboard">Register a vehicle</a>'}</section>`;
  }
  const cards = requests.map(r => `<article class="card"><div class="route">${esc(r.origin)} → ${esc(r.destination)}</div><p>${when(r.departure)} · ${esc(r.seats)} seats</p><b>Budget ${money(r.budget)} per seat</b><p><a class="btn" href="${offerHref(r)}">Offer this trip</a></p></article>`).join('') || '<p>No open requests.</p>';
  return `<h1>Offer a ride</h1><div class="notice">Only an approved vehicle with a review date that covers the departure can be published. Approval is a manual record, not an official identity check.</div>${publish}<h2>Unmet route demand</h2><section class="card">${demand.map(d=>`<div class="record"><b>${esc(d.origin)} → ${esc(d.destination)}</b><p>${esc(d.seats)} requested seats · ${esc(d.requests)} requests</p></div>`).join('')||'<p>Demand summaries appear when at least three open requests share a route.</p>'}</section><h2>Public ride requests</h2><div class="grid">${cards}</div>`;
}
async function viewTrip(id) {
  if (!/^\d+$/.test(id)) return notFound();
  let t;
  try { t = await api('trip?id=' + id); } catch (e) { return `<section class="card compact"><h1>Trip not available</h1><p>${esc(e.message)}</p><a class="btn" href="#home">Find a ride</a></section>`; }
  const mine = me?.id === t.uid;
  const reliability = await api('reliability?id='+t.uid);
  const book = t.bookable ? `<h2>Request seats</h2><p class="muted">Your name and phone are shared with the driver, not on the public board.</p>${form('book', hidden('trip', t.id) + guestFields() + field('seats', 'Seats', 'number', `min="1" max="${t.available}" value="1"`), 'Send booking request')}` : mine ? '<p>This is your trip. Manage passengers from the <a href="#dashboard">dashboard</a>.</p>' : '<p>This trip is not open for new seats.</p>';
  const wait = me && !mine ? form('waitlist', hidden('trip', t.id) + field('seats', 'Seats to wait for', 'number', 'min="1" max="22" value="1"'), 'Join the waiting list') : '';
  return `<p><a href="#home">Back to search</a></p><article class="card"><div class="row">${tag(t.kind)}${pill(t.status)}${t.place_verified ? tag('Verified stops') : ''}</div><h1 class="route">${esc(t.origin)} → ${esc(t.destination)}</h1><p>${when(t.departure)} SAST · ${esc(t.region || 'National')}</p><p>${esc(t.driver)} · ${esc(t.make)}</p><div class="record"><b>Recorded journey history</b><p>${esc(reliability.completed_trips)} completed trips · ${esc(reliability.cancelled_trips)} cancelled trips · ${esc(reliability.completed_bookings)} completed bookings</p><small>These are platform records, not a safety rating.</small></div>${t.pickup || t.dropoff ? `<p>Pickup ${esc(t.pickup || 'not set')} · Drop-off ${esc(t.dropoff || 'not set')}</p>` : ''}<p class="muted">The driver and vehicle need a current manual approval before a trip is listed. That is not a government identity or roadworthiness guarantee.</p>${t.notes ? `<p>${esc(t.notes)}</p>` : ''}<div class="row"><span class="money">${money(t.price)} <small>/ seat</small></span><b>${t.available} of ${esc(t.seats)} seats left</b></div>${book}${t.bookable ? '' : wait}</article>`;
}
async function viewDashboard(params = {}) {
  let d;
  try {
    d = await api('dashboard');
    localStorage.setItem('ridelink-offline-trips', JSON.stringify({saved: new Date().toISOString(), trips: d.trips, bookings: d.bookings}));
  } catch (e) {
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem('ridelink-offline-trips') || 'null'); } catch { saved = null; }
    if (!saved) throw e;
    return `<section class="card"><h1>Offline journey information</h1><p>The network request failed. These trips were saved on this device at ${esc(saved.saved)}.</p>${(saved.trips || []).map(t => `<div class="record">${esc(t.origin)} → ${esc(t.destination)} · ${when(t.departure)} · ${pill(t.status)}</div>`).join('') || '<p>No saved trips.</p>'}</section>`;
  }
  const income = d.incoming.filter(b => b.payment === 'recorded' && b.status !== 'cancelled').reduce((s, b) => s + b.total, 0);
  const spend = d.bookings.filter(b => b.payment === 'recorded' && b.status !== 'cancelled').reduce((s, b) => s + b.total, 0);
  const cost = d.expenses.reduce((s, e) => s + e.amount, 0);
  const stats = [['Commuter spending', money(spend)], ['Driver receipts', money(income)], ['Operating expenses', money(cost)], ['Net recorded earnings', money(income - cost)], ['Completed rides as passenger', d.bookings.filter(b => b.status === 'completed').length], ['Completed driving trips', d.trips.filter(t => t.status === 'completed').length]];
  const driverMode = params.mode === 'driver';
  const saved = driverMode ? [] : await api('saved-routes');
  const insights = driverMode ? await api('operator-insights') : null;
  const filteredStats = driverMode ? stats.filter(([l])=>!['Commuter spending','Completed rides as passenger'].includes(l)) : stats.filter(([l])=>['Commuter spending','Completed rides as passenger'].includes(l));
  const tabs = `<div class="workspace-tabs"><a href="#dashboard" class="${driverMode?'':'selected'}">Passenger workspace</a><a href="#dashboard?mode=driver" class="${driverMode?'selected':''}">Driver workspace</a></div>`;
  const passengerContent = `<h2>My passenger bookings</h2><section class="card">${d.bookings.map(b => `<div class="record"><div class="row"><b>${esc(b.origin)} → ${esc(b.destination)}</b><b>${money(b.total)}</b></div><p>${when(b.departure)} · ${esc(b.seats)} seats · ${pill(b.status)} · ${esc(b.payment)}</p><a href="#booking/${b.id}">Open booking</a> ${bookingActions(b, 'passenger')}</div>`).join('') || '<p>No bookings yet. <a href="#home">Find a ride</a>.</p>'}</section><h2>My lift requests</h2><section class="card">${d.requests.map(r => `<div class="record">${esc(r.origin)} → ${esc(r.destination)} · ${when(r.departure)} · ${pill(r.status)} ${r.trip ? `<a href="#trip/${r.trip}">View offered trip</a>` : ''} ${['open', 'matched'].includes(r.status) ? act('request-action', r.id, 'cancelled', 'Withdraw', 'Withdraw this request?') : ''}</div>`).join('') || '<p>No requests yet. <a href="#request">Request a lift</a>.</p>'}</section><h2>Saved routes & alerts</h2><section class="card">${form('saved-route',hidden('action','save')+place('origin','Leaving from')+place('destination','Going to'),'Save route')}${saved.map(v=>`<div class="record"><b>${esc(v.origin)} → ${esc(v.destination)}</b> <a href="#home?${new URLSearchParams({from:v.origin,to:v.destination})}">Search</a>${form('saved-route',hidden('action','remove')+hidden('origin',v.origin)+hidden('destination',v.destination),'Remove')}</div>`).join('')||'<p>No saved routes. Save a route to receive in-app alerts for new journeys.</p>'}</section>`;
  const driverContent = `<div class="row"><h2 id="vehicles">My vehicles and verification</h2><a class="btn" href="#offer">Offer a ride</a></div><div class="grid"><section class="card"><h3>Register a vehicle</h3>${form('vehicle', field('make', 'Vehicle make and model', 'text', 'maxlength="200"') + field('plate', 'Registration number', 'text', 'maxlength="20"') + field('seats', 'Legal passenger capacity', 'number', 'min="1" max="22"') + opt('kind', 'Provider type', ['Private motorist', 'Long-distance taxi', 'Seven-seater', 'Shuttle']) + area('notes', 'Verification notes', {placeholder:'Say how the offline review was arranged. Do not include ID numbers.'}), 'Submit for manual review')}</section><section class="card"><h3>Review status</h3>${d.vehicles.map(v => `<div class="record"><b>${esc(v.make)} · ${esc(v.plate)}</b><p>${pill(v.status)} ${v.expiry ? 'Review expiry ' + esc(v.expiry) : 'Awaiting a decision'}</p></div>`).join('') || '<p>No vehicles registered.</p>'}<small>Approval is a manual review record, not an official identity or roadworthiness guarantee.</small></section></div><h2>My driving trips</h2><section class="card">${d.trips.map(t => `<div class="record"><b><a href="#trip/${t.id}">${esc(t.origin)} → ${esc(t.destination)}</a></b><p>${when(t.departure)} · ${pill(t.status)} · ${money(t.price)} / seat</p>${t.status === 'open' ? act('trip-start', t.id, 'enroute', 'Start journey') + act('complete-trip', t.id, 'completed', 'Complete trip', 'Complete this trip? Boarded passengers are marked completed. Pending and accepted bookings are cancelled.') + act('cancel-trip', t.id, 'cancelled', 'Cancel trip', 'Cancel this trip and its open bookings?') + form('contacts', hidden('trip', t.id) + field('name', 'Trusted contact', 'text', 'maxlength="200"') + field('phone', 'Contact phone', 'tel', 'maxlength="30"'), 'Create share link') : ''}${t.status === 'enroute' ? form('track', hidden('trip', t.id) + field('lat', 'Latitude', 'text', 'inputmode="decimal"') + field('lng', 'Longitude', 'text', 'inputmode="decimal"'), 'Report position') + form('contacts', hidden('trip', t.id) + field('name', 'Trusted contact', 'text', 'maxlength="200"') + field('phone', 'Contact phone', 'tel', 'maxlength="30"'), 'Create share link') + act('complete-trip', t.id, 'completed', 'Complete trip', 'Complete this trip?') : ''}<details><summary>Record expense</summary>${form('expense', hidden('trip', t.id) + opt('category', 'Category', ['Fuel', 'Tolls', 'Maintenance', 'Insurance', 'Other']) + field('amount', 'Amount (R)', 'number', 'min="0.01" step="0.01" inputmode="decimal"'), 'Save expense')}</details></div>`).join('') || '<p>No driving trips yet. <a href="#offer">Offer a ride</a>.</p>'}</section><h2>Incoming bookings</h2><section class="card">${d.incoming.map(b => `<div class="record"><div class="row"><b>${esc(b.name)} · ${esc(b.seats)} seats</b><b>${money(b.total)}</b></div><p>${esc(b.origin)} → ${esc(b.destination)} · ${pill(b.status)} · ${esc(b.payment)}${b.phone ? ' · ' + esc(b.phone) : ''}</p><a href="#booking/${b.id}">Open booking</a> ${bookingActions(b, 'driver')}</div>`).join('') || '<p>No incoming bookings.</p>'}</section><h2>Expense ledger</h2><section class="card">${d.expenses.map(e => `<div class="record"><a href="#trip/${e.trip}">Trip #${esc(e.trip)}</a> · ${esc(e.category)} · ${money(e.amount)} · ${when(String(e.created).slice(0, 10))}</div>`).join('') || '<p>No expenses recorded.</p>'}</section><h2>Journey profitability & seat occupancy</h2><section class="card">${(insights?.trips||[]).map(t=>`<div class="record"><b>${esc(t.origin)} → ${esc(t.destination)}</b><p>${esc(t.reserved)} / ${esc(t.seats)} seats reserved · ${money(t.receipts-t.costs)} net recorded earnings</p><small>Receipts ${money(t.receipts)} · expenses ${money(t.costs)} · ${esc(t.status)}</small></div>`).join('')||'<p>No trip records yet.</p>'}</section><h2>Unmet demand</h2><section class="card">${(insights?.demand||[]).map(t=>`<div class="record"><b>${esc(t.origin)} → ${esc(t.destination)}</b><p>${esc(t.seats)} requested seats · ${esc(t.requests)} requests</p></div>`).join('')||'<p>No aggregated demand yet.</p>'}</section>`;
  return `<section class="workspace-head"><span class="eyebrow">YOUR RIDELINK WORKSPACE</span><h1>${driverMode?'Manage your journeys':'Your next journey starts here'}</h1><p>Welcome, ${esc(me.name)}. ${driverMode?'Manage vehicles, bookings and recorded earnings.':'Manage bookings, requests and saved routes.'}</p><a class="btn" href="${driverMode?'#offer':'#home'}">${driverMode?'Offer a ride':'Find a ride'}</a></section>${tabs}<div class="grid workspace-stats">${filteredStats.map(([l,v])=>`<section class="card"><small>${l}</small><div class="stat">${v}</div></section>`).join('')}</div><p class="muted">All-time manually recorded payments, not a bank statement. <a href="#account">Account settings</a> · <a href="#safety">Safety centre</a></p>${driverMode?driverContent:passengerContent}`;

}
async function viewBooking(id) {
  if (!/^\d+$/.test(id)) return notFound();
  let b;
  try { b = await api('booking?id=' + id); } catch (e) { return `<section class="card compact"><h1>Booking not available</h1><p>${esc(e.message)}</p><a class="btn" href="#dashboard">Dashboard</a></section>`; }
  const extra = `${b.status === 'completed' ? form('ratings', hidden('booking', b.id) + field('score', 'Score from 1 to 5', 'number', 'min="1" max="5"') + field('comment', 'Comment', 'text', 'maxlength="500"'), 'Save rating') : ''}${b.role === 'passenger' && b.total > 0 && ['accepted', 'boarded', 'completed'].includes(b.status) ? form('pay', hidden('booking', b.id), 'Create payment') : ''}${form('disputes', hidden('booking', b.id) + field('reason', 'Dispute', 'text', 'maxlength="1000"'), 'Open dispute')}`;
  return `<p><a href="#dashboard">Back to dashboard</a> · <a href="#trip/${b.trip}">View trip</a></p><section class="card"><h1>${esc(b.origin)} → ${esc(b.destination)}</h1><p>${when(b.departure)} · ${esc(b.seats)} seats · ${money(b.total)}</p><p>${pill(b.status)} · ${esc(b.payment)}${b.method ? ' · ' + esc(b.method) : ''}</p>${b.role === 'driver' ? `<p>${esc(b.name)}${b.phone ? ' · ' + esc(b.phone) : ''}</p>` : ''}${b.boarding_code?`<div class="notice"><b>Boarding code: ${esc(b.boarding_code)}</b><p>Show this only to your driver at boarding.</p></div>`:''}${bookingActions(b, b.role)}${extra}${messageThread(b.messages, 'message', hidden('booking', b.id), 'Message')}</section>`;
}
function viewAccount() {
  return `<h1>Account</h1><p><a href="#verify">Verify email and phone</a> · <a href="#documents">Identity documents</a> · <a href="#company">Company and fleet</a> · <a href="#market">Schedules</a> · <a href="#wallet">Payments</a> · <a href="#programmes">Programmes</a>${me.role === 'admin' ? ' · <a href="#security">MFA</a>' : ''}</p><section class="card"><h2>Profile</h2><p class="muted">${esc(me.email)}. ${me.email_verified ? 'Email verified.' : 'Email not verified yet.'} ${me.phone_verified ? 'Phone verified.' : 'Phone not verified yet.'} Referral code <code>${esc(me.referral || '')}</code>.</p>${form('account', field('name', 'Full name', 'text', `autocomplete="name" maxlength="200" value="${esc(me.name)}"`) + field('phone', 'Mobile number', 'tel', `autocomplete="tel" maxlength="30" value="${esc(me.phone)}"`), 'Save profile')}</section><section class="card"><h2>Password</h2>${form('password', field('current', 'Current password', 'password', 'autocomplete="current-password" maxlength="128"') + field('password', 'New password', 'password', 'minlength="10" autocomplete="new-password" maxlength="128"'), 'Change password')}<p class="muted">Other sessions are signed out. This browser stays signed in.</p></section><section class="card"><h2>Delete account</h2><p>This removes sign-in and your phone number. Bookings already shared with a driver or passenger remain, with your name shown as Deleted user.</p>${form('account/delete', field('confirm', 'Type DELETE to confirm', 'text', 'autocomplete="off"') + field('password', 'Password', 'password', 'autocomplete="current-password" maxlength="128"'), 'Delete account', true)}</section>`;
}
async function viewInbox() {
  const items = await api('notifications');
  await api('notifications/read', {});
  me = await api('me');
  navigation('inbox');
  if (!items.length) return `<h1>Inbox</h1><section class="card"><p>No notifications yet. Booking updates and messages will show up here.</p><a class="btn" href="#dashboard">Dashboard</a></section>`;
  return `<h1>Inbox</h1><section class="card">${items.map(n => `<div class="record"><a href="${esc(safeHash(n.href))}">${esc(n.body)}</a><br><small>${when(n.created)}</small></div>`).join('')}</section>`;
}
async function viewAdmin() {
  if (me.role !== 'admin') return `<section class="card compact"><h1>Administrators only</h1><p>This account cannot open verification.</p><a class="btn" href="#dashboard">Dashboard</a></section>`;
  const data = await api('admin');
  const counts = data.counts || {};
  const gates = await api('compliance');
  const metrics = await api('metrics');
  return `<h1>Trust and safety</h1><p><a href="#documents">Documents</a> · <a href="#security">MFA</a> · <a href="#programmes">Regions and retention</a> · <a href="#wallet">Payments</a></p><div class="notice">Approve a vehicle only after you have reviewed identity, licence, ownership, insurance, and any permit yourself. Nothing here checks those documents automatically.</div><section class="card">${(gates.gates || []).map(g => `<div class="record"><b>${esc(g.id)}</b> · ${esc(g.status)}<p>${esc(g.detail)}</p></div>`).join('')}<p>Requests recorded in this process: ${esc(metrics.metrics && metrics.metrics.requests)} · database pool ${esc(metrics.pool)}.</p><p><a href="#programmes">Run retention</a></p></section><div class="grid">${[['Active accounts', counts.users || 0], ['Open trips', counts.trips || 0], ['Open requests', counts.requests || 0], ['Live bookings', counts.bookings || 0]].map(([l, v]) => `<section class="card"><small>${l}</small><div class="stat">${esc(v)}</div></section>`).join('')}</div><h2>Incident review queue</h2><section class="card">${(data.incidents||[]).map(i=>`<div class="record"><b>${esc(i.category)} · ${pill(i.status)}</b><p>${esc(i.description)}</p>${form('incident-review',hidden('ref',i.ref)+opt('status','Decision',['reviewing','resolved']),'Update report')}</div>`).join('')||'<p>No reports.</p>'}</section><h2>Vehicle applications</h2>${(data.vehicles || []).map(v => `<section class="card"><h3>${esc(v.make)} · ${esc(v.plate)}</h3><p>${esc(v.name)} · ${esc(v.email)} · ${esc(v.kind)} · ${pill(v.status)}</p><p>${esc(v.notes)}</p><details><summary>Record individual compliance review</summary>${form('compliance-review',hidden('vehicle',v.id)+opt('category','Review category',['identity','licence','ownership','insurance','permit','route_permission'])+opt('decision','Decision',['approved','rejected','not_applicable'])+field('expiry','Review expiry','date')+field('evidence_ref','Internal evidence reference (no identity numbers)','text','maxlength="120"'),'Save review')}</details>${(data.reviews||[]).filter(x=>x.vehicle===v.id).map(x=>`<p>${esc(x.category)} · ${pill(x.decision)} · ${esc(x.expiry)}</p>`).join('')}${form('verify', hidden('vehicle', v.id) + opt('status', 'Decision', ['approved', 'rejected', 'suspended'], v.status && ['approved', 'rejected', 'suspended'].includes(v.status) ? v.status : 'approved') + field('expiry', 'Review valid until', 'date', v.expiry ? `value="${esc(v.expiry)}"` : ''), 'Save decision')}</section>`).join('') || '<p>No applications.</p>'}<h2>People</h2><section class="card">${(data.users || []).map(u => `<div class="record"><b>${esc(u.name)}</b> · ${esc(u.email)} · ${esc(u.role)} · ${u.active ? pill('active') : pill('suspended')}${u.role === 'admin' ? '' : u.active ? act('user-status', u.id, 'suspend', 'Suspend', 'Suspend this account?') : act('user-status', u.id, 'restore', 'Restore')}</div>`).join('')}</section><h2>Support</h2><section class="card">${(data.support || []).map(s => `<div class="record"><b>${esc(s.name)}</b> · ${esc(s.email)} · ${pill(s.status)}<p>${esc(s.message)}</p><small>${when(s.created)}</small>${s.status === 'open' ? act('support-close', s.id, 'closed', 'Mark closed') : ''}</div>`).join('') || '<p>No messages.</p>'}</section><h2>Audit log</h2><section class="card">${(data.audits || []).map(a => `<div class="record">${esc(a.created)} · ${esc(a.email || 'system')} · ${esc(a.action)} · #${esc(a.target)}</div>`).join('') || '<p>No admin actions yet.</p>'}</section>`;
}
async function viewSafety() {
  const d=await api('safety-center');
  return `<h1>Safety centre</h1><div class="notice">If you are in immediate danger, contact emergency services directly. Reports here are not monitored as an emergency dispatch service.</div><section class="card"><h2>Report a concern</h2>${form('incident',opt('category','Category',['Safety concern','Harassment','Fraud','Transport complaint','Other'])+area('description','What happened?',{max:2000}),'Submit report')}</section><section class="card"><h2>My reports</h2>${d.incidents.map(i=>`<div class="record">${esc(i.category)} · ${pill(i.status)} · ${when(i.created)}</div>`).join('')||'<p>No reports submitted.</p>'}</section><section class="card"><h2>Contact restrictions</h2>${form('block-user',field('id','Account reference','number','min="1"')+opt('action','Action',['block','unblock']),'Save restriction')}${d.blocks.map(b=>`<p>Blocked account #${esc(b.blocked)}</p>`).join('')}</section><section class="card"><h2>Vehicle compliance reviews</h2>${d.reviews.map(v=>`<div class="record">Vehicle #${esc(v.vehicle)} · ${esc(v.category)} · ${pill(v.decision)} · expires ${esc(v.expiry)}</div>`).join('')||'<p>No structured reviews yet.</p>'}</section><section class="card prose">${INFO.safety.html}</section>`;
}
function viewContact() {
  const who = me ? `<p>Signed in as ${esc(me.name)} · ${esc(me.email)}.</p>` : field('name', 'Your name', 'text', 'autocomplete="name" maxlength="200"') + field('email', 'Email', 'email', 'autocomplete="email" maxlength="200"');
  return `<article class="card prose"><h1>Contact</h1><p>Safety concerns, privacy requests, and operator questions are stored for the administrator of this server. RideLink does not send email on its own. See the <a href="#privacy">Privacy policy</a>.</p>${form('support', who + area('message', 'Message', {max:2000}), 'Send message')}</article>`;
}
async function view(page, id, params) {
  if (!PAGES.includes(page)) return notFound();
  if ((page === 'login' || page === 'register') && me) { sessionStorage.removeItem('next'); go('#dashboard'); return null; }
  if (page === 'home') return viewHome(params);
  if (page === 'request') return viewRequest();
  if (page === 'offer') return viewOffer(params);
  if (page === 'guest') return viewGuest();
  if (page === 'login' || page === 'register') return viewAuth(page);
  if (page === 'dashboard') return me ? viewDashboard(params) : bounce();
  if (page === 'account') return me ? viewAccount() : bounce();
  if (page === 'inbox') return me ? viewInbox() : bounce();
  if (page === 'admin') return me ? viewAdmin() : bounce();
  if (page === 'trip') return viewTrip(id);
  if (page === 'booking') return me ? viewBooking(id) : bounce();
  if (page === 'safety' && me) return viewSafety();
  if (page === 'verify') return me ? RL.page(page, id, params) : bounce();
  if (page === 'recover') return RL.page(page, id, params);
  if (page === 'security') return RL.page(page, id, params);
  if (page === 'documents') return me ? RL.page(page, id, params) : bounce();
  if (page === 'share') return RL.page(page, id, params);
  if (page === 'company') return me ? RL.page(page, id, params) : bounce();
  if (page === 'market') return me ? RL.page(page, id, params) : bounce();
  if (page === 'discover') return RL.page(page, id, params);
  if (page === 'wallet') return me ? RL.page(page, id, params) : bounce();
  if (page === 'programmes') return RL.page(page, id, params);
  if (page === 'how' || page === 'safety' || page === 'help' || page === 'terms' || page === 'privacy' || page === 'contact') return page === 'contact' ? viewContact() : `<article class="card prose"><h1>${INFO[page].title}</h1>${INFO[page].html}</article>`;
  return notFound();
}
async function render() {
  const gen = ++renderGen;
  const {page, id, params} = parseRoute();
  if (!['login', 'register', 'dashboard', 'account', 'inbox', 'booking', 'admin'].includes(page)) sessionStorage.removeItem('next');
  nav.classList.remove('open');
  menuBtn.setAttribute('aria-expanded', 'false');
  document.title = (TITLES[page] || 'Page') + ' · RideLink SA';
  app.setAttribute('aria-busy', 'true');
  app.dataset.page = page;
  app.innerHTML = '<div class="loading-state" role="status"><span class="spinner"></span> Loading your journey…</div>';
  try {
    if (me) {
      try {
        const fresh = await api('me');
        if (gen !== renderGen) return;
        me = fresh;
      } catch (e) {
        if (gen !== renderGen) return;
        if (e.message === 'Account disabled') me = null;
        else throw e;
      }
    }
    navigation(page);
    const html = await view(page, id, params);
    if (gen !== renderGen || html == null) return;
    app.innerHTML = html;
    app.focus({preventScroll:true});
    window.scrollTo(0, 0);
    if (window.RL) RL.afterRender(page, id);
  } catch (e) {
    if (gen !== renderGen) return;
    if (e.message === 'Account disabled') me = null;
    navigation(page);
    app.innerHTML = `<div class="notice">${esc(e.message || 'Something went wrong')}</div><p><a class="btn" href="#home">Home</a> <a class="btn secondary" href="#help">Help</a></p>`;
  } finally {
    if (gen === renderGen) app.removeAttribute('aria-busy');
  }
}
function applySearch(f) {
  const q = new URLSearchParams();
  for (const [k, v] of new FormData(f)) {
    const s = String(v).trim();
    if (!s || (k === 'type' && s === 'All')) continue;
    q.set(k, s);
  }
  go('#home' + (q.toString() ? '?' + q.toString() : ''));
}
function consumeNext() {
  const next = sessionStorage.getItem('next') || '#dashboard';
  sessionStorage.removeItem('next');
  if (!next.startsWith('#') || next.startsWith('#login') || next.startsWith('#register')) go('#dashboard');
  else go(next);
}
app.addEventListener('submit', async e => {
  const f = e.target;
  if (!(f instanceof HTMLFormElement)) return;
  if (f.dataset.search) { e.preventDefault(); applySearch(f); return; }
  if (!f.dataset.endpoint) return;
  e.preventDefault();
  const ep = f.dataset.endpoint;
  const d = Object.fromEntries(new FormData(f));
  const btn = f.querySelector('button');
  const original = btn.innerHTML;
  btn.disabled = true;
  btn.textContent = 'Please wait…';
  try {
    if (ep === 'journeys' && d.trips) d.trips = String(d.trips).split(/\s+/).filter(Boolean).map(Number);
    if (ep === 'documents') {
      const file = f.querySelector('input[type=file]').files[0];
      if (!file || file.size > 1200000) throw Error('Choose a PDF, PNG, or JPEG under 1.2 MB');
      d.filename = file.name;
      d.content_base64 = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1]);
        reader.onerror = () => reject(Error('Could not read the file'));
        reader.readAsDataURL(file);
      });
      delete d.file;
    }
    for (const k of MONEY) if (k in d) d[k] = toCents(d[k]);
    for (const k of INT) if (k in d) {
      if (!/^\d+$/.test(String(d[k]))) throw Error('Enter a whole number');
      d[k] = Number(d[k]);
    }
    if (ep === 'guest-message') d.secret = document.querySelector('[name=secret]').value.trim();
    const r = await api(ep, d);
    if (r && r.dev_code) sessionStorage.setItem('ridelink-dev-code', ep + ': ' + r.dev_code);
    if (ep === 'mfa/start' && r.secret) {
      f.outerHTML = `<div class="notice"><p>Add this secret to an authenticator app, then confirm with a code. Each recovery code works once.</p><code>${esc(r.secret)}</code><p>${esc(r.uri || '')}</p><code>${esc((r.recovery_codes || []).join(' '))}</code></div>`;
      return;
    }
    if (r && r.secret && ep !== 'book' && ep !== 'request') {
      f.outerHTML = `<div class="notice"><p>Save this private code. It is shown once.</p><code>${esc(r.secret)}</code></div>`;
      return;
    }
    if (ep === 'login' && r.mfa) { sessionStorage.setItem('mfaTicket', r.ticket); go('#security'); return; }
    if (ep === 'login/mfa') { sessionStorage.removeItem('mfaTicket'); me = await api('me'); consumeNext(); return; }
    if (ep === 'register' || ep === 'login') { me = await api('me'); consumeNext(); return; }
    if (ep === 'book' || ep === 'request') {
      f.outerHTML = `<div class="notice"><b>Saved · reference #${esc(r.reference)}</b><p>Keep this private access code. Anyone with it can view or cancel this ${esc(r.type)}.</p><code>${esc(r.secret)}</code><p><a href="#guest">Track with the code</a>${me ? ' · <a href="#dashboard">Open dashboard</a>' : ''}</p></div>`;
      return;
    }
    if (ep === 'guest') { showGuest(r); return; }
    if (ep === 'guest-message') { showGuest(await api('guest', {secret:d.secret})); notify('Message sent'); return; }
    if (ep === 'support') { f.outerHTML = '<div class="notice">Message sent to the server administrator.</div>'; return; }
    if (ep === 'account/delete') { me = null; go('#home'); notify('Account deleted'); return; }
    if (ep === 'account' || ep === 'password') me = await api('me');
    notify('Saved');
    await render();
  } catch (err) { notify(err.message); }
  finally { if (btn.isConnected) { btn.disabled = false; btn.innerHTML = original; } }
});
document.addEventListener('click', async e => {
  const link = e.target.closest('a');
  if (link && (link.closest('#nav') || link.closest('#foot') || link.closest('#mobileNav'))) {
    nav.classList.remove('open');
    menuBtn.setAttribute('aria-expanded', 'false');
  }
  if (link && link.dataset.next) sessionStorage.setItem('next', location.hash);
  const b = e.target.closest('button');
  if (!b || b.id === 'menu') return;
  if (b.dataset.lang) { localStorage.setItem('ridelink-lang', b.dataset.lang); if (window.RL) RL.lang = b.dataset.lang; render(); return; }
  if (b.id === 'lowData') { const on = document.body.classList.toggle('low-data'); localStorage.setItem('ridelink-low', on ? '1' : '0'); return; }
  if (b.dataset.confirm && !window.confirm(b.dataset.confirm)) return;
  if (!b.dataset.action) return;
  b.disabled = true;
  try {
    if (b.dataset.action === 'logout') { await api('logout', {}); me = null; go('#home'); notify('Signed out'); return; }
    if (b.dataset.action === 'guest-action') {
      const secret = document.querySelector('[name=secret]').value.trim();
      await api('guest-action', {secret, action:b.dataset.value});
      showGuest(await api('guest', {secret}));
      notify('Updated');
      return;
    }
    const payload = {action:b.dataset.value || ''};
    if (b.dataset.id) payload.id = Number(b.dataset.id);
    await api(b.dataset.action, payload);
    notify('Updated');
    await render();
  } catch (err) { notify(err.message); }
  finally { if (b.isConnected) b.disabled = false; }
});
menuBtn.addEventListener('click', () => {
  const open = nav.classList.toggle('open');
  menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
});
window.Ride = {esc, money, when, field, optionalField, area, opt, form, hidden, act, pill, tag, api, notify, get me() { return me; }};
window.addEventListener('hashchange', () => render());
(async () => {
  try { me = await api('me'); } catch { me = null; }
  await render();
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
})();
