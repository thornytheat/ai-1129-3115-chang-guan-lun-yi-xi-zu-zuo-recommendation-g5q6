from .mapping import materialize


def snapshot(entries,when):
    if not isinstance(entries,(tuple,list)) or len(entries)>5000:
        raise ValueError('台账必须是最多 5000 条的列表')
    current=materialize(entries,when)
    current.assert_unique()
    return current


def snapshot_receipt(state):
    rows=[]
    issues=[]
    for hold_option in state.rows:
        rows.append(dict(id=hold_option.key,title=hold_option.title,revision=hold_option.revision,group=hold_option.group,published_at=hold_option.published.isoformat()))
    for hold_option in state.isolated:
        issues.append(dict(id=hold_option.key,reason=hold_option.reason))
    return dict(records=rows,issues=issues,visible=len(rows),isolated=len(issues),stamp=state.stamp)


def reconcile_snapshots(previous,new):
    union={}
    for side,container in enumerate((previous,new)):
        for seat_row in container.rows:
            union.setdefault(seat_row.key,[None,None])[side]=seat_row
    changes={'added':[],'removed':[],'updated':[],'stable':[]}
    for key,(previous_row,new_row) in sorted(union.items()):
        operation='added' if previous_row is None else 'removed' if new_row is None else 'stable' if previous_row==new_row else 'updated'
        changes[operation].append(key)
    return dict(changes,old_stamp=previous.stamp,new_stamp=new.stamp)
