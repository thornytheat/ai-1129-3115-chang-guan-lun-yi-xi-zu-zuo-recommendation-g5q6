from copy import deepcopy

import pytest

from seatpair.group_booking.contracts import BatchRequest, PartyRequest, PriorHold
from seatpair.group_booking.service import parse_batch, plan
from seatpair.settings import source_records
from seatpair.access_request.contracts import RequestError

SHOW='河声19:30'


def group(key, wheelchairs=1, companions=2, max_price=500, max_gap=2, step_free=True):
    return {'group_id':key,'show':SHOW,'wheelchairs':wheelchairs,'companions':companions,
            'step_free':step_free,'max_price':max_price,'max_gap':max_gap}


def body(groups, previous=None, as_of='2026-11-29T11:00:00+08:00'):
    return {'as_of':as_of,'groups':groups,'previous_holds':previous or []}


def ledger(*entries):
    return list(entries)


def entry(key, revision, row, seats, price=100, sight=.9, blocked=(), section='池座', step_free=True, show=SHOW):
    return {'id':key,'revision':revision,'published_at':'2026-11-20T08:00:00+08:00',
            'effective_from':'2026-11-20T08:00:00+08:00','effective_to':None,'status':'live',
            'title':f'{key} · {row} 排','index_text':f'小剧场 {show} 轮椅','group':section,
            'facts':{'show':show,'row':row,'seats':[list(seat) for seat in seats],'step_free':step_free,
                     'price':price,'sight':sight,'blocked':list(blocked),'section':section}}


def test_two_groups_get_distinct_physical_seats():
    receipt=plan(body([group('G1'),group('G2',2,1,650,3)]),source_records()).as_receipt()
    assert receipt['status']=='可确认'
    claimed=[]
    for decision in receipt['groups']:
        assert decision['status']=='recommended'
        claimed.append({(seat['show'],seat['row'],seat['number']) for seat in decision['allocation']['seats']})
    assert claimed[0].isdisjoint(claimed[1])
    assert receipt['requested']==2 and receipt['recommended']==2 and receipt['waitlisted']==0


def test_duplicate_stock_entries_cannot_double_book_one_seat():
    # 两条不同库存条目指向 B 排同一些座位；两组同时提交时只能有一组拿到。
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')]),
                entry('A2',1,'B',[(1,'W'),(2,'C'),(3,'C')]))
    receipt=plan(body([group('G1'),group('G2')]),rows).as_receipt()
    assert receipt['recommended']==1
    assert receipt['waitlisted']==1
    claimed=[seat for decision in receipt['groups'] if decision['allocation']
             for seat in decision['allocation']['seats']]
    assert len(claimed)==len({(seat['show'],seat['row'],seat['number']) for seat in claimed})
    assert any(conflict['seat']=={'show':SHOW,'row':'B','number':1} for conflict in receipt['inventory']['conflicts'])


def test_previous_hold_kept_when_it_does_not_block_another_party():
    rows=source_records()
    first=plan(body([group('G1'),group('G2',2,1,650,3)]),rows)
    previous=[{'group_id':'G1','entry_id':'R-2','revision':1,
               'seats':[{'show':SHOW,'row':'B','number':n,'kind':kind} for n,kind in
                        [(7,'W'),(8,'C'),(9,'C')]]}]
    revised=plan(body([group('G1'),group('G2',2,1,650,3)],previous),rows)
    decision=next(d for d in revised.groups if d.group.group_id=='G1')
    assert decision.change.changed is False
    assert decision.change.kept and len(decision.change.kept)==3
    assert first.plan_id!=revised.plan_id


def test_previous_hold_yields_the_only_seat_another_party_can_use():
    # G2 需要 2 轮椅 1 陪同，只有 A1 排得下；G1 原占 A1，须让出改坐 D 排。
    previous=[{'group_id':'G1','entry_id':'A1','revision':1,
               'seats':[{'show':SHOW,'row':'B','number':n,'kind':kind} for n,kind in [(1,'W'),(2,'C'),(3,'C')]]}]
    rows=[entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'W')]),
          entry('B1',1,'D',[(8,'W'),(9,'C'),(10,'C')])]
    receipt=plan(body([group('G1'),group('G2',2,1,650,3)],previous),rows).as_receipt()
    by_id={decision['group_id']:decision for decision in receipt['groups']}
    assert by_id['G1']['allocation']['row']=='D'
    assert by_id['G2']['allocation']['row']=='B'
    assert by_id['G1']['change']['changed'] is True
    assert by_id['G2']['status']=='recommended'


