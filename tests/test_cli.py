import json

from seatpair.cli import main


def test_cli_json_success(capsys):
    assert main(['search','primary'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['results']
    assert 'R-2' in result['audit']['selection_order']


def test_cli_unknown_case_is_an_error(capsys):
    assert main(['search','absent'])==2
    captured=capsys.readouterr()
    assert json.loads(captured.err)['code']=='OPERATION_FAILED'
    assert captured.out==''


def test_cli_evaluate(capsys):
    assert main(['evaluate','--cutoff','3'])==0
    result=json.loads(capsys.readouterr().out)
    assert result['cutoff']==3
    assert result['judged']==2


def test_cli_custom_request_does_not_mutate_samples(capsys,tmp_path):
    import seatpair.settings as settings
    payload=settings.case_records()[0]['request']; payload['top_k']=1
    path=tmp_path/'request.json'
    path.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    assert main(['inspect',str(path)])==0
    result=json.loads(capsys.readouterr().out)
    assert len(result['results'])==1
    assert settings.case_records()[0]['request']['top_k']>1


def test_cli_plan_command(capsys,tmp_path):
    from seatpair.settings import group_case_records
    path=tmp_path/'batch.json'
    path.write_text(json.dumps(group_case_records()[1]['request'],ensure_ascii=False),encoding='utf-8')
    assert main(['plan',str(path)])==0
    result=json.loads(capsys.readouterr().out)
    assert result['status']=='部分候补'
    assert result['recommended']+result['waitlisted']==3
    assert result['waitlist'][0]['position']==1
