from ..access_request.service import tokenize
from collections import Counter
from itertools import combinations
from math import log1p,sqrt


def lexical(request, records):
    if not request.terms:
        return {}
    documents={record.key:Counter(span.term for span in tokenize(record.index_text+' '+record.title)) for record in records}
    document_frequency=Counter(term for document in documents.values() for term in document)
    count=len(documents)
    idf={term:1+log1p(count/(1+df)) for term,df in document_frequency.items()}
    query=Counter(span.term for span in request.terms)
    vector={term:(1+log1p(tf))*idf.get(term,1) for term,tf in query.items()}
    norm=sqrt(sum(x*x for x in vector.values()))
    scores={}
    for key,terms in documents.items():
        other={term:(1+log1p(tf))*idf[term] for term,tf in terms.items()}
        numer=sum(vector[term]*other[term] for term in sorted(vector.keys()&other.keys()))
        if numer:
            scores[key]=numer/(norm*sqrt(sum(x*x for x in other.values())))
    return scores


def best_group(seats,blocked,wheelchairs,companions,gap):
    wheels=sorted(n for n,kind in seats if kind=='W' and n not in blocked)
    guests=sorted(n for n,kind in seats if kind=='C' and n not in blocked)
    if wheelchairs<1 or wheelchairs>len(wheels) or companions>len(guests):
        return None
    found=[]
    for primary in combinations(wheels,wheelchairs):
        for secondary in combinations(guests,companions):
            if any(min(abs(c-w) for w in primary)>gap for c in secondary):
                continue
            numbers=sorted(primary+secondary)
            holes=numbers[-1]-numbers[0]+1-len(numbers)
            if holes>gap:
                continue
            found.append((holes,numbers[-1]-numbers[0],primary,secondary))
    return min(found,default=None)


def signal(seat_row,request,world):
    layout=best_group(seat_row['seats'],set(seat_row['blocked']),request['wheelchairs'],request['companions'],request['max_gap'])
    relevant=seat_row['show']==request['show']
    return (int(relevant)+1/(1+layout[1]) if layout else int(relevant)), {'show_match':relevant,'layout':layout,'row_label':seat_row['row'],
           'wheelchair_seats':layout[2] if layout else [],'companion_seats':layout[3] if layout else [],'seat_map':seat_row['seats'],
           'blocked_seats':seat_row['blocked'],'total_yuan':seat_row['price']*(request['wheelchairs']+request['companions'])}
