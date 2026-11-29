function visualization(rows) {
  if (!rows.length) return '<p class="empty">当前场次没有满足整组要求的席位。</p>';
  const seats=rows.flatMap(row=>row.evidence.seat_map.map(part=>part[0]));
  const first=Math.min(...seats),last=Math.max(...seats);
  const headers=Array.from({length:last-first+1},(_,position)=>first+position);
  return `<table><thead><tr><th scope="col">排</th>${headers.map(value=>`<th scope="col">${value}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>{const e=row.evidence;return `<tr><th scope="row"><button data-id="${text(row.id)}" aria-label="查看${text(e.row_label)}排">${text(e.row_label)}</button></th>${headers.map(number=>{const code=e.wheelchair_seats.includes(number)?'wheel':e.companion_seats.includes(number)?'guest':e.seat_map.some(part=>part[0]===number)?'free':'outside';return `<td class="${code}">${{wheel:'轮',guest:'陪',free:'·',outside:''}[code]}</td>`;}).join('')}</tr>`;}).join('')}</tbody></table>`;
}
function evidenceFor(row) {
  const e=row.evidence;
  return evidenceCard(row,[['座区',e.section || row.group],['排号',e.row_label],['轮椅席',e.wheelchair_seats],['陪同席',e.companion_seats],['整组票价',`${e.total_yuan} 元`],['最远座位跨度',e.seat_span]]);
}
