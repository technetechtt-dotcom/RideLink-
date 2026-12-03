"""Compliance and safety rules. Reviews are human attestations, never automated identity checks."""
import datetime
import os

CATEGORIES = ('identity','licence','ownership','insurance','permit','route_permission')
OPTIONAL = ('permit','route_permission')

def strict():
    return os.getenv('APP_ENV') == 'production' or os.getenv('ENFORCE_COMPLIANCE') == '1'

def eligible(c, vehicle, date):
    if not strict():
        return True
    records = {r['category']:r for r in c.execute('SELECT category,decision,expiry FROM compliance_reviews WHERE vehicle=?',(vehicle,))}
    for category in CATEGORIES:
        record = records.get(category)
        if not record or record['expiry'] < date:
            return False
        if record['decision'] != 'approved' and not (category in OPTIONAL and record['decision'] == 'not_applicable'):
            return False
    return True

def blocked(c, a, b):
    if not a or not b:
        return False
    return c.execute('SELECT 1 FROM user_blocks WHERE (blocker=? AND blocked=?) OR (blocker=? AND blocked=?)',(a,b,b,a)).fetchone() is not None
