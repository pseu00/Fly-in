*This project has been created as part of the 42 curriculum by enucci.*

# Fly-in

## Description

Fly-in reads a map describing a network of **zones** linked by **connections**,
then moves `N` drones from the start zone to the end zone in the **fewest
possible simulation turns**, without ever breaking a capacity rule:

- a zone holds at most `max_drones` drones (default 1; start and end are unlimited);
- a connection is traversed by at most `max_link_capacity` drones per turn (default 1);
- entering a `restricted` zone takes 2 turns (the drone spends one turn on the
  connection and **must** land on the next one), `priority` zones cost 1 turn
  and are preferred, `blocked` zones can never be entered.

The program prints one line per turn in the official format
(`D1-roof1 D2-corridorA ...`), colours it in the terminal and can also show an
animated **pygame** window.

The whole project is object-oriented, typed (`mypy --strict` passes), follows
`flake8`, and uses no graph library: Dijkstra and A* are written by hand.

## Instructions

Requirements: Python 3.10+.

```bash
python3 -m venv venv && source venv/bin/activate   # optional
make install                                       # flake8, mypy, pygame
make run                                           # default map
make run MAP=maps/hard/02_capacity_hell.txt        # any map
make gui MAP=maps/example.txt                      # terminal output + window
make bench                                         # all reference maps vs targets
make lint                                          # flake8 + mypy (subject flags)
make lint-strict                                   # flake8 + mypy --strict
make debug                                         # run under pdb
make clean
```

Direct usage:

```
python3 fly_in.py <map> [--gui] [--no-color] [-v|--verbose] [--no-stats]
```

| Option        | Effect                                                          |
|---------------|-----------------------------------------------------------------|
| `--gui`       | opens the pygame window after printing the simulation           |
| `--no-color`  | plain output (colours are also disabled automatically when piped) |
| `-v`          | adds a header per turn and the occupancy of every busy zone     |
| `--no-stats`  | hides the final statistics                                      |

Every error (missing file, invalid map, unreachable end) is reported on
`stderr` as `Error: ...` with exit code 1 and no traceback. Parsing errors
always give the line and the cause, e.g.
`Error: invalid map: line 4: unknown zone type 'dangerous'`.

### Project layout

| File            | Content                                                             |
|-----------------|---------------------------------------------------------------------|
| `fly_in.py`     | entry point (`Applicazione`): arguments, pipeline, error handling   |
| `parser.py`     | `ParserMappa` and `ErroreParsing`                                   |
| `models.py`     | `TipoZona` (enum), `Zona`, `Connessione`, `Grafo`, `Mossa`, `Drone` |
| `pathfinder.py` | `CercaPercorsi`: reverse Dijkstra, cached distances to the end      |
| `scheduler.py`  | `TabellaPrenotazioni`, `Pianificatore` (space-time A*), `Ottimizzatore` |
| `simulation.py` | `Simulazione`: replays the plans turn by turn and validates every rule |
| `display.py`    | `VisualizzatoreTerminale`: ANSI coloured output and statistics      |
| `gui.py`        | `InterfacciaGrafica`: pygame animation                              |
| `bench.py`      | `Benchmark`: runs the reference maps and compares with the targets  |
| `maps/`         | reference maps, `custom/` edge cases, `invalid/` parser error cases |

Identifiers in the code are in Italian (`zona`, `connessione`, `turno`,
`drone`, ...); the output and the error messages are in English.

## Algorithm

The approach is **prioritized planning** (also called *cooperative A\**),
built from three bricks.

### 1. Reverse Dijkstra (`CercaPercorsi`)

Dijkstra is run **once, starting from the end zone**, walking edges backwards.
The cost of the step `v → u` is the entry cost of `u` (1, or 2 for
restricted), blocked zones are skipped. The result `dist[zone]` is the minimum
number of turns from each zone to the end when the network is empty. Distances
are tuples `(turns, -priority_zones)`: Python compares tuples element by
element, so at equal turns the path crossing more priority zones wins.
Zones with no entry in `dist` cannot reach the end (dead ends are ignored for
free). The table is cached and reused by every drone.

### 2. Reservation table (`TabellaPrenotazioni`)

Two dictionaries count what is already used at every turn:

```
uso_zone[(zone, turn)]              -> drones in the zone at the end of the turn
uso_connessioni[(connection, turn)] -> drones using the connection in that turn
```

The connection key does not depend on the direction, so two drones can never
swap places on a capacity-1 link.

### 3. Space-time A* (`Pianificatore`)

Drones are planned one at a time. A search state is `(zone, turn)` and the
possible actions from a state are:

- **wait**: `(zone, t+1)` if the zone still has room at `t+1` (always true in start);
- **move** to a normal/priority neighbour `v`: `(v, t+1)` if the connection has
  room at `t+1` and `v` has room at `t+1`;
- **fly** to a restricted neighbour `v`: `(v, t+2)` if the connection has room at
  `t+1` **and** `t+2`, and `v` has room at `t+2` — the place is booked at take-off,
  so the drone never has to wait on the connection.

States are ordered by `t + dist[zone]` (admissible heuristic), so the first
time the end is popped we have the **earliest possible arrival** for that drone
given the drones already planned. Ties are broken by (a) fewer turns spent
waiting *inside* the network, (b) more priority zones, (c) deeper states.
The found path is then booked in the table and the next drone is planned.

Why this answers the subject:

- **distribution over several paths**: when the short path is full, the next
  drone automatically takes the longer one if it arrives sooner;
- **strategic waiting**: waiting is just another action;
- **no conflicts / deadlocks**: every drone respects all previous bookings,
  drones never move against each other on the same link, and a later drone can
  always wait in the (unlimited) start until the network is free;
- **termination**: the search is bounded by
  `last_arrival_so_far + dist[start]`, a horizon that always contains a solution.

