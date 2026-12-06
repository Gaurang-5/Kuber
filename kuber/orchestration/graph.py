"""Adjacency lists, Kahn's algorithm, and cycle names. No third-party graph library."""

from __future__ import annotations

import heapq
from collections import deque

from kuber.orchestration.contracts import GraphError, PipelineDefinition, TaskDefinition


class TaskGraph:
    def __init__(self, tasks: tuple[TaskDefinition, ...] | list[TaskDefinition]) -> None:
        ids = [task.task_id for task in tasks]
        duplicates = sorted({task_id for task_id in ids if ids.count(task_id) > 1})
        if duplicates:
            raise GraphError(f"duplicate task id: {', '.join(duplicates)}")
        self.tasks = {task.task_id: task for task in tasks}
        self.nodes = sorted(self.tasks)
        self.incoming: dict[str, list[str]] = {task_id: [] for task_id in self.nodes}
        self.outgoing: dict[str, list[str]] = {task_id: [] for task_id in self.nodes}
        for task in tasks:
            for dependency in task.dependencies:
                if dependency == task.task_id:
                    raise GraphError(self._format_cycle([task.task_id, task.task_id]))
                if dependency not in self.tasks:
                    raise GraphError(f"missing dependency {dependency} for task {task.task_id}")
                self.incoming[task.task_id].append(dependency)
                self.outgoing[dependency].append(task.task_id)
        for task_id in self.nodes:
            self.incoming[task_id] = sorted(self.incoming[task_id])
            self.outgoing[task_id] = sorted(self.outgoing[task_id])
        cycle = self.find_cycle()
        if cycle:
            raise GraphError(self._format_cycle(cycle))

    @classmethod
    def from_pipeline(cls, pipeline: PipelineDefinition) -> "TaskGraph":
        return cls(pipeline.tasks)

    def edges(self) -> list[tuple[str, str]]:
        found = []
        for source in self.nodes:
            for target in self.outgoing[source]:
                found.append((source, target))
        return found

    def find_cycle(self) -> list[str] | None:
        """Iterative DFS. Gray means the node is on the current path.

        Recursion would overflow on a valid chain of a few thousand tasks.
        """
        color = {node: 0 for node in self.nodes}
        for start in self.nodes:
            if color[start] != 0:
                continue
            stack: list[tuple[str, int]] = [(start, 0)]
            path: list[str] = []
            while stack:
                node, index = stack[-1]
                if color[node] == 0:
                    color[node] = 1
                    path.append(node)
                neighbors = self.outgoing[node]
                if index < len(neighbors):
                    stack[-1] = (node, index + 1)
                    nxt = neighbors[index]
                    if color[nxt] == 1:
                        begin = path.index(nxt)
                        return path[begin:] + [nxt]
                    if color[nxt] == 0:
                        stack.append((nxt, 0))
                    continue
                stack.pop()
                path.pop()
                color[node] = 2
        return None

    def topological_order(self) -> list[str]:
        """Kahn's algorithm. Ready nodes sit in a heap so ties are alphabetical.

        The heap costs O(V log V) pushes and pops beyond the O(V + E) scan.
        """
        indegree = {node: len(self.incoming[node]) for node in self.nodes}
        ready = [node for node in self.nodes if indegree[node] == 0]
        heapq.heapify(ready)
        order: list[str] = []
        while ready:
            node = heapq.heappop(ready)
            order.append(node)
            for nxt in self.outgoing[node]:
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    heapq.heappush(ready, nxt)
        if len(order) != len(self.nodes):
            cycle = self.find_cycle()
            raise GraphError(self._format_cycle(cycle or self.nodes))
        return order

    def levels(self) -> dict[str, int]:
        level = {node: 0 for node in self.nodes}
        for node in self.topological_order():
            if self.incoming[node]:
                level[node] = 1 + max(level[dependency] for dependency in self.incoming[node])
        return level

    def ancestors(self, task_id: str) -> list[str]:
        return self._walk(task_id, self.incoming)

    def descendants(self, task_id: str) -> list[str]:
        return self._walk(task_id, self.outgoing)

    def descendants_of(self, seeds: set[str]) -> list[str]:
        seen: set[str] = set()
        order: list[str] = []
        queue = deque(sorted(seeds))
        while queue:
            node = queue.popleft()
            for nxt in self.outgoing[node]:
                if nxt in seen or nxt in seeds:
                    continue
                seen.add(nxt)
                order.append(nxt)
                queue.append(nxt)
        return order

    def independent_tasks(self, task_id: str) -> list[str]:
        related = set(self.ancestors(task_id)) | set(self.descendants(task_id)) | {task_id}
        return [node for node in self.nodes if node not in related]

    def executable(self, succeeded: set[str]) -> list[str]:
        ready = []
        for node in self.nodes:
            if node in succeeded:
                continue
            if all(dependency in succeeded for dependency in self.incoming[node]):
                ready.append(node)
        return ready

    def _walk(self, start: str, adjacency: dict[str, list[str]]) -> list[str]:
        if start not in self.tasks:
            raise GraphError(f"unknown task {start}")
        seen: set[str] = set()
        order: list[str] = []
        queue = deque(adjacency[start])
        while queue:
            node = queue.popleft()
            if node in seen or node == start:
                continue
            seen.add(node)
            order.append(node)
            queue.extend(adjacency[node])
        return order

    @staticmethod
    def _format_cycle(nodes: list[str]) -> str:
        return " → ".join(nodes)
