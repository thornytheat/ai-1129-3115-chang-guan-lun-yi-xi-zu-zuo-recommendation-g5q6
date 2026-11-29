from fastapi.testclient import TestClient

from seatpair.api import app
from seatpair.settings import source_records

client=TestClient(app)
SHOW='河声19:30'


def group(key, wheelchairs, companions):
    return {'group_id':key,'show':SHOW,'wheelchairs':wheelchairs,'companions':companions,
            'step_free':True,'max_price':650,'max_gap':3}


def test_group_booking_endpoint_matches_service():
    body={'as_of':'2026-11-29T11:00:00+08:00','groups':[group('G1',1,2),group('G2',2,1)]}
    response=client.post('/api/v1/group_booking',json=body)
    assert response.status_code==200
    receipt=response.json()
    assert receipt['recommended']==2
    seats=[(seat['show'],seat['row'],seat['number']) for decision in receipt['groups']
           for seat in decision['allocation']['seats']]
    assert len(seats)==len(set(seats))


def test_group_booking_typed_error_is_422():
    body={'as_of':'2026-11-29T11:00:00+08:00','groups':[{'group_id':'G1'}]}
    response=client.post('/api/v1/group_booking',json=body)
    assert response.status_code==422
    assert response.json()['code']=='REQUEST_INVALID'
    assert 'groups[0].show' in response.json()['fields']


def test_group_booking_every_group_accounted_for():
    body={'as_of':'2026-11-29T11:00:00+08:00',
          'groups':[group('G1',1,2),group('G2',2,1),group('G3',3,3)]}
    receipt=client.post('/api/v1/group_booking',json=body).json()
    assert len(receipt['groups'])==3
    assert receipt['recommended']+receipt['waitlisted']==3
    assert sum(decision['status']=='recommended' for decision in receipt['groups'])==receipt['recommended']


def test_group_case_samples_replay_successfully():
    cases=client.get('/api/v1/group_booking/cases').json()
    assert {row['key'] for row in cases}=={'shared-show','overflow','keep-seat'}
    for row in cases:
        response=client.post('/api/v1/group_booking',json=row['request'])
        assert response.status_code==200
        receipt=response.json()
        assert receipt['recommended']+receipt['waitlisted']==len(row['request']['groups'])
    kept=client.post('/api/v1/group_booking',json=cases[2]['request']).json()
    assert kept['groups'][0]['change']['changed'] is False
