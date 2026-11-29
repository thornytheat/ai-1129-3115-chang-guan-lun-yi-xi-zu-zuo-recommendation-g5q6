from dataclasses import dataclass
from datetime import datetime
from typing import Any

SeatKey = tuple[str, str, int]


@dataclass(frozen=True, slots=True)
class PartyRequest:
    group_id: str
    show: str
    wheelchairs: int
    companions: int
    step_free: bool
    max_price: int
    max_gap: int

    @property
    def seat_count(self):
        return self.wheelchairs+self.companions

    def criteria(self):
        return {'show': self.show, 'wheelchairs': self.wheelchairs, 'companions': self.companions,
                'step_free': self.step_free, 'max_price': self.max_price, 'max_gap': self.max_gap}


@dataclass(frozen=True, slots=True)
class PriorHold:
    group_id: str
    entry_id: str
    revision: int | None
    seats: tuple[tuple[str, str, int, str], ...]  # (show, row, number, kind)

    @property
    def physical(self):
        return frozenset((show, row, number) for show, row, number, _ in self.seats)

    def kind_of(self, seat: SeatKey):
        return next((kind for show, row, number, kind in self.seats if (show, row, number)==seat), None)


@dataclass(frozen=True, slots=True)
class BatchRequest:
    as_of: datetime
    groups: tuple[PartyRequest, ...]
    previous: tuple[PriorHold, ...]

    def previous_by_id(self):
        return {hold.group_id: hold for hold in self.previous}


@dataclass(frozen=True, slots=True)
class SeatUse:
    entry_id: str
    revision: int
    show: str
    section: str
    row: str
    seat_kinds: tuple[tuple[int, str], ...]
    cost_yuan: int
    holes: int
    span: int
    utility: float

    @property
    def physical(self):
        return frozenset((self.show, self.row, number) for number, _ in self.seat_kinds)

    @property
    def numbers(self):
        return tuple(number for number, _ in self.seat_kinds)

    @property
    def wheelchairs(self):
        return tuple(number for number, kind in self.seat_kinds if kind=='W')

    @property
    def companions(self):
        return tuple(number for number, kind in self.seat_kinds if kind=='C')

    def as_receipt(self):
        return {'entry_id': self.entry_id, 'revision': self.revision, 'show': self.show,
                'section': self.section, 'row': self.row,
                'wheelchair_seats': list(self.wheelchairs), 'companion_seats': list(self.companions),
                'seat_numbers': list(self.numbers),
                'seats': [{'show': self.show, 'row': self.row, 'number': number, 'kind': kind}
                          for number, kind in self.seat_kinds],
                'cost_yuan': self.cost_yuan, 'seat_span': self.span, 'gap_holes': self.holes,
                'score': round(self.utility, 6)}


@dataclass(frozen=True, slots=True)
class SeatChange:
    previous: tuple[SeatKey, ...]
    kept: tuple[SeatKey, ...]
    added: tuple[SeatKey, ...]
    removed: tuple[SeatKey, ...]
    prior_entry_id: str
    prior_revision: int | None
    current_entry_id: str | None
    current_revision: int | None
    prior_stale: bool

    @property
    def changed(self):
        return bool(self.added or self.removed)

    def as_receipt(self):
        return {'changed': self.changed, 'prior_stale': self.prior_stale,
                'prior_entry': {'id': self.prior_entry_id, 'revision': self.prior_revision},
                'current_entry': None if self.current_entry_id is None else
                {'id': self.current_entry_id, 'revision': self.current_revision},
                'previous': [seat_receipt(seat) for seat in self.previous],
                'kept': [seat_receipt(seat) for seat in self.kept],
                'added': [seat_receipt(seat) for seat in self.added],
                'removed': [seat_receipt(seat) for seat in self.removed]}


@dataclass(frozen=True, slots=True)
class GroupDecision:
    group: PartyRequest
    option: SeatUse | None
    reasons: tuple[str, ...]
    diagnosis: dict[str, Any]
    change: SeatChange | None
    waitlist_position: int | None
    available_options: int
    total_options: int

    @property
    def status(self):
        return 'recommended' if self.option is not None else 'waitlisted'

    def as_receipt(self):
        waitlist=None
        if self.option is None:
            waitlist={'position': self.waitlist_position, 'reasons': list(self.reasons),
                      'available_options': self.available_options, 'candidate_options': self.total_options,
                      'evidence': self.diagnosis}
        return {'group_id': self.group.group_id, 'status': self.status,
                'criteria': self.group.criteria(),
                'allocation': self.option.as_receipt() if self.option is not None else None,
                'waitlist': waitlist,
                'change': self.change.as_receipt() if self.change is not None else None}


@dataclass(frozen=True, slots=True)
class AllocationPlan:
    request: BatchRequest
    groups: tuple[GroupDecision, ...]
    conflicts: tuple[dict[str, Any], ...]
    snapshot_stamp: str
    plan_id: str
    occupied: frozenset[SeatKey]

    @property
    def recommended(self):
        return tuple(decision for decision in self.groups if decision.option is not None)

    @property
    def waitlisted(self):
        return tuple(decision for decision in self.groups if decision.option is None)

    def as_receipt(self):
        waitlist=[{'group_id': decision.group.group_id, 'position': decision.waitlist_position,
                   'reasons': list(decision.reasons)} for decision in self.waitlisted]
        status='全部候补' if not self.recommended else ('可确认' if not self.waitlisted else '部分候补')
        return {'plan_id': self.plan_id, 'status': status, 'as_of': self.request.as_of.isoformat(),
                'snapshot_stamp': self.snapshot_stamp,
                'requested': len(self.groups), 'recommended': len(self.recommended),
                'waitlisted': len(self.waitlisted),
                'groups': [decision.as_receipt() for decision in self.groups],
                'waitlist': waitlist,
                'inventory': {'conflicts': list(self.conflicts),
                              'occupied_seats': [seat_receipt(seat) for seat in sorted(self.occupied)]}}


def seat_receipt(seat: SeatKey):
    return {'show': seat[0], 'row': seat[1], 'number': seat[2]}
