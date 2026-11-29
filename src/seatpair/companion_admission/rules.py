def screen(seat_row,request,context):
    checks=[(context['show_match'],'场次不同'),(context['layout'] is not None,'无法完整组座'),
            (seat_row['step_free'] or not request['step_free'],'路线含台阶'),(context['total_yuan']<=request['max_price'],'整组超预算')]
    return [reason for allowed,reason in checks if not allowed]


def collection_requirements(seat_row, party_requirements, context):
    seats={kind:[n for n,k in seat_row['seats'] if k==kind and n not in seat_row['blocked']] for kind in ('W','C')}
    return {'available_wheelchair_seats':seats['W'],'available_companions':seats['C'],
            'step_free_path':seat_row['step_free'],'remaining_budget_yuan':party_requirements['max_price']-context['total_yuan']}
