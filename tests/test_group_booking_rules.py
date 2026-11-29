import pytest

from seatpair.access_request.contracts import RequestError
from seatpair.group_booking.service import parse_batch, plan
from seatpair.settings import source_records

SHOW='河声19:30'


def group(key, wheelchairs=1, companions=2, max_price=500, max_gap=2, step_free=True, show=SHOW):
    return {'group_id':key,'show':show,'wheelchairs':wheelchairs,'companions':companions,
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


def test_hard_rules_respected_in_batch():
    receipt=plan(body([group('G1',1,2,max_price=200),group('G2',1,2,max_price=500)]),source_records()).as_receipt()
    by_id={decision['group_id']:decision for decision in receipt['groups']}
    assert by_id['G1']['status']=='waitlisted'
    assert '整组超预算' in by_id['G1']['waitlist']['reasons']
    assert by_id['G2']['status']=='recommended'


def test_step_free_requirement_falls_back_to_waitlist():
    rows=ledger(entry('A1',1,'C',[(1,'W'),(2,'C'),(3,'C')],step_free=False))
    receipt=plan(body([group('G1')]),rows).as_receipt()
    assert receipt['groups'][0]['status']=='waitlisted'
    assert '路线含台阶' in receipt['groups'][0]['waitlist']['reasons']
    relaxed=plan(body([group('G1',step_free=False)]),rows).as_receipt()
    assert relaxed['groups'][0]['status']=='recommended'


def test_other_show_never_gets_this_show_seat():
    receipt=plan(body([group('G1',show='河声14:00')]),source_records()).as_receipt()
    decision=receipt['groups'][0]
    assert decision['status']=='recommended'
    assert decision['allocation']['show']=='河声14:00'
    assert 'R-51' == decision['allocation']['entry_id']


def test_unknown_show_waitlists_with_show_reason():
    receipt=plan(body([group('G1',show='不存在场次')]),source_records()).as_receipt()
    decision=receipt['groups'][0]
    assert decision['status']=='waitlisted'
    assert decision['waitlist']['reasons']==['场次不同']


def test_wheelchair_count_exceeds_row_capacity():
    receipt=plan(body([group('G1',3,0,900,3)]),source_records()).as_receipt()
    assert receipt['groups'][0]['status']=='waitlisted'
    assert '无法完整组座' in receipt['groups'][0]['waitlist']['reasons']


def test_same_seat_count_cannot_exceed_row_stock():
    receipt=plan(body([group('G1',2,4,850,2)]),source_records()).as_receipt()
    assert receipt['recommended']==0


def test_batch_field_limits_match_single_search():
    with pytest.raises(RequestError) as error:
        parse_batch(body([group('G1',13,0)]),source_records())
    assert 'groups[0].wheelchairs' in error.value.errors


def test_batch_rejects_partial_previous_seats():
    with pytest.raises(RequestError) as error:
        parse_batch(body([group('G1')],previous=[{'group_id':'G1','entry_id':'R-2','revision':1,
                        'seats':[{'show':SHOW,'row':'B','number':'7','kind':'W'}]}]),source_records())
    assert any('座号' in reason for reason in error.value.errors.values())


def test_failed_groups_do_not_reserve_seats():
    # G1 条件过严无法落座，不得占用 R-2；G2 应拿到 R-2 的组合。
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')],price=120))
    receipt=plan(body([group('G1',1,2,max_price=100),group('G2',1,2,max_price=500)]),rows).as_receipt()
    by_id={decision['group_id']:decision for decision in receipt['groups']}
    assert by_id['G1']['status']=='waitlisted'
    assert by_id['G2']['allocation']['seat_numbers']==[1,2,3]


def test_plan_is_stable_across_group_order():
    rows=source_records()
    first=plan(body([group('G1'),group('G2',2,1,650,3)]),rows)
    second=plan(body([group('G2',2,1,650,3),group('G1')]),rows)
    first_seats={decision.group.group_id:decision.option.physical for decision in first.groups if decision.option}
    second_seats={decision.group.group_id:decision.option.physical for decision in second.groups if decision.option}
    assert first_seats==second_seats


def test_inventory_revision_invalidates_prior_seat_allocation():
    old=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C')]))
    previous=[{'group_id':'G1','entry_id':'A1','revision':1,
               'seats':[{'show':SHOW,'row':'B','number':n,'kind':kind} for n,kind in [(1,'W'),(2,'C'),(3,'C')]]}]
    assert plan(body([group('G1')],previous),old).groups[0].change.prior_stale is False
    updated=ledger(entry('A1',2,'B',[(1,'W'),(2,'C'),(3,'C')]))
    later=plan(body([group('G1')],previous,as_of='2026-11-29T12:00:00+08:00'),updated)
    assert later.groups[0].change.prior_stale is True
    assert later.groups[0].change.kept  # 物理座位未变，仍保留原位


def test_two_groups_can_share_one_row_with_disjoint_seats():
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C'),(4,'W'),(5,'C'),(6,'C')]))
    receipt=plan(body([group('G1',1,2),group('G2',1,2)]),rows).as_receipt()
    assert receipt['recommended']==2
    claimed=[]
    for decision in receipt['groups']:
        claimed.extend((seat['row'],seat['number']) for seat in decision['allocation']['seats'])
    assert len(claimed)==len(set(claimed))==6
    assert {seat['number'] for decision in receipt['groups'] for seat in decision['allocation']['seats']}=={1,2,3,4,5,6}
    assert all(decision['allocation']['entry_id']=='A1' for decision in receipt['groups'])


def test_three_small_groups_use_one_wide_row():
    rows=ledger(entry('A1',1,'B',[(1,'W'),(2,'C'),(3,'C'),(4,'W'),(5,'C'),(6,'C'),(7,'W'),(8,'C'),(9,'C')]))
    receipt=plan(body([group('G1',1,2),group('G2',1,2),group('G3',1,2)]),rows).as_receipt()
    assert receipt['recommended']==3
    numbers=[seat['number'] for decision in receipt['groups'] for seat in decision['allocation']['seats']]
    assert len(numbers)==len(set(numbers))==9


def test_chained_swap_fills_two_waitlisted_groups():
    # 一条 12 座整排：G1 需要 3 座且有很多组合；G2、G3 各需要 3 座但组合受限，
    # 首轮后若仍有空位，换座应让三组都落座。
    seats=[]
    numbers=[1,2,3,4,5,6,7,8,9,10,11,12]
    for number in numbers:
        seats.append((number,'W' if number%4==1 else 'C'))
    seats[0]=(1,'W'); seats[4]=(5,'W'); seats[8]=(9,'W')
    rows=ledger(entry('A1',1,'B',seats))
    receipt=plan(body([group('G1',1,2,max_gap=8),group('G2',1,2,max_gap=2),group('G3',1,2,max_gap=2)]),rows).as_receipt()
    assert receipt['recommended']==3
    numbers=[seat['number'] for decision in receipt['groups'] for seat in decision['allocation']['seats']]
    assert len(numbers)==len(set(numbers))==9


def test_allocator_finds_maximum_matching_on_shared_row():
    seats=[(1,'W'),(2,'W'),(3,'W'),(4,'W'),(5,'C'),(6,'C'),(7,'C'),(8,'C')]
    rows=ledger(entry('A1',1,'B',seats))
    groups=[group('G0',1,2,max_gap=3),group('G1',1,1,max_gap=8),
            group('G2',1,1,max_gap=3),group('G3',1,2,max_gap=3)]
    receipt=plan(body(groups),rows).as_receipt()
    assert receipt['recommended']==3
    assert receipt['waitlisted']==1
    claimed=[seat['number'] for decision in receipt['groups'] if decision['allocation']
             for seat in decision['allocation']['seats']]
    assert len(claimed)==len(set(claimed))
