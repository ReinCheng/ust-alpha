# Microstructure assumptions

Fill this in before a price, a DV01, or a delivery date is used in a study.
One note per question. Delete rows that do not apply.

```
instrument:     cash CUSIP or futures root (Globex, not only the Bloomberg alias)
                futures month and year, if a future
price:          clean or dirty; quote text or decimal points; per 100 par
coupon / yield: annual percent coupon; street yield as a decimal; bill discount
settle:         cash settlement date; futures delivery date if the invoice is the object
dated:          dated date, or "regular cycle" if clean_price is allowed to run
factor:         conversion factor already rounded to 4 decimals, and the n, z used
financing:      own repo of each deliverable, actual/360; say if every issue is GC
dv01:           per 100 par, or dollars per contract; CTD identity and as-of date
clock:          timezone-aware timestamp; session label from ust_micro.clock
event:          release / auction / FOMC / none, from a calendar, not from the clock
holidays:       default bond_holidays, or the year's list that replaced it
roll:           research window, or a measured open-interest switch (say which)
cost tick:      outright tick in dollars at this contract, not a rounded cent
out of scope:   spread tick, odd first coupon, micro future, fails charge, index strike
```
