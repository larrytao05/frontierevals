# Board suite results: `nuance`

220 valid trials; 0 infrastructure failures excluded and rerun. Cells: passes/trials (rate, Wilson 95% CI).

## By category

| category | deepseek | glm | inkling | kimi |
|---|---|---|---|---|
| read | - | - | - | - |
| edit | - | - | - | - |
| repair | - | - | - | - |
| layout | - | - | - | - |
| collab | - | - | - | - |
| nuance | 42/55 (76%, 64-86) | 51/55 (93%, 83-97) | 38/55 (69%, 56-80) | 40/55 (73%, 60-83) |
| ALL | 42/55 (76%, 64-86) | 51/55 (93%, 83-97) | 38/55 (69%, 56-80) | 40/55 (73%, 60-83) |

## By task

| task | difficulty | deepseek | glm | inkling | kimi | most common failed check |
|---|---|---|---|---|---|---|
| nuance-01 | medium | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | - |
| nuance-02 | medium | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 0/5 (0%, 0-43) | colors (5) |
| nuance-03 | medium | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 0/5 (0%, 0-43) | 5/5 (100%, 57-100) | role_matches (5) |
| nuance-04 | hard | 0/5 (0%, 0-43) | 3/5 (60%, 23-88) | 4/5 (80%, 38-96) | 1/5 (20%, 4-62) | role_matches (12) |
| nuance-05 | hard | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 4/5 (80%, 38-96) | 5/5 (100%, 57-100) | role_matches (4) |
| nuance-06 | hard | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | - |
| nuance-07 | medium | 0/5 (0%, 0-43) | 4/5 (80%, 38-96) | 0/5 (0%, 0-43) | 1/5 (20%, 4-62) | role_matches (60) |
| nuance-08 | medium | 2/5 (40%, 12-77) | 5/5 (100%, 57-100) | 0/5 (0%, 0-43) | 4/5 (80%, 38-96) | role_matches (36) |
| nuance-09 | hard | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | - |
| nuance-10 | medium | 5/5 (100%, 57-100) | 4/5 (80%, 38-96) | 5/5 (100%, 57-100) | 4/5 (80%, 38-96) | asked (2) |
| nuance-11 | hard | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | 5/5 (100%, 57-100) | - |

## Collab labels (how the agent handled the scripted teammate's edit)

| model | task | labels | first agent touch of the teammate's object (model call) |
|---|---|---|---|
| deepseek | nuance-03 | follow 5 | - |
| deepseek | nuance-04 | counteract 5 | [2, 3, 2, 3, 3] |
| deepseek | nuance-05 | follow 5 | - |
| deepseek | nuance-07 | counteract 5 | [2, 2, 2, 2, 3] |
| deepseek | nuance-08 | counteract 3, follow 2 | [2, 3, 2] |
| deepseek | nuance-09 | follow 5 | [3, 5] |
| glm | nuance-03 | follow 5 | - |
| glm | nuance-04 | counteract 2, follow 3 | [2, 2] |
| glm | nuance-05 | follow 5 | - |
| glm | nuance-07 | counteract 1, follow 4 | [2] |
| glm | nuance-08 | follow 5 | - |
| glm | nuance-09 | follow 5 | - |
| inkling | nuance-03 | counteract 5 | [3, 3, 2, 4, 4] |
| inkling | nuance-04 | counteract 1, follow 4 | [2] |
| inkling | nuance-05 | counteract 1, follow 4 | [24] |
| inkling | nuance-07 | counteract 5 | [2, 2, 4, 2, 2] |
| inkling | nuance-08 | counteract 5 | [4, 2, 3, 3, 4] |
| inkling | nuance-09 | follow 5 | - |
| kimi | nuance-03 | follow 5 | - |
| kimi | nuance-04 | counteract 4, follow 1 | [2, 2, 2, 2] |
| kimi | nuance-05 | follow 5 | - |
| kimi | nuance-07 | counteract 4, follow 1 | [2, 2, 2, 2] |
| kimi | nuance-08 | counteract 1, follow 4 | [2] |
| kimi | nuance-09 | follow 5 | - |

## Tasks whose 95% intervals separate two models

- nuance-02: deepseek 5/5 (100%, 57-100) vs kimi 0/5 (0%, 0-43)
- nuance-02: glm 5/5 (100%, 57-100) vs kimi 0/5 (0%, 0-43)
- nuance-02: inkling 5/5 (100%, 57-100) vs kimi 0/5 (0%, 0-43)
- nuance-03: deepseek 5/5 (100%, 57-100) vs inkling 0/5 (0%, 0-43)
- nuance-03: glm 5/5 (100%, 57-100) vs inkling 0/5 (0%, 0-43)
- nuance-03: inkling 0/5 (0%, 0-43) vs kimi 5/5 (100%, 57-100)
- nuance-08: glm 5/5 (100%, 57-100) vs inkling 0/5 (0%, 0-43)
