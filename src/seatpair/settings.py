from pathlib import Path
from json import JSONDecodeError,JSONDecoder

CENTER=Path(__file__).resolve().parents[2]
TITLE,ROLE,FORM='场馆轮椅席组座推荐','剧院票务专员','无障碍组座申请'
SCENARIO='座位图邻接组合、陪同席连座和轮椅席库存、视线排序'
WORKBENCH=CENTER/'workbench'


def prevent_literals(constant):
    raise ValueError('业务文件含不可用数字 '+constant)


def read_json(path):
    ledger=Path(path)
    if ledger.stat().st_size>32*1024*1024:
        raise ValueError('单份输入最大 32 MiB')
    raw=ledger.read_bytes().decode('utf-8-sig')
    try:
        return JSONDecoder(parse_constant=prevent_literals).decode(raw)
    except JSONDecodeError as issue:
        raise ValueError(f'第 {issue.lineno} 行第 {issue.colno} 字符处违反 JSON 语法') from issue


def named_ledger(filename):
    return CENTER/'sample_data'/filename


def source_records(path=None):
    business_events=read_json(named_ledger('剧场无障碍座位库存.json') if path is None else path)
    if isinstance(business_events,list):
        return business_events
    raise ValueError('导入业务记录应为数组')


def group_case_records():
    scenarios=read_json(named_ledger('同场多组批次.json'))
    if not isinstance(scenarios,list):
        raise ValueError('批次样例需为业务单据列表')
    for scenario in scenarios:
        if not isinstance(scenario,dict) or not isinstance(scenario.get('key'),str) or 'request' not in scenario:
            raise ValueError('批次样例须含单号与请求')
    return scenarios


def case_records():
    scenarios=read_json(named_ledger('reference_requests.json'))
    if not isinstance(scenarios,list):
        raise ValueError('样例需为业务单据列表')
    seen=set()
    for scenario in scenarios:
        name=scenario.get('key') if isinstance(scenario,dict) else None
        if not isinstance(name,str) or not name or name in seen:
            raise ValueError('样例须有唯一单号')
        seen.add(name)
    return scenarios
