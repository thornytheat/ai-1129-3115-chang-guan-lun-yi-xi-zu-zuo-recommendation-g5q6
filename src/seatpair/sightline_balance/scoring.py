from math import exp


def utility(seat_row,request,context):
    holes,span,*_=context['layout']
    adjacency=exp(-holes/2)/(1+span/8)
    affordability=1-context['total_yuan']/max(1,request['max_price'])
    return .62*seat_row['sight']+.23*adjacency+.15*affordability, {'view_factor':seat_row['sight'],'seat_span':span,'section':seat_row['section']}


def postprocess(ranked, request):
    blocks=[]
    for auditorium_section in ranked:
        info=auditorium_section.evidence
        blocks.append({'record':auditorium_section.key,'section':info['section'],'row':info['row_label'],
                       'seat_numbers':sorted(info['wheelchair_seats']+info['companion_seats']),'cost_yuan':info['total_yuan']})
    if not blocks:
        return {'proposed_hold':None,'distinct_section_fallback':None,'available_blocks':[]}
    primary=blocks[0]
    different=next((block for block in blocks[1:] if block['section']!=primary['section']),None)
    return {'proposed_hold':primary,'distinct_section_fallback':different,'available_blocks':blocks,
            'seat_conservation':len(primary['seat_numbers'])==request['wheelchairs']+request['companions']}
