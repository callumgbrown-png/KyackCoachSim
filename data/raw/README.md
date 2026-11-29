# Raw lab test data

836 incremental step tests (835 per-test files plus `Data_Summary.xlsx`), supplied by the repo
owner and stored unchanged as uploaded (`data_v2.zip`).

- `Data_Summary.xlsx`: one row per test (file, sport, event, gender, DOB, test date, LT load,
  VO2max, HRmax, height, weight). Some gender values have a trailing space ("F ").
- `A<n>.xlsx`: Sheet1 demographics, body composition and bloods; Sheet2 steps (power, HR,
  VO2, blood lactate, stroke rate/cadence; first row is the 0 W baseline); Sheet3 derived values
  (VO2max, HRmax, load and HR at lactate threshold and at 2 mmol, values at 160 bpm).
- Sports: kayak (men only, 59 tests from 28 athletes), rowing, cycling, running. Tests 2001-2013.

Analysis and the parameters taken from it: `docs/research/athlete-data.md` and `data/athlete_norms.json`.
