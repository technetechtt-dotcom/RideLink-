const I18N = {
  en: {find:'Find a ride', request:'Request a lift', offer:'Offer a ride', track:'Track booking', dashboard:'Dashboard', inbox:'Inbox', account:'Account', admin:'Verification', signin:'Sign in', register:'Register', signout:'Sign out', more:'Programmes', map:'Map', how:'How it works', safety:'Safety', help:'Help', contact:'Contact', terms:'Terms', privacy:'Privacy'},
  af: {find:'Vind ’n rit', request:'Versoek ’n lift', offer:'Bied ’n rit aan', track:'Volg bespreking', dashboard:'Paneelbord', inbox:'Inkassie', account:'Rekening', admin:'Verifikasie', signin:'Meld aan', register:'Registreer', signout:'Meld af', more:'Programme', map:'Kaart', how:'Hoe dit werk', safety:'Veiligheid', help:'Hulp', contact:'Kontak', terms:'Voorwaardes', privacy:'Privaatheid'},
  zu: {find:'Thola uhambo', request:'Cela ukuthwalwa', offer:'Nikeza uhambo', track:'Landela ibhukingi', dashboard:'Ideshibhodi', inbox:'Imiyalezo', account:'I-akhawunti', admin:'Ukuqinisekisa', signin:'Ngena', register:'Bhalisa', signout:'Phuma', more:'Izinhlelo', map:'Imephu', how:'Indlela esebenza ngayo', safety:'Ukuphepha', help:'Usizo', contact:'Xhumana', terms:'Imigomo', privacy:'Ubumfihlo'},
  xh: {find:'Fumana uhambo', request:'Cela ukukhwela', offer:'Nikezela ngohambo', track:'Landela ibhukisho', dashboard:'Ideshibhodi', inbox:'Imiyalezo', account:'Iakhawunti', admin:'Uqinisekiso', signin:'Ngena', register:'Bhalisa', signout:'Phuma', more:'Iinkqubo', map:'Imephu', how:'Indlela esebenza ngayo', safety:'Ukhuseleko', help:'Uncedo', contact:'Qhagamshelana', terms:'Imiqathango', privacy:'Ubumfihlo'}
};
const CITIES = {Johannesburg:[-26.2,28.05], Pretoria:[-25.75,28.19], CapeTown:[-33.92,18.42], 'Cape Town':[-33.92,18.42], Durban:[-29.86,31.02], Kimberley:[-28.74,24.77], Bloemfontein:[-29.12,26.23], Gqeberha:[-33.96,25.6], Polokwane:[-23.9,29.45], Mbombela:[-25.47,30.98], George:[-33.96,22.46], Upington:[-28.45,21.26]};
const RL = {lang: localStorage.getItem('ridelink-lang') || 'en'};
RL.t = key => (I18N[RL.lang] || I18N.en)[key] || I18N.en[key] || key;
RL.applyChrome = () => {
  document.documentElement.lang = RL.lang === 'en' ? 'en' : RL.lang;
  document.body.classList.toggle('low-data', localStorage.getItem('ridelink-low') === '1');
  document.querySelectorAll('#foot a').forEach(a => { const key = (a.getAttribute('href') || '').slice(1); if (I18N.en[key]) a.textContent = RL.t(key); });
};
function cityPoint(name) {
  if (CITIES[name]) return CITIES[name];
  const hit = Object.keys(CITIES).find(k => name && name.toLowerCase().includes(k.toLowerCase()));
  return hit ? CITIES[hit] : null;
}
function mapSvg(trips) {
  const pins = (trips || []).map(t => {
    const point = (t.pickup_lat && t.pickup_lng) ? [t.pickup_lat, t.pickup_lng] : cityPoint(t.origin);
    if (!point) return '';
    const x = ((point[1] - 16) / 17) * 320 + 20;
    const y = ((-22 - point[0]) / 13) * 180 + 16;
    return `<a href="#trip/${t.id}"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="5"></circle><title>${t.origin} to ${t.destination}</title></a>`;
  }).join('');
  return `<svg class="sa-map" viewBox="0 0 360 210" role="img" aria-label="South Africa trip map"><rect width="360" height="210" rx="16"></rect><path d="M40 40h80l30 20 50-10 70 24 40 30-20 40-60 18-80-8-70-24z"></path>${pins}</svg>`;
}
function bars(demand) {
  const max = Math.max(1, ...(demand || []).map(d => Number(d.n) || 0));
  if (!demand || !demand.length) return '<p>No open demand yet.</p>';
  return demand.map(d => `<div class="heat"><span>${Ride.esc(d.origin)}</span><i style="width:${Math.max(8, (Number(d.n) / max) * 100)}%"></i><b>${Ride.esc(d.n)}</b></div>`).join('');
}
function devNote() {
  const code = sessionStorage.getItem('ridelink-dev-code');
  return code ? `<div class="notice">Delivery is not configured, so this development code was returned once: <code>${Ride.esc(code)}</code></div>` : '';
}
RL.page = async (page, id) => {
  const R = Ride;
  if (page === 'verify') return `<h1>Verify your contact details</h1>${devNote()}<section class="card"><h2>Email</h2><p>${R.esc(R.me.email)} · ${R.me.email_verified ? 'Verified' : 'Not verified yet'}</p>${R.form('email/start', '', 'Send email code')}${R.form('email/confirm', R.field('code', 'Email code', 'text', 'inputmode="numeric" maxlength="6"'), 'Confirm email')}</section><section class="card"><h2>Phone</h2><p>${R.esc(R.me.phone || 'Add a phone number on Account first.')}</p>${R.form('phone/start', '', 'Send phone code')}${R.form('phone/confirm', R.field('code', 'Phone code', 'text', 'inputmode="numeric" maxlength="6"'), 'Confirm phone')}</section>`;
  if (page === 'recover') return `<h1>Account and booking recovery</h1>${devNote()}<section class="card"><h2>Reset a password</h2>${R.form('recover', R.field('email', 'Email', 'email', 'maxlength="200"'), 'Send reset code')}${R.form('recover/confirm', R.field('email', 'Email', 'email', 'maxlength="200"') + R.field('code', 'Reset code', 'text', 'inputmode="numeric" maxlength="6"') + R.field('password', 'New password', 'password', 'minlength="10" maxlength="128"'), 'Set new password')}</section><section class="card"><h2>Recover a guest booking</h2><p>If the phone number matches an active guest booking, the old access code stops working and a new one is issued.</p>${R.form('guest-recover', R.field('phone', 'Phone on the booking', 'tel', 'maxlength="30"'), 'Send recovery code')}${R.form('guest-recover/confirm', R.field('phone', 'Phone on the booking', 'tel', 'maxlength="30"') + R.field('code', 'Recovery code', 'text', 'inputmode="numeric" maxlength="6"'), 'Issue a new access code')}</section>`;
  if (page === 'security') {
    const ticket = sessionStorage.getItem('mfaTicket');
    const step = ticket ? `<section class="card"><h2>Finish sign-in</h2>${R.form('login/mfa', R.hidden('ticket', ticket) + R.field('code', 'Authentication code', 'text', 'inputmode="numeric" maxlength="6"'), 'Continue')}<p>Or use a recovery code.</p>${R.form('login/mfa', R.hidden('ticket', ticket) + R.field('recovery', 'Recovery code', 'text', 'maxlength="32"'), 'Use recovery code')}</section>` : '';
    if (!R.me) return `<h1>Administrator sign-in</h1>${step}<p><a href="#login">Sign in</a></p>`;
    if (R.me.role !== 'admin') return `<section class="card"><h1>Administrator MFA</h1><p>Authentication codes are enrolled on administrator accounts.</p></section>`;
    const status = await R.api('security');
    return `<h1>Administrator MFA</h1>${step}<section class="card"><p>${status.mfa_enabled ? 'MFA is on for this administrator.' : 'MFA is not on yet.'}</p>${status.mfa_enabled ? '' : R.form('mfa/start', '', 'Show authenticator setup')}${status.mfa_enabled ? '' : R.form('mfa/confirm', R.field('code', 'Code from the authenticator', 'text', 'inputmode="numeric" maxlength="6"'), 'Turn MFA on')}${status.mfa_enabled ? R.form('mfa/disable', R.field('password', 'Password', 'password', 'maxlength="128"') + R.field('code', 'Current code', 'text', 'inputmode="numeric" maxlength="6"'), 'Turn MFA off') : ''}</section>`;
  }
  if (page === 'documents') {
    const data = await R.api('documents');
    const queue = R.me.role === 'admin' ? `<h2>Review queue</h2><section class="card">${(data.queue || []).map(doc => `<div class="record"><b>${R.esc(doc.name)}</b> · ${R.esc(doc.kind)} · ${R.esc(doc.status)} <a href="/api/documents/file?id=${Number(doc.id)}">Download</a> ${R.form('documents/review', R.hidden('id', doc.id) + R.opt('status', 'Decision', ['approved', 'rejected']), 'Save')}</div>`).join('') || '<p>No documents.</p>'}${R.form('identity/confirm', R.field('user', 'Account id', 'number', 'min="1"') + R.field('until', 'Confirmed until', 'date'), 'Record identity reconfirmation')}</section>` : '';
    return `<h1>Identity documents</h1><div class="notice">Files are encrypted on this server for a person to review. Uploading a document does not prove identity by itself. Do not upload a document you are not allowed to share.</div><section class="card"><h2>Upload</h2>${R.form('documents', R.opt('kind', 'Document', ['identity', 'licence', 'pdp', 'insurance']) + '<label>File<input name="file" type="file" accept="application/pdf,image/png,image/jpeg" required></label>', 'Upload for review')}${(data.documents || []).map(doc => `<div class="record">${R.esc(doc.kind)} · ${R.esc(doc.filename)} · ${R.esc(doc.status)} <a href="/api/documents/file?id=${Number(doc.id)}">Download</a></div>`).join('') || '<p>No documents uploaded.</p>'}${R.form('identity/reconfirm', R.field('password', 'Password', 'password', 'maxlength="128"'), 'Ask for identity reconfirmation')}</section>${queue}`;
  }
  if (page === 'share') {
    if (!id) return `<section class="card"><h1>Shared journey</h1><p>Open the private link the driver sent you.</p></section>`;
    try {
      const share = await R.api('share?token=' + encodeURIComponent(id));
      const point = share.point ? `<p>Last reported position: ${R.esc(share.point.lat)}, ${R.esc(share.point.lng)} at ${R.when(share.point.created)}.</p>` : '<p>No position has been reported yet.</p>';
      return `<article class="card"><h1>${R.esc(share.origin)} → ${R.esc(share.destination)}</h1><p>${R.when(share.departure)} · ${R.esc(share.driver)} · ${R.esc(share.status)}</p>${point}<p class="muted">This page shows the journey status the driver chose to share. It is not an emergency service.</p></article>`;
    } catch (e) { return `<section class="card"><h1>Share not available</h1><p>${R.esc(e.message)}</p></section>`; }
  }
  if (page === 'company') {
    const data = await R.api('operator');
    return `<h1>Transport company</h1><section class="card"><h2>Open a company account</h2>${R.form('companies', R.field('name', 'Company name', 'text', 'maxlength="200"') + R.opt('kind', 'Kind', ['Transport operator', 'Taxi association', 'University', 'Employer', 'Community', 'Corporate']) + R.optionalField('region', 'Region code', 'text', 'maxlength="16" placeholder="GP"'), 'Create company')}${R.form('companies/member', R.field('company', 'Company id', 'number', 'min="1"') + R.field('email', 'Member email', 'email', 'maxlength="200"') + R.field('role', 'Role', 'text', 'maxlength="40" value="driver"'), 'Add member')}</section><section class="card"><h2>Fleet</h2>${R.form('fleet', R.field('company', 'Company id', 'number', 'min="1"') + R.field('make', 'Vehicle', 'text', 'maxlength="200"') + R.field('plate', 'Registration', 'text', 'maxlength="20"') + R.field('seats', 'Seats', 'number', 'min="1" max="22"') + R.opt('kind', 'Type', ['Private motorist', 'Long-distance taxi', 'Seven-seater', 'Shuttle']), 'Add vehicle')}${R.form('fleet/assign', R.field('vehicle', 'Vehicle id', 'number', 'min="1"') + R.field('driver', 'Driver account id', 'number', 'min="1"'), 'Assign driver')}${(data.companies || []).map(co => `<div class="record"><b>${R.esc(co.name)}</b> · ${R.esc(co.kind)} · id ${R.esc(co.id)} · ${R.esc(co.status)}</div>`).join('') || '<p>No company yet.</p>'}${(data.vehicles || []).map(v => `<div class="record">${R.esc(v.make)} · ${R.esc(v.plate)} · vehicle ${R.esc(v.id)} · ${R.esc(v.status)}</div>`).join('')}${(data.assignments || []).map(a => `<div class="record">Vehicle ${R.esc(a.vehicle)} · ${R.esc(a.name)}</div>`).join('')}</section>`;
  }
  if (page === 'market') {
    const data = await R.api('market');
    return `<h1>Schedules, returns and waiting lists</h1><section class="card"><h2>Recurring departure</h2><p>Weekday uses Monday as 0. Running a schedule publishes the next matching departure on an approved vehicle.</p>${R.form('schedules', R.field('vehicle', 'Vehicle id', 'number', 'min="1"') + R.field('origin', 'From', 'text', 'list="places"') + R.field('destination', 'To', 'text', 'list="places"') + R.field('weekday', 'Weekday', 'number', 'min="0" max="6"') + R.field('hour', 'Hour', 'number', 'min="0" max="23"') + R.field('minute', 'Minute', 'number', 'min="0" max="59"') + R.field('seats', 'Seats', 'number', 'min="1" max="22"') + R.field('price', 'Price per seat (R)', 'number', 'min="0" step="0.01"'), 'Save schedule')}${(data.schedules || []).map(s => `<div class="record">${R.esc(s.origin)} → ${R.esc(s.destination)} · day ${R.esc(s.weekday)} ${R.esc(s.hour)}:${String(s.minute).padStart(2,'0')} ${R.act('schedules/run', s.id, 'run', 'Publish next')}</div>`).join('') || ''}</section><section class="card"><h2>Return trips and empty returns</h2><p>A return is created eight hours after the original departure. Trips below have no opposite journey yet.</p>${(data.returns || []).map(t => `<div class="record">${R.esc(t.origin)} → ${R.esc(t.destination)} · ${R.when(t.departure)} ${R.act('return-trip', t.id, 'return', 'Create return')}</div>`).join('') || '<p>No empty returns to suggest.</p>'}</section><section class="card"><h2>Your waiting list</h2>${(data.waitlist || []).map(w => `<div class="record"><a href="#trip/${w.trip}">${R.esc(w.origin)} → ${R.esc(w.destination)}</a> · ${R.esc(w.seats)} seats · ${R.esc(w.status)}</div>`).join('') || '<p>You are not waiting for a seat.</p>'}</section>`;
  }
  if (page === 'discover') {
    const data = await R.api('discover');
    const suggested = R.me ? await R.api('recommendations') : [];
    return `<h1>Discover transport</h1><div class="grid"><section class="card"><h2>Map</h2>${mapSvg(data.trips)}<p class="muted">Pins use a saved pickup coordinate or a known town centre. This map does not need a tile service.</p></section><section class="card"><h2>Demand</h2>${bars(data.demand)}</section></div><section class="card"><h2>Suggested from your requests</h2>${(suggested || []).map(t => `<div class="record"><a href="#trip/${t.id}">${R.esc(t.origin)} → ${R.esc(t.destination)}</a> · ${R.when(t.departure)} · ${R.money(t.price)}</div>`).join('') || '<p>No matching suggestion yet.</p>'}</section><p><a class="btn secondary" href="#home?flex=1">Search with a flexible date</a></p>`;
  }
  if (page === 'wallet') {
    const data = await R.api('wallet');
    const sub = data.subscription ? `${R.esc(data.subscription.plan)} · ${R.esc(data.subscription.status)}` : 'No subscription yet';
    return `<h1>Payments and statements</h1><div class="notice">RideLink does not collect card numbers. A payment is recorded when a signed provider webhook arrives. On a development server without a provider secret, the passenger can confirm a test payment. Refunds, payouts and disputes are records for the operator to reconcile.</div><section class="card"><p>Account credit ${R.money((data.credit && data.credit.credit) || 0)} · referral <code>${R.esc(data.credit && data.credit.referral || '')}</code></p><p>Subscription: ${sub}</p>${R.form('subscribe', R.opt('plan', 'Plan', (data.plans || []).map(p => p.slug)), 'Save subscription')}<p><a class="btn secondary" href="/api/statement">Download statement</a></p>${R.form('pay', R.field('booking', 'Booking id', 'number', 'min="1"'), 'Create payment')}${R.form('pay/confirm', R.field('reference', 'Test payment reference', 'text', 'maxlength="64"'), 'Confirm test payment')}${R.form('refunds', R.field('payment', 'Payment id', 'number', 'min="1"') + R.field('amount', 'Amount (R)', 'number', 'min="0.01" step="0.01"') + R.field('reason', 'Reason', 'text', 'maxlength="500"'), 'Request refund')}${R.form('disputes', R.field('booking', 'Booking id', 'number', 'min="1"') + R.field('reason', 'What happened', 'text', 'maxlength="1000"'), 'Open dispute')}${(data.payments || []).map(p => `<div class="record">#${R.esc(p.id)} · ${R.esc(p.reference)} · ${R.money(p.amount)} · ${R.esc(p.status)}</div>`).join('') || '<p>No provider payments yet.</p>'}</section>${R.me.role === 'admin' ? `<section class="card"><h2>Operator money records</h2>${R.form('refunds/decide', R.field('id', 'Refund id', 'number', 'min="1"') + R.opt('status', 'Decision', ['refunded', 'rejected']), 'Decide refund')}${R.form('payouts', R.field('driver', 'Driver account id', 'number', 'min="1"') + R.field('amount', 'Amount (R)', 'number', 'min="0.01" step="0.01"') + R.optionalField('note', 'Note', 'text', 'maxlength="300"'), 'Record payout')}${R.form('disputes/update', R.field('id', 'Dispute id', 'number', 'min="1"') + R.opt('status', 'Status', ['reviewing', 'resolved']), 'Update dispute')}<p><a href="#admin">Open reconciliation from Verification after signing in as an administrator, or use the reconciliation API.</a></p></section>` : ''}`;
  }
  if (page === 'programmes') {
    const data = await R.api('programmes');
    const admin = R.me && R.me.role === 'admin' ? `<section class="card"><h2>Region and parcel controls</h2>${R.form('regions', R.field('code', 'Region code', 'text', 'maxlength="16"') + R.field('enabled', 'Enabled (1 or 0)', 'number', 'min="0" max="1"'), 'Update region')}${R.form('parcels/approve', R.field('company', 'Company id', 'number', 'min="1"'), 'Approve parcel delivery')}${R.form('retention', '', 'Run data retention')}<p><a href="#admin">Compliance status stays on the administrator tools and cannot be switched to approved here.</a></p></section>` : '';
    return `<h1>Programmes</h1><p>Community, university, employer, taxi association and corporate transport use the same company account with a different kind. Parcel delivery stays off until an administrator approves that company.</p><section class="card">${R.me ? R.form('groups/join', R.field('company', 'Programme id', 'number', 'min="1"'), 'Join programme') + R.form('referrals/claim', R.field('code', 'Referral code', 'text', 'maxlength="32"'), 'Apply referral') + R.form('parcels', R.field('company', 'Company id', 'number', 'min="1"') + R.field('origin', 'From', 'text') + R.field('destination', 'To', 'text') + R.field('departure', 'Departure (SAST)', 'datetime-local'), 'Create parcel request') + R.form('journeys', R.field('trips', 'Trip ids separated by spaces', 'text', 'placeholder="12 18"'), 'Coordinate a multi-leg journey') : '<p><a href="#login">Sign in</a> to join a programme.</p>'}${(data.companies || []).map(co => `<div class="record"><b>${R.esc(co.name)}</b> · ${R.esc(co.kind)} · id ${R.esc(co.id)} · ${co.parcel_ok ? 'parcels approved' : 'parcels off'}</div>`).join('') || '<p>No programmes yet. Create one from <a href="#company">Company</a>.</p>'}</section><section class="card"><h2>Regions</h2>${(data.regions || []).map(r => `<div class="record">${R.esc(r.name)} · ${R.esc(r.code)} · ${r.enabled ? 'open' : 'closed'}</div>`).join('')}</section>${admin}`;
  }
  return '';
};
RL.afterRender = (page, id) => {
  clearInterval(RL.timer);
  RL.applyChrome();
  if (!Ride.me) return;
  if (!localStorage.getItem('ridelink-device')) localStorage.setItem('ridelink-device', Math.random().toString(36).slice(2) + Date.now().toString(36));
  Ride.api('push', {token: localStorage.getItem('ridelink-device')}).catch(() => {});
  RL.timer = setInterval(async () => {
    if (document.hidden || !Ride.me) return;
    try {
      const note = await Ride.api('push');
      if ((Ride.me.unseen || 0) !== note.unseen) { Ride.me.unseen = note.unseen; if (typeof navigation === 'function') navigation(page); }
      const thread = document.querySelector('#thread');
      if (page === 'booking' && id && thread && document.activeElement && !['INPUT', 'TEXTAREA'].includes(document.activeElement.tagName)) {
        const msgs = await Ride.api('messages?booking=' + id);
        if (String(thread.dataset.count) !== String(msgs.length)) render();
      }
    } catch {}
  }, 15000);
};
window.RL = RL;
