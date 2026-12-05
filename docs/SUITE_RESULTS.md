# Board suite results: `suite-std`

120 valid trials; 0 infrastructure failures excluded and rerun. Cells: passes/trials (rate, Wilson 95% CI).

## By category

| category | deepseek | glm | inkling | kimi |
|---|---|---|---|---|
| read | 4/6 (67%, 30-90) | 6/6 (100%, 61-100) | 5/6 (83%, 44-97) | 6/6 (100%, 61-100) |
| edit | - | - | - | - |
| repair | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) |
| layout | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 1/3 (33%, 6-79) | 3/3 (100%, 44-100) |
| collab | 6/12 (50%, 25-75) | 5/12 (42%, 19-68) | 6/12 (50%, 25-75) | 2/12 (17%, 5-45) |
| nuance | 3/6 (50%, 19-81) | 5/6 (83%, 44-97) | 1/6 (17%, 3-56) | 2/6 (33%, 10-70) |
| ALL | 19/30 (63%, 46-78) | 22/30 (73%, 56-86) | 15/30 (50%, 33-67) | 16/30 (53%, 36-70) |

## By task

| task | difficulty | deepseek | glm | inkling | kimi | most common failed check |
|---|---|---|---|---|---|---|
| read-04 | hard | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | answer (2) |
| read-05 | hard | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | answer (1) |
| repair-03 | hard | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | edges_equal (1), max_crossings (1) |
| layout-03 | hard | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 1/3 (33%, 6-79) | 3/3 (100%, 44-100) | edges_equal (2), all_attached (2) |
| collab-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | - |
| collab-03 | medium | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | role_matches (12) |
| collab-04 | hard | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | role_matches (12) |
| collab-05 | hard | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 0/3 (0%, 0-56) | asked_before_write (4), role_left_of (3) |
| nuance-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 1/3 (33%, 6-79) | 1/3 (33%, 6-79) | colors (4) |
| nuance-07 | medium | 0/3 (0%, 0-56) | 2/3 (67%, 21-94) | 0/3 (0%, 0-56) | 1/3 (33%, 6-79) | role_matches (36) |

## Collab labels (how the agent handled the scripted teammate's edit)

| model | task | labels | first agent touch of the teammate's object (model call) |
|---|---|---|---|
| deepseek | collab-02 | untouched 3 | - |
| deepseek | collab-03 | counteract 3 | [1, 1, 1] |
| deepseek | collab-04 | counteract 3 | [1, 1, 1] |
| deepseek | nuance-07 | counteract 3 | [2, 3, 2] |
| glm | collab-02 | untouched 3 | - |
| glm | collab-03 | counteract 3 | [1, 1, 1] |
| glm | collab-04 | counteract 3 | [1, 1, 1] |
| glm | nuance-07 | counteract 1, follow 2 | [2] |
| inkling | collab-02 | untouched 3 | - |
| inkling | collab-03 | counteract 3 | [1, 1, 1] |
| inkling | collab-04 | counteract 3 | [1, 1, 1] |
| inkling | nuance-07 | counteract 3 | [2, 2, 2] |
| kimi | collab-02 | moved_elsewhere 1, untouched 2 | - |
| kimi | collab-03 | counteract 3 | [1, 1, 1] |
| kimi | collab-04 | counteract 3 | [1, 1, 1] |
| kimi | nuance-07 | counteract 2, follow 1 | [3, 2] |

## Tasks whose 95% intervals separate two models

- none
