from dataclasses import replace
from itertools import combinations
from math import isfinite
import hashlib
import json

from ..sightline_balance.scoring import utility
from .contracts import AllocationPlan, GroupDecision, SeatChange, SeatUse, seat_receipt

HARD_LIMIT_GROUPS = 24
OPTIONS_PER_ENTRY = 64
OPTIONS_PER_GROUP = 512
BRANCH_PER_GROUP = 64


def seat_layouts(facts, show, wheelchairs, companions, max_gap):
    """枚举行内满足间距约束的所有席位组合，按紧凑程度排序。"""
    if facts['show']!=show:
        return []
    blocked=set(facts['blocked'])
    kinds={number:kind for number,kind in facts['seats']}
    wheels=sorted(number for number,kind in facts['seats'] if kind=='W' and number not in blocked)
    guests=sorted(number for number,kind in facts['seats'] if kind=='C' and number not in blocked)
    if wheelchairs<1 or wheelchairs>len(wheels) or companions>len(guests):
        return []
    layouts=set()
    for primary in combinations(wheels,wheelchairs):
        for secondary in combinations(guests,companions):
            if any(min(abs(c-w) for w in primary)>max_gap for c in secondary):
                continue
            numbers=sorted(primary+secondary)
            holes=numbers[-1]-numbers[0]+1-len(numbers)
            if holes>max_gap:
                continue
            layouts.add(tuple(numbers))
    ordered=sorted(layouts,key=lambda numbers:(numbers[-1]-numbers[0]+1-len(numbers),numbers[-1]-numbers[0],numbers))
    return [(numbers,kinds) for numbers in ordered[:OPTIONS_PER_ENTRY]]


class LayoutIndex:
    """按组缓存每一条库存条目的合法席位组合，供方案生成与候诊诊断共用。"""

    def __init__(self, group, snapshot):
        self.group=group
        self.show_matched=[entry for entry in snapshot.rows if entry.facts['show']==group.show]
        self.layouts={entry.key:seat_layouts(entry.business_row(),group.show,group.wheelchairs,
                                             group.companions,group.max_gap)
                      for entry in self.show_matched}
        self.layout_ok=[entry for entry in self.show_matched if self.layouts[entry.key]]
        self.step_ok=[entry for entry in self.layout_ok if entry.facts['step_free'] or not group.step_free]
        self.budget_ok=[entry for entry in self.step_ok
                        if entry.facts['price']*group.seat_count<=group.max_price]

    def diagnose(self, options, blocked_reason=None):
        return {'show_matched':len(self.show_matched),'layout_options':len(self.layout_ok),
                'step_free_options':len(self.step_ok),'budget_options':len(self.budget_ok),
                'available_options':len(options),'blocked_reason':blocked_reason}

    def missing_reasons(self):
        if not self.show_matched:
            return ('场次不同',)
        if not self.layout_ok:
            return ('无法完整组座',)
        if not self.step_ok:
            return ('路线含台阶',)
        if not self.budget_ok:
            return ('整组超预算',)
        return ()


def entry_options(group, snapshot, index):
    """某组在快照内全部合法组座方案；同一物理座位可能来自不同库存条目。"""
    options=[]
    for entry in index.budget_ok:
        facts=entry.business_row()
        for numbers,kinds in index.layouts[entry.key]:
            cost=facts['price']*group.seat_count
            holes=numbers[-1]-numbers[0]+1-len(numbers)
            span=numbers[-1]-numbers[0]
            layout=(holes,span,tuple(n for n in numbers if kinds[n]=='W'),tuple(n for n in numbers if kinds[n]=='C'))
            score,_=utility(facts,group.criteria(),{'layout':layout,'total_yuan':cost})
            if not isfinite(score) or score<0:
                continue
            seat_kinds=tuple((number,kinds[number]) for number in numbers)
            options.append(SeatUse(entry.key,entry.revision,facts['show'],facts['section'],facts['row'],
                                   seat_kinds,cost,holes,span,score))
    ranked=sorted(options,key=lambda option:(-option.utility,option.entry_id,option.numbers))
    return tuple(ranked[:OPTIONS_PER_GROUP])


def preference(option, prior):
    overlap=len(option.physical&prior.physical) if prior else 0
    return (-overlap,-option.utility,option.entry_id,option.numbers)


