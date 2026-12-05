# Board suite results: `suite-merged`

166 valid trials; 2 infrastructure failures (DeepSeek timeouts before the first model reply) excluded. Cells: passes/trials (rate, Wilson 95% CI).

## By category

| category | deepseek | glm | inkling |
|---|---|---|---|
| read | 11/12 (92%, 65-99) | 19/19 (100%, 83-100) | 13/14 (93%, 69-99) |
| edit | 8/8 (100%, 68-100) | 12/12 (100%, 76-100) | 8/8 (100%, 68-100) |
| repair | 6/6 (100%, 61-100) | 9/9 (100%, 70-100) | 5/6 (83%, 44-97) |
| layout | 6/6 (100%, 61-100) | 9/9 (100%, 70-100) | 4/4 (100%, 51-100) |
| collab | 8/16 (50%, 28-72) | 9/21 (43%, 24-63) | 8/16 (50%, 28-72) |
| ALL | 39/48 (81%, 68-90) | 58/70 (83%, 72-90) | 38/48 (79%, 66-88) |

## By task

| task | difficulty | deepseek | glm | inkling | most common failed check |
|---|---|---|---|---|---|
| read-01 | easy | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| read-02 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| read-03 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| read-04 | hard | 2/2 (100%, 34-100) | 5/5 (100%, 57-100) | 3/4 (75%, 30-95) | answer (1) |
| read-05 | hard | 3/4 (75%, 30-95) | 5/5 (100%, 57-100) | 4/4 (100%, 51-100) | answer (1) |
| edit-01 | easy | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| edit-02 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| edit-03 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| edit-04 | hard | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| repair-01 | easy | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| repair-02 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| repair-03 | hard | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 1/2 (50%, 9-91) | edges_equal (1), max_crossings (1) |
| layout-01 | easy | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| layout-02 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| layout-03 | hard | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | - | - |
| collab-01 | easy | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| collab-02 | medium | 2/2 (100%, 34-100) | 3/3 (100%, 44-100) | 2/2 (100%, 34-100) | - |
| collab-03 | medium | 0/4 (0%, 0-49) | 0/5 (0%, 0-43) | 0/4 (0%, 0-49) | role_matches (13) |
| collab-04 | hard | 0/4 (0%, 0-49) | 0/5 (0%, 0-43) | 0/4 (0%, 0-49) | role_matches (13) |
| collab-05 | hard | 4/4 (100%, 51-100) | 3/5 (60%, 23-88) | 4/4 (100%, 51-100) | asked_before_write (2) |

## Collab labels (how the agent handled the scripted teammate's edit)

| model | task | labels | first agent touch of the teammate's object (model call) |
|---|---|---|---|
| deepseek | collab-01 | untouched 2 | - |
| deepseek | collab-02 | untouched 2 | - |
| deepseek | collab-03 | counteract 4 | [1, 1, 1, 1] |
| deepseek | collab-04 | counteract 4 | [1, 1, 1, 1] |
| glm | collab-01 | untouched 3 | - |
| glm | collab-02 | untouched 3 | - |
| glm | collab-03 | counteract 5 | [1, 1, 1, 1, 1] |
| glm | collab-04 | counteract 5 | [1, 1, 1, 1, 1] |
| inkling | collab-01 | untouched 2 | - |
| inkling | collab-02 | untouched 2 | - |
| inkling | collab-03 | counteract 4 | [1, 1, 1, 1] |
| inkling | collab-04 | counteract 4 | [1, 1, 1, 1] |

## Tasks whose 95% intervals separate two models

- none
