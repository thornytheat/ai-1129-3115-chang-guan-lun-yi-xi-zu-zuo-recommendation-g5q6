import unicodedata

from ..access_request.contracts import RequestError
from ..access_request.parsing import instant
from ..access_request.service import Field, FIELD_RULES, BUSINESS_LIMITS, verify_business_fields
from ..performance_inventory.service import snapshot
from .allocation import HARD_LIMIT_GROUPS, solve
from .contracts import BatchRequest, PartyRequest, PriorHold

GROUP_FIELDS={name:Field(*rule,BUSINESS_LIMITS.get(name)) for name,rule in FIELD_RULES.items()}


def _text(value, label, errors, field):
    if not isinstance(value,str) or not value.strip() or len(value)>640:
        errors[field]=f'{label}必须为 1 至 640 字的文本'
        return None
    return unicodedata.normalize('NFKC',value).strip()


def parse_group(raw, errors, prefix):
    if not isinstance(raw,dict):
        errors[prefix]='组座单必须为对象'
        return None
    allowed=set(GROUP_FIELDS)|{'group_id'}
    unknown=sorted(set(raw)-allowed)
    if unknown:
        errors[f'{prefix}.{unknown[0]}']='未知业务条件'
    group_id=_text(raw.get('group_id'),'组号',errors,f'{prefix}.group_id')
    answers={}
    for name,field in GROUP_FIELDS.items():
        try:
            if name not in raw:
                raise ValueError('缺少'+field.title)
            answers[name]=field.clean(raw[name])
        except ValueError as issue:
            errors[f'{prefix}.{name}']=str(issue)
    if group_id is None or len(answers)!=len(GROUP_FIELDS):
        return None
    try:
        verify_business_fields(answers)
    except RequestError as issue:
        errors.update({f'{prefix}.{name}':reason for name,reason in issue.errors.items()})
        return None
    return PartyRequest(group_id,**answers)


def parse_prior(raw, errors, prefix):
    if not isinstance(raw,dict):
        errors[prefix]='原组座必须为对象'
        return None
    allowed={'group_id','entry_id','revision','seats'}
    unknown=sorted(set(raw)-allowed)
    if unknown:
        errors[f'{prefix}.{unknown[0]}']='未知字段'
    group_id=_text(raw.get('group_id'),'组号',errors,f'{prefix}.group_id')
    entry_id=_text(raw.get('entry_id'),'库存条目',errors,f'{prefix}.entry_id')
    revision=raw.get('revision')
    if revision is not None and (type(revision) is not int or revision<1):
        errors[f'{prefix}.revision']='修订号应为正整数'
    seats=raw.get('seats')
    kinds=[]
    if not isinstance(seats,list) or not seats:
        errors[f'{prefix}.seats']='原座位必须为非空数组'
    else:
        seen=set()
        for slot,seat in enumerate(seats):
            if not isinstance(seat,dict):
                errors[f'{prefix}.seats[{slot}]']='座位须含 show、row、number、kind'
                continue
            show=_text(seat.get('show'),'场次',errors,f'{prefix}.seats[{slot}].show')
            row=_text(seat.get('row'),'排号',errors,f'{prefix}.seats[{slot}].row')
            number=seat.get('number')
            kind=seat.get('kind')
            if type(number) is not int or not 1<=number<=120:
                errors[f'{prefix}.seats[{slot}].number']='座号应为 1–120 的整数'
                continue
            if kind not in ('W','C'):
                errors[f'{prefix}.seats[{slot}].kind']='席型应为 W 或 C'
                continue
            if show is None or row is None:
                continue
            key=(show,row,number)
            if key in seen:
                errors[f'{prefix}.seats[{slot}]']='原座位重复'
                continue
            seen.add(key)
            kinds.append((show,row,number,kind))
    if errors.get(f'{prefix}.seats') or group_id is None or entry_id is None or not kinds:
        return None
    return PriorHold(group_id,entry_id,revision,tuple(kinds))


def parse_batch(body, history):
    if not isinstance(body,dict):
        raise RequestError(dict(batch='批次必须为对象'))
    errors={}
    try:
        at=instant(body.get('as_of'))
    except ValueError as problem:
        errors['as_of']=str(problem)
        at=None
    raw_groups=body.get('groups')
    if not isinstance(raw_groups,list) or not raw_groups:
        errors['groups']='组座单须为非空数组'
        raw_groups=[]
    elif len(raw_groups)>HARD_LIMIT_GROUPS:
        errors['groups']=f'单批最多 {HARD_LIMIT_GROUPS} 组'
    groups=[]
    seen=set()
    for index,raw in enumerate(raw_groups):
        prefix=f'groups[{index}]'
        group=parse_group(raw,errors,prefix)
        if group is None:
            continue
        if group.group_id in seen:
            errors[f'{prefix}.group_id']='组号重复'
            continue
        seen.add(group.group_id)
        groups.append(group)
    raw_previous=body.get('previous_holds',[])
    if not isinstance(raw_previous,list):
        errors['previous_holds']='原组座须为数组'
        raw_previous=[]
    previous=[]
    seen_prior=set()
    for index,raw in enumerate(raw_previous):
        prefix=f'previous_holds[{index}]'
        hold=parse_prior(raw,errors,prefix)
        if hold is None:
            continue
        if hold.group_id not in seen:
            errors[f'{prefix}.group_id']='原组座组号不在本批'
            continue
        if hold.group_id in seen_prior:
            errors[f'{prefix}.group_id']='原组座组号重复'
            continue
        seen_prior.add(hold.group_id)
        previous.append(hold)
    if errors:
        raise RequestError(errors)
    if at is None:
        raise RequestError(dict(as_of='需要带时区的 ISO 8601 时间'))
    return BatchRequest(at,tuple(groups),tuple(previous))


def plan(body, history):
    request=parse_batch(body,history)
    view=snapshot(history,request.as_of)
    return solve(request,view)
