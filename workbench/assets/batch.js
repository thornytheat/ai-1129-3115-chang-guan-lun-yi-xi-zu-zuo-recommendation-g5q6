const bById = id => document.getElementById(id);
const batchText = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const batchPrior = new Map();
let batchGroups = [ {group_id:'G1',wheelchairs:1,companions:2,max_price:500,max_gap:2}, {group_id:'G2',wheelchairs:2,companions:1,max_price:650,max_gap:3} ];
let batchShow = '河声19:30', batchAsOf = null, batchPlan = null;

function batchRow(group,index) {
  return `<tr data-row="${index}"><th scope="row"><input name="group_id" value="${batchText(group.group_id)}" aria-label="组号"></th>
    <td><input name="wheelchairs" type="number" min="1" max="12" value="${group.wheelchairs}" aria-label="轮椅席"></td>
    <td><input name="companions" type="number" min="0" max="12" value="${group.companions}" aria-label="陪同席"></td>
    <td><input name="max_price" type="number" min="1" value="${group.max_price}" aria-label="预算"></td>
    <td><input name="max_gap" type="number" min="0" value="${group.max_gap}" aria-label="间距"></td>
    <td><input name="step_free" type="checkbox" ${group.step_free?'checked':''} aria-label="要求全程无台阶"></td>
    <td><button type="button" data-remove="${index}" aria-label="移除该组">移除</button></td></tr>`;
}

function renderBatchInputs() {
  bById('batch-inputs').innerHTML = `<table class="party"><thead><tr><th scope="col">组号</th><th scope="col">轮椅席</th><th scope="col">陪同席</th><th scope="col">预算</th><th scope="col">间距</th><th scope="col">无台阶</th><th></th></tr></thead><tbody>${batchGroups.map(batchRow).join('')}</tbody></table>`;
}

function readBatchGroups() {
  return [...bById('batch-inputs').querySelectorAll('tbody tr')].map(row=>{
    const value = name => row.querySelector(`[name="${name}"]`).value;
    return {group_id:value('group_id').trim(), show:bById('batch-show').value.trim() || batchShow,
            wheelchairs:Number(value('wheelchairs')), companions:Number(value('companions')),
            step_free:row.querySelector('[name="step_free"]').checked,
            max_price:Number(value('max_price')), max_gap:Number(value('max_gap'))};
  });
}

function batchTimeline(plan) {
  const rows = plan.groups.filter(group=>group.allocation);
  if (!rows.length) return '<p class="empty">本批没有可确认的组座，全部进入候补。</p>';
  const lanes = new Map();
  rows.forEach(group=>{
    const e = group.allocation;
    const lane = lanes.get(`${e.show}|${e.row}`) || {show:e.show,row:e.row,seats:new Map()};
    e.seats.forEach(seat=>lane.seats.set(seat.number,group.group_id));
    lanes.set(`${e.show}|${e.row}`,lane);
  });
  return [...lanes.values()].map(lane=>{
    const numbers=[...lane.seats.keys()].sort((a,b)=>a-b);
    const first=numbers[0], last=numbers[numbers.length-1];
    const headers=Array.from({length:last-first+1},(_,position)=>first+position);
    return `<table class="batch-seats"><caption>${batchText(lane.row)} 排</caption><thead><tr><th scope="col">座号</th>${headers.map(value=>`<th scope="col">${value}</th>`).join('')}</tr></thead><tbody><tr><th scope="row">组</th>${headers.map(number=>{
      const owner=lane.seats.get(number);
      return `<td class="${owner?'wheel':'outside'}">${owner?batchText(owner):''}</td>`;
    }).join('')}</tr></tbody></table>`;
  }).join('');
}

function batchCards(plan) {
  return plan.groups.map(group=>{
    if (group.allocation) {
      const change = group.change;
      const changeLine = change ? (change.changed
        ? `换座：让出 ${change.removed.map(seat=>seat.number).join('、') || '无'}，改坐 ${change.added.map(seat=>seat.number).join('、') || '无'}${change.prior_stale?'（原建议已失效）':''}`
        : '保留原席位') : '新建议';
      return `<article class="party-card ok"><header><strong>${batchText(group.group_id)}</strong><span>可确认</span></header>
        <p>${batchText(group.allocation.entry_id)} · ${batchText(group.allocation.section)} ${batchText(group.allocation.row)} 排 · 轮椅 ${group.allocation.wheelchair_seats.join('、')} · 陪同 ${group.allocation.companion_seats.join('、')}</p>
        <small>整组 ${group.allocation.cost_yuan} 元 · 座位跨度 ${group.allocation.seat_span}</small>
        <p class="change">${batchText(changeLine)}</p></article>`;
    }
    const wait = group.waitlist;
    return `<article class="party-card wait"><header><strong>${batchText(group.group_id)}</strong><span>候补 ${wait.position}</span></header>
      <ul class="causes">${wait.reasons.map(reason=>`<li>${batchText(reason)}</li>`).join('')}</ul>
      <small>可选方案 ${wait.available_options} / ${wait.candidate_options}</small></article>`;
  }).join('');
}

