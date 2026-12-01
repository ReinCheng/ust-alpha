ROLE: data researcher with web search. Build the calendar of US Treasury Quarterly Refunding
Announcements (the policy statement released by Treasury's Office of Debt Management, usually on a
Wednesday at 08:30 ET in early February, May, August and November; the financing estimates come
the Monday before, usually at 15:00 ET) for every quarter from 2009 Q1 to 2026 Q4.

For each quarter give: the date and time (ET) of the Monday "marketable borrowing estimates"
release, the date and time (ET) of the Wednesday refunding policy statement, and the URL of the
Treasury page you actually opened that shows that date (home.treasury.gov press releases or
treasury.gov/resource-center/data-chart-center/quarterly-refunding archives). Flag any quarter where
the schedule was unusual (moved days, combined releases, government shutdowns, a different time)
and quote the source. Never guess a date: if you cannot find a quarter, write NOT FOUND.

DELIVER: a CSV block with columns year,quarter,estimates_date,estimates_time_et,statement_date,
statement_time_et,source_url,note; then the list of URLs opened. Write only the final answer.