`Ottimizzatore` runs the planner with two strategies (with and without the
"don't wait inside the network" tie-break) and keeps the plan with the fewest
turns, then the smallest sum of arrival turns. On some maps the penalty saves
several turns (e.g. 78 → 66 on `maps/custom/many_drones.txt`).

Finally `Simulazione` **does not trust the planner**: it replays every turn,
checks adjacency, blocked zones, flight duration, zone and link capacities, and
raises an error at the first violation.

### Complexity, caching and memory

| Question                      | Answer                                                         |
|-------------------------------|----------------------------------------------------------------|
| Distance table                | Dijkstra `O((V + E) log V)`, computed once and cached          |
| One drone                     | A* over at most `V × T` states: `O((V + E) · T · log(V · T))`  |
| Whole fleet                   | `O(D · (V + E) · T · log(V · T))`, linear in the number of drones `D` |
| Memory                        | the reservation table: about `D × T` entries                   |

100 drones on a 36-zone grid are planned in about half a second.

## Visual representation

**Terminal** (default): each line keeps exactly the official format; zone names
are printed in the colour given in the map (256-colour ANSI codes, unknown
colours are printed plain), drone IDs in bold and drones in flight towards a
restricted zone in italics. With `-v` each turn gets a header and a status line
such as `corridorA [2/2]  tunnelB [1/1]  in flight: D3  delivered 2/5`, which
shows at a glance where queues form. Final statistics: total turns, average
arrival turn, total moves, average drones moved per turn, total path cost.

**pygame window** (`--gui`): zones are drawn at their map coordinates with their
colour; the border shows the type (green = priority, red = restricted, yellow =
zone full in the current turn) and blocked zones are crossed out. Each zone
shows its occupancy `n/max_drones`; link thickness and `xN` labels show link
capacity. Drones are numbered discs that move smoothly between turns, sit in
the middle of a connection while flying to a restricted zone, and share space
in a ring when several are in the same zone. The side panel lists the moves of
the current turn, delivered drones and statistics. Hovering a zone shows its
details.

Controls: `SPACE` play/pause, `←/→` previous/next turn, `↑/↓` speed,
`R` restart, `ESC`/`Q` quit.

The window makes the strategy visible: you can watch drones split between the
fast and slow branches, wait in the start instead of clogging corridors, and
see which zone is the bottleneck (yellow border).

## Example

Input (`maps/example.txt`, the subject example):

```
nb_drones: 5
start_hub: hub 0 0 [color=green]
end_hub: goal 10 10 [color=yellow]
hub: roof1 3 4 [zone=restricted color=red]
hub: roof2 6 2 [zone=normal color=blue]
hub: corridorA 4 3 [zone=priority color=green max_drones=2]
hub: tunnelB 7 4 [zone=normal color=red]
hub: obstacleX 5 5 [zone=blocked color=gray]
connection: hub-roof1
connection: hub-corridorA
connection: roof1-roof2
connection: roof2-goal
connection: corridorA-tunnelB [max_link_capacity=2]
connection: tunnelB-goal
```

Output (`python3 fly_in.py maps/example.txt --no-stats`):

```
D1-corridorA D3-hub-roof1
D1-tunnelB D2-corridorA D3-roof1
D1-goal D2-tunnelB D3-roof2 D4-corridorA
D2-goal D3-goal D4-tunnelB D5-corridorA
D4-goal D5-tunnelB
D5-goal
```

A drone flying towards a restricted zone is written with the name of the
connection **in the direction of travel**, `<origin>-<destination>`
(`D3-hub-roof1`), and on the next turn with the destination zone (`D3-roof1`).
6 turns is optimal here: `tunnelB` lets one drone per turn through (arrivals
3, 4, 5, 6) and the restricted branch keeps the `hub-roof1` link busy two turns
per drone (arrivals 4, 6).

### Benchmarks

`make bench` output on the maps in `maps/`:

| Map                         | Drones | Turns | Target |
|-----------------------------|-------:|------:|-------:|
| easy / linear path          | 2      | 4     | ≤ 6    |
| easy / simple fork          | 4      | 4     | ≤ 8    |
| easy / basic capacity       | 4      | 5     | ≤ 6    |
| medium / dead end trap      | 5      | 7     | ≤ 12   |
| medium / circular loop      | 6      | 7     | ≤ 15   |
| medium / priority puzzle    | 5      | 6     | ≤ 12   |
| hard / maze nightmare       | 8      | 10    | ≤ 30   |
| hard / capacity hell        | 12     | 11    | ≤ 35   |
| hard / ultimate challenge   | 15     | 15    | ≤ 45   |
| challenger / impossible dream | 25   | 33    | 45     |

Note: these maps were written for this repository following the names and
figures of the subject; replace them with the official map files to get the
official figures.

## Resources

- Dijkstra's algorithm — https://en.wikipedia.org/wiki/Dijkstra%27s_algorithm
- A* search — https://en.wikipedia.org/wiki/A*_search_algorithm
- D. Silver, *Cooperative Pathfinding* (AIIDE 2005) — the space-time reservation table idea
- Multi-agent path finding overview — https://en.wikipedia.org/wiki/Multi-agent_pathfinding
- Python `heapq` — https://docs.python.org/3/library/heapq.html
- pygame documentation — https://www.pygame.org/docs/
- ANSI escape codes — https://en.wikipedia.org/wiki/ANSI_escape_code
- mypy — https://mypy.readthedocs.io/ ; flake8 — https://flake8.pycqa.org/

### Use of AI

An AI assistant (Claude) was used to generate the first version of the code,
the test maps (including the `maps/invalid/` error cases) and this README,
starting from the subject and a study guide. The author then reviewed and
tested every part and is able to explain it.