function renderBatch(plan) {
  batchPlan = plan;
  bById('batch-kpis').innerHTML = [['申请',plan.requested],['可确认',plan.recommended],['候补',plan.waitlisted],['冲突座',plan.inventory.conflicts.length]]
    .map(([label,value])=>`<div><span>${label}</span><strong>${value}</strong></div>`).join('');
  bById('batch-timeline').innerHTML = batchTimeline(plan);
  bById('batch-groups').innerHTML = batchCards(plan);
  plan.groups.forEach(group=>{
    if (group.allocation) batchPrior.set(group.group_id,{group_id:group.group_id,entry_id:group.allocation.entry_id,
      revision:group.allocation.revision,seats:group.allocation.seats});
  });
  bById('batch-status').textContent = `组座方案 · ${plan.status}`;
  bById('batch-stamp').textContent = plan.plan_id;
  bById('batch-download').disabled = false;
}

async function runBatch() {
  bById('batch-run').disabled = true;
  bById('batch-download').disabled = true;
  bById('batch-status').textContent = '正在核对同场库存…';
  try {
    const groups = readBatchGroups();
    const payload = {as_of:batchAsOf || new Date().toISOString(),groups,
      previous_holds:groups.map(group=>batchPrior.get(group.group_id)).filter(Boolean)};
    const plan = await (await fetch('/api/v1/group_booking',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})).json();
    if (plan.code==='REQUEST_INVALID') throw new Error(Object.entries(plan.fields).map(([field,reason])=>`${field}：${reason}`).join('；'));
    renderBatch(plan);
  } catch (error) {
    bById('batch-status').textContent = error.message;
  } finally {
    bById('batch-run').disabled = false;
  }
}

function adoptCase(row) {
  const request = row.request;
  batchShow = request.groups[0]?.show || '河声19:30';
  batchAsOf = request.as_of || null;
  bById('batch-show').value = batchShow;
  batchPrior.clear();
  (request.previous_holds || []).forEach(hold=>batchPrior.set(hold.group_id,hold));
  batchGroups = request.groups.map(group=>({group_id:group.group_id,wheelchairs:group.wheelchairs,
    companions:group.companions,max_price:group.max_price,max_gap:group.max_gap,step_free:group.step_free}));
  renderBatchInputs();
}

async function loadBatchCase() {
  const cases = await (await fetch('/api/v1/group_booking/cases')).json();
  const row = cases.find(item=>item.key===bById('batch-case').value) || cases[0];
  if (!row) return;
  adoptCase(row);
  await runBatch();
}

async function startBatch() {
  try {
    const cases = await (await fetch('/api/v1/group_booking/cases')).json();
    bById('batch-case').innerHTML = cases.map(row=>`<option value="${batchText(row.key)}">${batchText(row.label)}</option>`).join('');
    bById('batch-case').addEventListener('change',loadBatchCase);
    await loadBatchCase();
    bById('batch-add').addEventListener('click',()=>{
      batchGroups = readBatchGroups();
      batchGroups.push({group_id:`G${batchGroups.length+1}`,wheelchairs:1,companions:1,max_price:500,max_gap:2,step_free:true});
      renderBatchInputs();
    });
    bById('batch-inputs').addEventListener('click',event=>{
      const remove = event.target.closest('[data-remove]');
      if (!remove) return;
      batchGroups = readBatchGroups();
      batchGroups.splice(Number(remove.dataset.remove),1);
      if (!batchGroups.length) batchGroups=[{group_id:'G1',wheelchairs:1,companions:1,max_price:500,max_gap:2,step_free:true}];
      renderBatchInputs();
    });
    bById('batch-form').addEventListener('submit',event=>{event.preventDefault();runBatch();});
    bById('batch-download').addEventListener('click',()=>{
      if (!batchPlan) return;
      const url=URL.createObjectURL(new Blob([JSON.stringify(batchPlan,null,2)],{type:'application/json'}));
      const link=document.createElement('a');
      link.href=url; link.download=`组座方案-${batchPlan.plan_id}.json`; link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
  } catch (error) {
    bById('batch-status').textContent = error.message;
  }
}
startBatch();
