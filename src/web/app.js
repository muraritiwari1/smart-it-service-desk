const $ = selector => document.querySelector(selector);
let state = {};

async function api(path, options = {}) {
  const response = await fetch(path, {headers: {'content-type': 'application/json'}, ...options});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
}
function render() {
  const tickets = state.tickets || [];
  $('#ticket-count').textContent = `${tickets.length} ticket${tickets.length === 1 ? '' : 's'}`;
  $('#ticket-list').className = tickets.length ? 'ticket-list' : 'ticket-list empty';
  $('#ticket-list').innerHTML = tickets.length ? tickets.map(ticket => `<article class="ticket"><div><strong>${esc(ticket.title)}</strong><p>${esc(ticket.category)} · ${esc(ticket.assignee)} · ${new Date(ticket.created_at).toLocaleString()}</p></div><span class="pill">${esc(ticket.priority)} · ${esc(ticket.status)}</span></article>`).join('') : 'No tickets yet. Submit a request to begin.';
  $('#article-list').innerHTML = (state.articles || []).map(article => `<article class="article"><strong>${esc(article.title)}</strong><p>${esc(article.body)}</p>${article.source_url?.startsWith('https://') ? `<a href="${esc(article.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>` : ''}</article>`).join('');
  const hasVpnTicket = tickets.some(ticket => /vpn/i.test(ticket.description || ''));
  $('#scenarios').innerHTML = (state.scenarios || []).map((scenario, index) => `<button class="scenario" data-i="${index}">${esc(scenario.name)}${scenario.name === 'Duplicate incident' && !hasVpnTicket ? ' · seeds fictional base' : ''}</button>`).join('');
  $('#reset-list').innerHTML = (state.resets || []).map(reset => `<p class="tiny">${esc(reset.employee?.name || reset.employee_id)} · ${esc(reset.status)}${reset.status === 'pending_approval' ? ` <button class="scenario" data-approve="${esc(reset.id)}">Approve &amp; simulate</button>` : ''}</p>`).join('') || '<p class="tiny">No reset requests.</p>';
  $('#audit-list').innerHTML = (state.audit || []).slice(0, 10).map(item => `<p class="tiny"><strong>${esc(item.event_type)}</strong> · ${esc(item.details)} · ${esc(item.created_at)}</p>`).join('') || '<p class="tiny">No audit events.</p>';
}
function showError(error) {
  const box = $('#analysis-result');
  box.classList.remove('hidden');
  box.innerHTML = `<strong>Could not complete the request</strong><p>${esc(error.message)}</p>`;
}
function renderMetrics(metrics) {
  const percentageMetrics = new Set(['classification_accuracy','precision_macro','recall_macro','f1_macro','knowledge_retrieval_accuracy','knowledge_retrieval_hit_rate_at_3','duplicate_detection_accuracy','duplicate_precision','duplicate_recall','duplicate_f1','priority_accuracy','ticket_creation_success_rate','password_reset_workflow_success_rate']);
  const labels = {
    classification_accuracy:'Classification accuracy', precision_macro:'Macro precision', recall_macro:'Macro recall', f1_macro:'Macro F1',
    knowledge_retrieval_accuracy:'Knowledge retrieval accuracy', duplicate_detection_accuracy:'Duplicate detection accuracy',
    duplicate_precision:'Duplicate precision', duplicate_recall:'Duplicate recall', duplicate_f1:'Duplicate F1',
    ticket_creation_success_rate:'Ticket workflow success', scenario_count:'Portal scenarios', classification_case_count:'Held-out classification cases',
    retrieval_case_count:'Retrieval cases', duplicate_case_count:'Duplicate cases', evaluation_runtime_ms:'Local evaluation time (ms)',
    ticket_workflow_case_count:'Ticket workflow cases', password_reset_case_count:'Password reset cases',
    request_processing_wall_ms_mean:'Mean request processing (local ms)', request_processing_wall_ms_max:'Max request processing (local ms)',
  };
  const visible = Object.entries(metrics).filter(([key]) => key !== 'per_class' && key !== 'runtime_note' && key !== 'method_note' && key !== 'request_timing_note');
  const cards = visible.map(([key, value]) => {
    const formatted = percentageMetrics.has(key) ? `${(value * 100).toFixed(1)}%` : (typeof value === 'number' && key.includes('_ms') ? value.toFixed(2) : String(value));
    return `<div class="metric"><span>${esc(labels[key] || key.replaceAll('_', ' '))}</span><strong>${esc(formatted)}</strong></div>`;
  });
  for (const [label, result] of Object.entries(metrics.per_class || {})) {
    cards.push(`<div class="metric"><span>${esc(label.replaceAll('_', ' '))} · P / R / F1 (n=${esc(result.support)})</span><strong>${[result.precision,result.recall,result.f1].map(score => `${(score*100).toFixed(0)}%`).join(' / ')}</strong></div>`);
  }
  $('#metrics').innerHTML = cards.join('') + `<p class="tiny metric-note">${esc(metrics.method_note || '')} ${esc(metrics.runtime_note || '')} ${esc(metrics.request_timing_note || '')}</p>`;
}
async function load() {
  state = await api('/api/overview');
  render();
  try {
    const health = await api('/api/health');
    const healthy = health.status === 'healthy' && health.database === 'connected';
    $('#health').textContent = healthy ? `D1 ${health.database}` : 'System issue';
    $('.health').dataset.state = healthy ? 'healthy' : 'down';
  } catch (_) { $('#health').textContent = 'API unavailable'; $('.health').dataset.state = 'down'; }
  const evaluation = await api('/api/evaluations');
  renderMetrics(evaluation.evaluations?.[0]?.metrics || {});
}

$('#ticket-form').addEventListener('submit', async event => {
  event.preventDefault();
  const fields = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const result = await api('/api/tickets', {method:'POST', body:JSON.stringify(fields)});
    const box = $('#analysis-result');
    box.classList.remove('hidden');
    const articles = result.article_candidates || [];
    const matches = articles.map(article => `<li>${esc(article.title)} (${(article.score * 100).toFixed(1)}%)</li>`).join('');
    const duplicates = (result.duplicate_candidates || []).map(item => `<li>${esc(item.id)} (${(item.score * 100).toFixed(1)}%)</li>`).join('');
    box.innerHTML = `<strong>Analysis complete</strong><p>Category: ${esc(result.category)} · Confidence: ${(result.confidence * 100).toFixed(1)}% · Priority: ${esc(result.priority)}</p><p>${esc(result.priority_reason)} ${esc(result.decision_reason)}</p><p>Assigned team: ${esc(result.assignee)} · Decision: ${esc(result.action === 'suggest_solution' ? 'suggest self-service guidance' : 'create a ticket')}</p>${matches ? `<p>Relevant guidance</p><ul>${matches}</ul>` : '<p>No article passed the relevance threshold.</p>'}${duplicates ? `<p>Possible duplicates for human review</p><ul>${duplicates}</ul>` : ''}${result.ticket ? `<p>Ticket ${esc(result.ticket.id)} saved to D1.</p>` : '<p>No ticket was needed for this low-risk suggestion.</p>'}`;
    await load();
  } catch (error) { showError(error); }
});

  $('#scenarios').addEventListener('click', async event => {
  const index = event.target.dataset.i;
  if (index === undefined) return;
  const scenario = state.scenarios[index];
  if (scenario.name === 'Password reset request') {
    $('#reset-form [name=employee_id]').value = 'E1001';
    $('#reset-form').scrollIntoView({behavior:'smooth', block:'center'});
    return;
  }
  if (scenario.name === 'Duplicate incident' && !(state.tickets || []).some(ticket => /vpn/i.test(ticket.description || ''))) {
    try {
      await api('/api/tickets', {method:'POST', body:JSON.stringify({
        title:'Scenario baseline: VPN connectivity',
        description:'VPN outage cannot connect remotely from home',
        metadata:{urgency:'high'},
      })});
      await load();
    } catch (error) { showError(error); return; }
  }
  const text = {
    'Okta login failure':'Okta SSO sign in failed: account locked after repeated login attempts',
    'MFA authentication failure':'Authenticator MFA push and verification code rejected',
    'VPN connectivity failure':'VPN remote access tunnel cannot connect from home',
    'Software installation request':'Please install the approved design application on my laptop',
    'Laptop hardware issue':'Laptop hardware issue: keyboard is broken and keys do not work',
    'Duplicate incident':'VPN remote access tunnel cannot connect from home',
    'Unknown IT problem':'A strange issue is affecting my workflow and I cannot identify the service',
  }[scenario.name];
  $('#ticket-form [name=title]').value = scenario.name;
  $('#ticket-form [name=description]').value = text || '';
  $('#ticket-form').scrollIntoView({behavior:'smooth', block:'center'});
});
$('#reset-form').addEventListener('submit', async event => {
  event.preventDefault();
  try {
    await api('/api/password-reset', {method:'POST', body:JSON.stringify(Object.fromEntries(new FormData(event.currentTarget)))});
    await load();
  } catch (error) { showError(error); }
});
$('#reset-list').addEventListener('click', async event => {
  const id = event.target.dataset.approve;
  if (!id || !window.confirm('Record human approval and simulate this reset? No real account or password will be changed.')) return;
  try {
    await api(`/api/password-reset/${encodeURIComponent(id)}/approve`, {method:'POST', body:JSON.stringify({approver:'Examiner'})});
    await load();
  } catch (error) { showError(error); }
});
$('#refresh-eval').addEventListener('click', () => load().catch(showError));
load().catch(error => { $('#health').textContent = 'API unavailable'; showError(error); });
