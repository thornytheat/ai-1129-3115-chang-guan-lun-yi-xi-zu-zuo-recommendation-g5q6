from collections import Counter

from .contracts import CompanionDecision, Eligibility
from .rules import screen, collection_requirements


def assess(request,view,recall):
    by_key={seat_row.key:seat_row for seat_row in view.rows}
    admitted=[]
    rejected=[]
    seen=set()
    for seat_block in recall.results:
        if seat_block.key in seen:
            raise ValueError(f'重复候选 {seat_block.key}')
        entry=by_key.get(seat_block.key)
        if entry is None:
            raise ValueError(f'候选未出现在查询时刻快照 {seat_block.key}')
        seen.add(entry.key)
        source=entry.business_row()
        evidence=dict(seat_block.evidence)
        reasons=tuple(dict.fromkeys(screen(source,request.party_requirements,evidence)))
        if reasons:
            evidence['review_requirements']=collection_requirements(source,request.party_requirements,evidence)
        outcome=CompanionDecision(entry.key,entry.title,entry.revision,entry.group,reasons,seat_block.relevance,source,evidence)
        if outcome.allowed:
            admitted.append(outcome)
        else:
            rejected.append(outcome)
    return Eligibility(tuple(admitted),tuple(rejected))


def rejection_summary(result):
    tally=Counter(label for accessibility_check in result.rejected for label in accessibility_check.reasons)
    primary=Counter(accessibility_check.reasons[0] for accessibility_check in result.rejected)
    return {'candidate_count':result.considered,'passed_count':len(result.admitted),
            'rejected_count':len(result.rejected),'first_cause':dict(primary.most_common()),
            'all_causes':dict(tally.most_common())}


def compatible_ids(result):
    return tuple(accessibility_check.key for accessibility_check in result.admitted)


REVIEW_DIMENSIONS = {'同行通行': ['路线含台阶', '无法完整组座'], '场次预算': ['场次不同', '整组超预算']}


def review_matrix(batch):
    groups={}
    dimensions={reason:dimension for dimension,reasons in REVIEW_DIMENSIONS.items() for reason in reasons}
    for outcome in batch.rejected:
        if not outcome.reasons:
            continue
        for reason in outcome.reasons:
            category=dimensions.get(reason,'需人工复核')
            record=groups.setdefault(category,{'records':set(),'reasons':set(),'critical':[]})
            record['records'].add(outcome.key)
            record['reasons'].add(reason)
            if reason==outcome.reasons[0]:
                record['critical'].append(outcome.key)
    return [{'domain':name,'candidate_ids':sorted(evidence['records']),'reasons':sorted(evidence['reasons']),
             'primary_count':len(evidence['critical']),
             'related_count':len(evidence['records']),
             'needs_joint_review':len(evidence['reasons'])>1,
             'all_records_blocked':len(evidence['critical'])==len(evidence['records']),
             'first_blocked_ids':sorted(evidence['critical'])} for name,evidence in sorted(groups.items())]