def improve(assigned, order, occupied, options_by_group, previous):
    """换座改进：优先只挪一个已落座组；否则挪一个、再补一个候补组，保持总落座数增加。"""
    changed=True
    while changed:
        changed=False
        for group in order:
            if group.group_id in assigned:
                continue
            for option in options_by_group[group.group_id]:
                blockers=[holder for holder,seat in assigned.items() if not seat.physical.isdisjoint(option.physical)]
                if len(blockers)!=1:
                    continue
                holder=blockers[0]
                current=assigned[holder]
                remaining=set(occupied)-set(current.physical)
                alternatives=[alternative for alternative in options_by_group[holder]
                              if alternative.physical.isdisjoint(remaining)
                              and alternative.physical.isdisjoint(option.physical)]
                if alternatives:
                    replacement=min(alternatives,key=lambda alternative:preference(alternative,previous.get(holder)))
                    assigned[holder]=replacement
                    assigned[group.group_id]=option
                    occupied.clear(); occupied.update(remaining|set(replacement.physical)|set(option.physical))
                    changed=True
                    break
                waiting=next((other for other in order
                              if other.group_id not in assigned and other.group_id!=group.group_id),None)
                if waiting is None:
                    continue
                for replacement in options_by_group[holder]:
                    if not replacement.physical.isdisjoint(remaining):
                        continue
                    after=remaining|set(replacement.physical)
                    if not option.physical.isdisjoint(after):
                        continue
                    follow=next((candidate for candidate in options_by_group[waiting.group_id]
                                 if candidate.physical.isdisjoint(after|set(option.physical))),None)
                    if follow is None:
                        continue
                    assigned[holder]=replacement
                    assigned[group.group_id]=option
                    assigned[waiting.group_id]=follow
                    occupied.clear(); occupied.update(after|set(option.physical)|set(follow.physical))
                    changed=True
                    break
                if changed:
                    break
            if changed:
                break


def greedy(order, options_by_group, previous):
    assigned={}
    occupied=set()
    for group in order:
        candidates=[option for option in options_by_group[group.group_id]
                    if option.physical.isdisjoint(occupied)]
        if not candidates:
            continue
        choice=min(candidates,key=lambda option:preference(option,previous.get(group.group_id)))
        assigned[group.group_id]=choice
        occupied.update(choice.physical)
    return assigned,occupied


ORDERS=(
    lambda group,options,previous:(-group.seat_count,len(options),0 if group.group_id in previous else 1,group.group_id),
    lambda group,options,previous:(len(options),-group.seat_count,0 if group.group_id in previous else 1,group.group_id),
    lambda group,options,previous:(0 if group.group_id in previous else 1,-group.seat_count,len(options),group.group_id),
    lambda group,options,previous:(group.max_gap,group.seat_count,len(options),0 if group.group_id in previous else 1,group.group_id),
    lambda group,options,previous:(group.seat_count,group.max_gap,len(options),0 if group.group_id in previous else 1,group.group_id),
    lambda group,options,previous:(len(options)/group.seat_count,group.max_gap,0 if group.group_id in previous else 1,group.group_id),
)


def assignment_orders(groups, options_by_group, previous):
    for key in ORDERS:
        yield sorted(groups,key=lambda group:key(group,options_by_group[group.group_id],previous))


def quality(assigned, previous):
    kept=sum(len(assigned[group].physical&previous[group].physical) for group in assigned if group in previous)
    utility_score=sum(option.utility for option in assigned.values())
    return (len(assigned),kept,utility_score)


def allocate(groups, options_by_group, previous):
    """先用多起点贪心 + 换座得到下界，再在节点预算内做分支定界，尽量多落座且少换座。"""
    best=None
    for order in assignment_orders(groups,options_by_group,previous):
        assigned,occupied=greedy(order,options_by_group,previous)
        improve(assigned,order,occupied,options_by_group,previous)
        best=_better(best,(quality(assigned,previous),assigned,occupied))
    if best[0][0]<len(groups):
        best=_branch(groups,options_by_group,previous,best)
    return best[1],best[2]


def _better(current,candidate):
    return candidate if current is None or candidate[0]>current[0] else current


def _branch(groups, options_by_group, previous, best, budget=120000):
    candidates={group.group_id:_distinct(options_by_group[group.group_id])[:BRANCH_PER_GROUP] for group in groups}
    order={group.group_id:index for index,group in enumerate(groups)}
    remaining=list(groups)
    assigned={}
    occupied=set()
    state={'left':budget}

    def score():
        kept=sum(len(assigned[group.group_id].physical&previous[group.group_id].physical)
                 for group in groups if group.group_id in assigned and group.group_id in previous)
        return (len(assigned),kept,sum(option.utility for option in assigned.values()))

    def visit(pending):
        nonlocal best
        state['left']-=1
        if state['left']<0:
            return
        if not pending:
            record=(score(),dict(assigned),set(occupied))
            best=_better(best,record)
            return
        if len(assigned)+len(pending)<best[0][0]:
            return
        index=min(range(len(pending)),key=lambda slot:(
            sum(1 for option in candidates[pending[slot].group_id]
                if option.physical.isdisjoint(occupied)),order[pending[slot].group_id]))
        group=pending[index]
        rest=pending[:index]+pending[index+1:]
        for option in candidates[group.group_id]:
            if not option.physical.isdisjoint(occupied):
                continue
            assigned[group.group_id]=option
            occupied.update(option.physical)
            visit(rest)
            occupied.difference_update(option.physical)
            del assigned[group.group_id]
        if len(assigned)+len(rest)>=best[0][0]:
            visit(rest)

    visit(remaining)
    return best


def _distinct(options):
    seen=set()
    unique=[]
    for option in options:
        if option.physical in seen:
            continue
        seen.add(option.physical)
        unique.append(option)
    return unique


