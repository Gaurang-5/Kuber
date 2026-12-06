# Phase 2 algorithms

Graph code is local. SHA-256 and SQLite are the standard library. NetworkX and workflow servers are not imported.

## Graph construction

`TaskGraph.__init__` in `kuber/orchestration/graph.py`.

Input: task ids and dependency lists. Output: `incoming` and `outgoing` maps, or `GraphError`.

Invariants: ids are unique, every dependency names a task, no self-edge, and the DFS finds no gray back-edge. Edges are stored sorted.

Time is O(V + E) plus the cycle scan. Space is O(V + E).

## Kahn topological sort

`TaskGraph.topological_order`.

```text
indegree[v] = number of incoming edges
ready = heap of v with indegree 0
while ready:
    take the smallest id
    append it
    decrement each outgoing neighbor
    push a neighbor when its indegree hits 0
if the order is shorter than V: report the cycle
```

The heap adds O(V log V) on top of the O(V + E) edge scan. Same-level order is alphabetical because ids are the heap keys. Tests cover a diamond (`a`, `b`, `c`, `d`) and a disconnected pair.

## Cycle detection

`TaskGraph.find_cycle` is an iterative DFS. Color 1 means the node is on the current path. A neighbor still colored 1 is a back-edge. The returned list repeats the start, and `_format_cycle` joins it with `→`.

The financial-demo rejection string is `extract → normalize → features → extract`. Construction of that graph raises before `Engine.run` writes a run row or an object.

A recursive DFS overflowed on a valid chain of a few thousand nodes. The iterative version is what the 10,000-node timing uses.

## Invalidation

`descendants` and `descendants_of` are BFS with `deque.popleft`, so the walk is O(V + E) rather than quadratic list pops.

The graph report is conservative: every descendant is potentially affected. At execution, `task_fingerprint` hashes only direct upstream output hashes. An upstream rerun that stores the same bytes leaves the downstream fingerprint unchanged, and `cache.lookup` can hit. The selective fixture did the other case: the FRED summary changed, `report` ran, and `french_branch` stayed `CACHED`.

## Fingerprint

`fingerprint.task_fingerprint`.

Canonical JSON sorts dict keys and keeps list order. The hashed fields are task id, `transformation_id`, parameters, pinned dataset version ids and hashes, direct upstream output hashes, `RUNTIME_ID` (`kuber-phase2-stdlib-1`), and the seed when the task sets one.

Not hashed: timestamps, run ids, scratch paths, or function bytecode. Changing a task's code without changing `transformation_id` does not invalidate the cache. That limit is explicit.

## Cache validation

`cache.lookup`. A hit requires the fingerprint row, the same task and transformation ids, the declared output names, and `ContentStore.verify_stored` on each digest. Missing or corrupt bytes are misses. `Engine.run` then calls the function. If the recomputed bytes hash to a corrupt object, `put_bytes` refuses to replace it and the task fails. Phase 1's no-overwrite rule is unchanged.

## Scheduling

`Engine.run` in `scheduler.py`.

Pins are resolved once via `resolve_pins` before the loop. The test `test_source_version_is_read_once` counts a single `latest_version` call.

```text
for task in topological order:
    if an input pin is missing: BLOCKED
    if a dependency failed or is blocked: BLOCKED
    else if cache hit and not --force: CACHED
    else: call the function, with retries
        on success: put_bytes, verify, then write the cache row and SUCCESS
        on failure: no cache row, no output hashes
```

Dry-run returns after `make_plan` and does not insert a pipeline row. `--force` skips lookup and still writes through `put_bytes`, which deduplicates identical bytes.

Retries: the function may run `retry_limit + 1` times. The recorded `retry_count` is the number of failures before success, or the number of retries after a final failure.

Complexity of one sequential pass is O(V + E) plus the cost of the task functions and hashing their outputs. No parallel speedup is claimed.

## Tests that lock the claims

`tests/orchestration/test_phase2.py`: empty graph, chain, branch, diamond, disconnected tasks, duplicate id, missing dependency, self-cycle, three-node cycle, ancestor and descendant order, dict-versus-list fingerprints, unrelated pins, cache across a new `Engine`, force, dry-run, blocked child, independent success, retry, corrupt object, selective recompute, and a single pin read.
