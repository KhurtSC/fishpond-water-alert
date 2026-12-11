# fishpond-water-alert
## Data pipeline
```mermaid
flowchart LR
    A[CSV files] --> B[Acquire]
    B --> C[Validate]
    C --> D[Clean]
    D --> E[Process: alerts]
    L[(Limits)] --> E
    E --> F[Store]
    F --> G[Serve: summary]
    F --> DB[(Database)]
    C -. rejected rows .-> H[Run log]
    D -. duplicates .-> H
    H --> P[Pipeline page]
    DB --> W[Dashboard]
    O[Open-Meteo API] --> S[Weather service: kept for 30 minutes]
    S --> W
```
Acquire → Validate → Clean → Process → Store → Serve.
Run it with `python -m pipeline.run`. See [docs/pipeline.md](docs/pipeline.md).


## Alert limits
| Value | Alert when |
|---|---|
| pH | below 6.5 or above 8.5 |
| Dissolved oxygen | below 4 mg/L |
| Temperature | below 22 or above 32 °C |
| Salinity | above 25 ppt |

A value exactly on a limit is normal. Operators can change the limits on the Limits page.

The pH, temperature and salinity limits are the warm-water fish ranges in the FAO document [1]. The table compares them with a source for each fish in our sample ponds:

| | Our limit | FAO, warm-water fish [1] | Tilapia | Milkfish | Catfish [5] |
|---|---|---|---|---|---|
| pH | 6.5 to 8.5 | 6.5 to 8.5 | best at 6 to 9 [2] | 7.5 to 8.3 [4] | 6 to 9 |
| Dissolved oxygen (mg/L) | at least 4 | at least 3 | above 3 for growth [3] | 4 to 8 [4], 5 recommended [3] | at least 3 |
| Temperature (°C) | 22 to 32 | 22 to 32 | 22 to 29 [3], grows best near 29 to 31 [2] | 26 to 32 [4] | best at 26 to 28 |
| Salinity (ppt) | up to 25 | 0 to 25 | grows well up to 15 [2] | 20 to 32 [4] | 10, tolerates 15 to 16 |

**Why the oxygen minimum is 4 mg/L:** milkfish needs the most oxygen of our three fish, and the SEAFDEC range for it starts at 4. FAO allows 3, so our alert comes earlier and leaves time to act. It is the point to act, not the ideal: the Philippine draft standard recommends 5 for milkfish.

**Known limitation:** all ponds share one set of limits. Milkfish live in saltier water than tilapia and catfish, so 25 ppt is too high for a farm with only tilapia or catfish. An operator of such a farm should lower it to about 15.

Sources:
1. FAO, Tilapia Lake Virus meeting document, Table 2, December 2018: https://www.fao.org/fi/static-media/MeetingDocuments/TiLV/dec2018/p5.pdf
2. Southern Regional Aquaculture Center, Tilapia: Life History and Biology, Publication 283: https://www.srac.msstate.edu/pdfs/Fact%20Sheets/283%20Tilapia-%20Life%20History%20and%20Biology.pdf
3. Philippine Bureau of Agriculture and Fisheries Standards, Good Aquaculture Practices for Milkfish and Tilapia, working draft, Tables b.1 and b.2: https://bafs.da.gov.ph/wp-content/uploads/2025/04/Working-draft_GAqP_Milkfish-and-Tilapia_for-Final-SC.pdf
4. SEAFDEC Aquaculture Department, Farming Milkfish, values for cage culture: https://www.seafdec.org.ph/milkfish/
5. FAO, African catfish, Table 3.II, guideline for hatcheries: https://www.fao.org/4/AC182E/AC182E03.htm

## External API
Open-Meteo (https://open-meteo.com) gives today's maximum temperature and rain.
No key is needed. `get_weather()` in `services/weather.py` runs on the server.
Calls time out after 5 seconds, and a good answer is kept for 30 minutes.
If the call fails, is refused for too many requests (429) or has missing data,
the Dashboard shows "Weather is unavailable right now." and keeps working.

## Course topics: pipeline and weather
| Topic | File | Where |
|---|---|---|
| Recursion | `pipeline/acquire.py` | `find_csv_files()` calls itself for each subfolder |
| File reading | `pipeline/acquire.py` | `read_csv()` |
| File writing | `pipeline/store.py`, `pipeline/serve.py` | `StoreStage.run()`, `ServeStage.run()` |
| `continue` | `pipeline/acquire.py` | `read_csv()` skips blank rows |
| `break` | `pipeline/run.py` | `run_pipeline()` stops after a failed stage |
| Sets | `pipeline/clean.py` | `seen` in `CleanStage.run()` |
| Tuples | `pipeline/process.py` | `DEFAULT_LIMITS` |
| Dictionaries | `pipeline/validate.py` | `POSSIBLE_RANGES`, `validate_reading()` |
| Custom exceptions | `pipeline/exceptions.py` | `InvalidReadingError`, `CsvFileError` |
| `try`, `except`, `else` | `pipeline/validate.py` | `ValidateStage.run()` |
| Inheritance | `pipeline/base.py` | Every stage extends `PipelineStage` |
| Polymorphism | `pipeline/run.py` | `run_pipeline()` calls `run()` on every stage, and each does its own work |
| External API and caching | `services/weather.py` | `get_weather()` |

## Testing
`python -m unittest discover -s tests -v`

## AI usage disclosure
Claude (Anthropic) helped plan the tasks and write the pipeline,
weather service, tests and documentation. We ran and tested the code.