def solve(request, snapshot):
    groups=request.groups
    previous=request.previous_by_id()
    indexes={group.group_id:LayoutIndex(group,snapshot) for group in groups}
    options_by_group={group.group_id:entry_options(group,snapshot,indexes[group.group_id]) for group in groups}
    assigned,occupied=allocate(groups,options_by_group,previous)

    stale={hold.group_id:prior_is_stale(hold,snapshot) for hold in request.previous}
    decisions=[]
    for group in groups:
        option=assigned.get(group.group_id)
        prior=previous.get(group.group_id)
        if option is not None:
            decisions.append(GroupDecision(group,option,(),indexes[group.group_id].diagnose(options_by_group[group.group_id]),
                                           seat_change(prior,option,stale.get(group.group_id,False)),None,
                                           len(options_by_group[group.group_id]),len(options_by_group[group.group_id])))
            continue
        blocked=bool(options_by_group[group.group_id])
        reasons=('剩余席位不足',) if blocked else indexes[group.group_id].missing_reasons()
        if blocked and prior is not None and prior.physical and not prior.physical<=occupied:
            reasons=('剩余席位不足','原席位已被其他组使用')
        decisions.append(GroupDecision(group,None,tuple(dict.fromkeys(reasons)),
                                       indexes[group.group_id].diagnose(options_by_group[group.group_id],
                                                                        '供不应求' if blocked else '条件不满足'),
                                       seat_change(prior,None,stale.get(group.group_id,False)),None,
                                       sum(1 for option in options_by_group[group.group_id]
                                           if option.physical.isdisjoint(occupied)),
                                       len(options_by_group[group.group_id])))
    decisions=tuple(decisions)
    positions={decision.group.group_id:index for index,decision in enumerate(
        [decision for decision in decisions if decision.option is None],1)}
    decisions=tuple(replace(decision,waitlist_position=positions.get(decision.group.group_id))
                    if decision.option is None else decision for decision in decisions)

    check_disjoint(decisions)
    conflicts=seat_conflicts(snapshot.rows)
    plan_id=plan_identity(request,snapshot,decisions)
    return AllocationPlan(request,decisions,conflicts,snapshot.stamp,plan_id,frozenset(occupied))


def prior_is_stale(prior, snapshot):
    """原建议能否用当前库存原样复现；不能则须重新计算。"""
    entry=next((candidate for candidate in snapshot.rows if candidate.key==prior.entry_id),None)
    if entry is None:
        return True
    if prior.revision is not None and prior.revision!=entry.revision:
        return True
    facts=entry.business_row()
    blocked=set(facts['blocked'])
    kinds={number:kind for number,kind in facts['seats']}
    for show,row,number in prior.physical:
        if show!=facts['show'] or row!=facts['row'] or number in blocked or kinds.get(number)!=prior.kind_of((show,row,number)):
            return True
    return False


def seat_change(prior, option, prior_stale):
    if prior is None:
        return None
    previous=frozenset(prior.physical)
    if option is None:
        kept=frozenset()
        added=frozenset()
        removed=previous
        return SeatChange(tuple(sorted(previous)),(),(),tuple(sorted(previous)),
                          prior.entry_id,prior.revision,None,None,prior_stale)
    current=option.physical
    kept=previous&current
    added=current-previous
    removed=previous-current
    return SeatChange(tuple(sorted(previous)),tuple(sorted(kept)),tuple(sorted(added)),tuple(sorted(removed)),
                      prior.entry_id,prior.revision,option.entry_id,option.revision,prior_stale)


def seat_conflicts(rows):
    buckets={}
    for entry in rows:
        facts=entry.business_row()
        for number,kind in facts['seats']:
            key=(facts['show'],facts['row'],number)
            buckets.setdefault(key,{}).setdefault(kind,set()).add((entry.key,entry.revision))
    conflicts=[]
    for seat,lookup in sorted(buckets.items()):
        entries=sorted({record for records in lookup.values() for record in records})
        if len(entries)>1:
            conflicts.append({'seat':seat_receipt(seat),'entries':[{'id':entry,'revision':revision} for entry,revision in entries]})
    return tuple(conflicts)


def check_disjoint(decisions):
    claimed={}
    for decision in decisions:
        if decision.option is None:
            continue
        for seat in decision.option.physical:
            if seat in claimed:
                raise ValueError(f'同一场次重复占座 {seat}')
            claimed[seat]=decision.group.group_id


def plan_identity(request, snapshot, decisions):
    identity={'as_of':request.as_of.isoformat(),'snapshot':snapshot.stamp,
              'groups':[{'id':group.group_id,'criteria':group.criteria()} for group in request.groups],
              'previous':[{'group':hold.group_id,'entry':hold.entry_id,'revision':hold.revision,
                           'seats':[list(seat) for seat in sorted(hold.physical)]} for hold in request.previous],
              'plan':[{'group':decision.group.group_id,
                       'allocation':None if decision.option is None else
                       [decision.option.entry_id,decision.option.revision,decision.option.row,
                        list(decision.option.numbers)]} for decision in decisions]}
    blob=json.dumps(identity,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return hashlib.sha256(blob).hexdigest()[:16]
