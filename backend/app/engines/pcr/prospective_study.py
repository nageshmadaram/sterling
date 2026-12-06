"""Local prospective registration evidence, never independent unseen-test proof.

The server freezes the plan before the first test date (IST). A later run
requires every retained test observation and its server acquisition receipt
to postdate that registration. Empty test data is explicitly not evidence.
"""
from datetime import date,datetime

VERSION='pcr-prospective-registration-v1'


def test_start_ms(plan,timezone):
    return int(datetime.combine(date.fromisoformat(plan['test_from']),datetime.min.time(),tzinfo=timezone).timestamp()*1000)


def validate_registration(plan,created_ms,timezone):
    required=plan.get('require_prospective_test',False)
    if type(required) is not bool:
        raise ValueError('Prospective registration preference must be explicit true or false')
    if required and created_ms>=test_start_ms(plan,timezone):
        raise ValueError('Register this prospective study before its test date starts in IST')


def evidence(plan,created_ms,observations,*,now_ms,timezone):
    validate_registration(plan,created_ms,timezone)
    required=plan.get('require_prospective_test',False)
    result={'version':VERSION,'required':required,'registered_ms':created_ms,
            'test_start_ms':test_start_ms(plan,timezone),'test_observations':len(observations),
            'receipt_checked_observations':0,'status':'not_required',
            'independent_unseen_test_verified':False,'performance_verified':False}
    if not required:return result
    result['status']='no_test_observations' if not observations else 'registration_and_receipts_checked'
    previous=None
    for _,frame,r in observations:
        if (not isinstance(r,dict) or r.get('version')!=1
                or r.get('origin')!='rest_payload_available_after_reader'
                or r.get('wire_receipt_known') is not False or r.get('oi_event_time_known') is not False):
            raise ValueError('Prospective test requires original server acquisition receipts for every observation')
        stamps=[r.get(k) for k in ('requested_ms','payload_available_ms','ready_ms','persisted_ms')]
        source=frame.get('asof_ms')
        if (any(type(t) is not int or not created_ms<=t<=now_ms for t in stamps)
                or stamps!=sorted(stamps) or type(source) is not int
                or not result['test_start_ms']<=source<=stamps[1]
                or source<created_ms or (previous is not None and stamps[0]<previous)):
            raise ValueError('Prospective test contains backfilled, overlapping or invalid acquisition chronology')
        previous=stamps[2]
        result['receipt_checked_observations']+=1
    return result
