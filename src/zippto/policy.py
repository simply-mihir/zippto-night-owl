"""Challenge contract and trial design shared by the analytical modules."""
STORES_PER_CITY, NIGHTS, NIGHT_COST = 4, 56, 2300.0
PAID_FEE, GROSS, PACKAGING = 25, 0.22, 7
PILOT_PAIRS = 14
START = {"Bengaluru": 3, "Mumbai": 3}
TRIAL = {"Hyderabad": 2, "Gurugram": 2}
PLAN = START | TRIAL
