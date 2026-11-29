from copy import deepcopy

import pytest

from seatpair.flow import sample_run,run_search
from seatpair.settings import case_records,source_records
from seatpair.seat_graph.matching import best_group


def test_business_counterexample():
    seats=[[1,'W'],[2,'C'],[3,'W'],[4,'C']]
    assert best_group(seats,{2},2,1,2)[2:]==((1,3),(4,))
    assert best_group(seats,{2},2,2,2) is None
    assert best_group(seats,set(),1,2,1)[2:]==((3,),(2,4))


def test_secondary_case_retrieves_alternative():
    receipt=sample_run('secondary').receipt()
    assert 'R-14' in receipt['audit']['selection_order']
    assert receipt['audit']['status']=='可复核'


def test_primary_has_explainable_rejection():
    receipt=sample_run('primary').receipt()
    reason='无法完整组座'
    assert any(reason in item['reasons'] for item in receipt['rejections'])


def test_future_payload_cannot_change_current_business_result():
    events=source_records(); request=case_records()[0]['request']
    adjusted=deepcopy(events)
    for row in adjusted:
        if row.get('future_fixture'):
            row['facts']={}
            row['title']='尚未公布的替换记录'
    assert run_search(request,events).receipt()==run_search(request,adjusted).receipt()


def test_all_review_cases_produce_stable_outputs():
    for entry in case_records():
        initial=run_search(entry['request'],source_records()).receipt()
        flipped=run_search(entry['request'],source_records()[::-1]).receipt()
        assert initial==flipped
