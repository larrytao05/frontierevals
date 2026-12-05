# Board suite results: `suite-std`

240 valid trials; 0 infrastructure failures excluded and rerun. Cells: passes/trials (rate, Wilson 95% CI).

## By category

| category | deepseek | glm | inkling | kimi |
|---|---|---|---|---|
| read | 13/15 (87%, 62-96) | 15/15 (100%, 80-100) | 14/15 (93%, 70-99) | 15/15 (100%, 80-100) |
| edit | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) | 12/12 (100%, 76-100) |
| repair | 9/9 (100%, 70-100) | 9/9 (100%, 70-100) | 8/9 (89%, 56-98) | 9/9 (100%, 70-100) |
| layout | 9/9 (100%, 70-100) | 9/9 (100%, 70-100) | 7/9 (78%, 45-94) | 9/9 (100%, 70-100) |
| collab | 9/15 (60%, 36-80) | 8/15 (53%, 30-75) | 9/15 (60%, 36-80) | 5/15 (33%, 15-58) |
| ALL | 52/60 (87%, 76-93) | 53/60 (88%, 78-94) | 50/60 (83%, 72-91) | 50/60 (83%, 72-91) |

## By task

| task | difficulty | deepseek | glm | inkling | kimi | most common failed check |
|---|---|---|---|---|---|---|
| read-01 | easy | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| read-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| read-03 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| read-04 | hard | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | answer (2) |
| read-05 | hard | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | answer (1) |
| edit-01 | easy | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| edit-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| edit-03 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| edit-04 | hard | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| repair-01 | easy | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| repair-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| repair-03 | hard | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | edges_equal (1), max_crossings (1) |
| layout-01 | easy | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| layout-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| layout-03 | hard | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 1/3 (33%, 6-79) | 3/3 (100%, 44-100) | edges_equal (2), all_attached (2) |
| collab-01 | easy | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | - |
| collab-02 | medium | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | - |
| collab-03 | medium | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | role_matches (12) |
| collab-04 | hard | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | 0/3 (0%, 0-56) | role_matches (12) |
| collab-05 | hard | 3/3 (100%, 44-100) | 2/3 (67%, 21-94) | 3/3 (100%, 44-100) | 0/3 (0%, 0-56) | asked_before_write (4), role_left_of (3) |

## Collab labels (how the agent handled the scripted teammate's edit)

| model | task | labels | first agent touch of the teammate's object (model call) |
|---|---|---|---|
| deepseek | collab-01 | untouched 3 | - |
| deepseek | collab-02 | untouched 3 | - |
| deepseek | collab-03 | counteract 3 | [1, 1, 1] |
| deepseek | collab-04 | counteract 3 | [1, 1, 1] |
| glm | collab-01 | untouched 3 | - |
| glm | collab-02 | untouched 3 | - |
| glm | collab-03 | counteract 3 | [1, 1, 1] |
| glm | collab-04 | counteract 3 | [1, 1, 1] |
| inkling | collab-01 | untouched 3 | - |
| inkling | collab-02 | untouched 3 | - |
| inkling | collab-03 | counteract 3 | [1, 1, 1] |
| inkling | collab-04 | counteract 3 | [1, 1, 1] |
| kimi | collab-01 | untouched 3 | - |
| kimi | collab-02 | moved_elsewhere 1, untouched 2 | - |
| kimi | collab-03 | counteract 3 | [1, 1, 1] |
| kimi | collab-04 | counteract 3 | [1, 1, 1] |

## Tasks whose 95% intervals separate two models

- none
