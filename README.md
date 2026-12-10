# fishpond-water-alert
## Data pipeline
```mermaid
flowchart LR
    A[CSV files and forms] --> B[Acquire]
    B --> C[Validate]
    C --> D[Clean]
    D --> E[Process: alerts]
    E --> F[Store]
    F --> G[Serve: summary]
    C -. rejected rows .-> H[Run log]
    D -. duplicates .-> H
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

Based on FAO warm-water fish ranges, with a stricter oxygen minimum:
https://www.fao.org/fi/static-media/MeetingDocuments/TiLV/dec2018/p5.pdf

## External API
Open-Meteo (https://open-meteo.com) gives today's maximum temperature and rain.
No key is needed. Calls time out after 5 seconds and are cached for 30 minutes.

## Testing
`python -m unittest discover -s tests -v`

## AI usage disclosure
Claude (Anthropic) helped plan the tasks and write the pipeline,
weather service, tests and documentation. We ran and tested the code.