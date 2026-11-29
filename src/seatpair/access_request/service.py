from dataclasses import dataclass
from .contracts import RequestError,AccessOrder
from .parsing import tokenize,typed,instant,fragments,MAX_TEXT

FIELD_RULES={'show': ('text', '场次'),
 'wheelchairs': ('int', '轮椅席数量'),
 'companions': ('int', '陪同席数量'),
 'step_free': ('bool', '要求全程无台阶'),
 'max_price': ('int', '组座总预算元'),
 'max_gap': ('int', '最大可接受座位间距')}
BUSINESS_LIMITS={'wheelchairs': (1, 12), 'companions': (0, 12), 'max_price': (1, 100000), 'max_gap': (0, 20)}


@dataclass(frozen=True)
class Field:
    kind: str
    title: str
    limits: tuple | None

    def clean(self,hold_option):
        value=typed(hold_option,self.kind)
        if not self.limits:
            return value
        minimum,maximum=self.limits
        if value<minimum or value>maximum:
            raise ValueError(f'{self.title}不在 {minimum}–{maximum} 范围内')
        return value


FORM={code:Field(*rule,BUSINESS_LIMITS.get(code)) for code,rule in FIELD_RULES.items()}


def parse(body):
    if not isinstance(body,dict):
        raise RequestError(dict(request='查询单必须为对象'))
    invalid={}
    raw=body.get('text','')
    k=body.get('top_k',8)
    if not isinstance(raw,str) or len(raw)>MAX_TEXT:
        invalid['text']='关键词字数超限'
    if type(k) is not int or k<1 or k>30:
        invalid['top_k']='应为 1 至 30 的整数'
    try:
        timestamp=instant(body.get('as_of'))
    except ValueError as problem:
        invalid['as_of']=str(problem)
    supplied=body.get('criteria')
    if not isinstance(supplied,dict):
        raise RequestError({**invalid,'criteria':'查询表单缺失'})
    answers={}
    invalid.update({name:'未知业务条件' for name in sorted(supplied.keys()-FORM.keys())})
    for name,field in FORM.items():
        try:
            if name not in supplied:
                raise ValueError('缺少'+field.title)
            answers[name]=field.clean(supplied[name])
        except ValueError as issue:
            invalid[name]=str(issue)
    if invalid:
        raise RequestError(invalid)
    verify_business_fields(answers)
    return AccessOrder(raw,timestamp,answers,tokenize(raw),k)


def describe_request(order):
    return {'text':order.text,'criteria':order.party_requirements,'as_of':order.as_of.isoformat(),'top_k':order.top_k,
            'terms':[dict(term=hold_option.term,offset=[hold_option.start,hold_option.end],excerpt=hold_option.excerpt(order.text)) for hold_option in order.terms]}

def verify_business_fields(business):
    invalid={}
    if business['wheelchairs']+business['companions']>12:
        invalid['companions']='单笔组座最多覆盖 12 个席位'
    if invalid:
        raise RequestError(invalid)