def test_waitlist_opens_a_seat_for_another_group():
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')]))
    receipt=plan(body([group('G1'),group('G2',2,1,650,3)],as_of='2026-11-29T11:00:00+08:00'),rows).as_receipt()
    assert receipt['waitlisted']==1
    assert receipt['waitlist'][0]['position']==1
    assert receipt['waitlist'][0]['reasons']


def test_unfillable_group_goes_to_waitlist_with_diagnosis():
    receipt=plan(body([group('G1',2,4,850,2)]),source_records()).as_receipt()
    decision=receipt['groups'][0]
    assert decision['status']=='waitlisted'
    assert '无法完整组座' in decision['waitlist']['reasons']
    assert decision['waitlist']['evidence']['layout_options']==0


def test_every_failed_group_reports_reasons_and_position():
    receipt=plan(body([group('G1',2,4),group('G2',3,3),group('G3',1,0,100)]),source_records()).as_receipt()
    positions=[entry['position'] for entry in receipt['waitlist']]
    assert positions==list(range(1,len(receipt['waitlist'])+1))
    for decision in receipt['groups']:
        if decision['status']=='waitlisted':
            assert decision['waitlist']['reasons']
            assert decision['allocation'] is None


def test_stale_previous_hold_is_recomputed_after_inventory_update():
    old=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')]))
    previous=[{'group_id':'G1','entry_id':'A1','revision':1,
               'seats':[{'show':SHOW,'row':'B','number':n,'kind':kind} for n,kind in [(1,'W'),(2,'C'),(3,'C')]]}]
    first=plan(body([group('G1')],previous),old)
    assert first.groups[0].change.changed is False
    # 库存更新：A1 新修订把这些座位标记为占用，旧建议失效，改用新条目。
    updated=ledger({'id':'A1','revision':2,'published_at':'2026-11-28T08:00:00+08:00',
                    'effective_from':'2026-11-20T08:00:00+08:00','effective_to':None,'status':'live',
                    'title':'A1 · B 排','index_text':'小剧场 轮椅','group':'池座',
                    'facts':{'show':SHOW,'row':'B','seats':[[1,'W'],[2,'C'],[3,'C']],'step_free':True,
                             'price':100,'sight':.9,'blocked':[1,2,3],'section':'池座'}},
                   entry('B1',1,'D',[(8,'W'),(9,'C'),(10,'C')]))
    later=plan(body([group('G1')],previous,as_of='2026-11-29T12:00:00+08:00'),updated)
    decision=later.groups[0]
    assert decision.option is not None
    assert decision.option.row=='D'
    assert decision.change.prior_stale is True
    assert decision.change.changed is True


def test_batch_rejects_duplicate_group_ids():
    with pytest.raises(RequestError) as error:
        parse_batch(body([group('G1'),group('G1')]),source_records())
    assert any('重复' in reason for reason in error.value.errors.values())


def test_previous_hold_must_belong_to_batch():
    with pytest.raises(RequestError) as error:
        parse_batch(body([group('G1')],previous=[{'group_id':'X','entry_id':'R-2','revision':1,
                        'seats':[{'show':SHOW,'row':'B','number':7,'kind':'W'}]}]),source_records())
    assert 'previous_holds[0].group_id' in error.value.errors


def test_seat_type_must_match_inventory():
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')]))
    receipt=plan(body([group('G1',1,2)]),rows).as_receipt()
    assert receipt['groups'][0]['status']=='recommended'
    assert receipt['groups'][0]['allocation']['wheelchair_seats']==[1]


def test_inventory_refresh_invalidates_previous_plan_end_to_end():
    rows=source_records()
    previous=[{'group_id':'G1','entry_id':'R-2','revision':1,
               'seats':[{'show':SHOW,'row':'B','number':n,'kind':kind} for n,kind in [(7,'W'),(8,'C'),(9,'C')]]}]
    before=plan(body([group('G1'),group('G2',2,1,650,3)],previous),rows)
    assert before.groups[0].change.changed is False
    # 同日午后 R-2 修订把 B 排原组合标记为占用：旧建议失效，方案必须用新库存重算。
    refreshed=[{**row,'published_at':'2026-11-29T13:00:00+08:00'}
               if row['id']=='R-2' and row['revision']==2 else row for row in rows]
    refreshed=[{**row,'facts':{**row['facts'],'blocked':[7,8,9]}}
               if row['id']=='R-2' and row['revision']==2 else row for row in refreshed]
    later=plan(body([group('G1'),group('G2',2,1,650,3)],previous,as_of='2026-11-29T14:00:00+08:00'),refreshed)
    decision=later.groups[0]
    assert decision.change.prior_stale is True
    assert decision.option is not None and decision.option.entry_id!='R-2'
    assert all(not (seat[0]==SHOW and seat[1]=='B' and seat[2] in (7,8,9)) for seat in decision.option.physical)
