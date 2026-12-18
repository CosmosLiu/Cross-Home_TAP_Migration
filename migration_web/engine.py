"""Offline SRGM primitives. The matching algorithm operates on task-local IDs."""
from collections import deque
from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata


def normalize(word):
    """G0 normalization for device types and aliases."""
    value = unicodedata.normalize("NFKC", word).strip().lower()
    return re.sub(r"[_ .\s-]+", "", value)


def signature(source, events, actions, target):
    """G1 keys contain capability sets only, independent of household IDs."""
    caps = target["capabilities"]
    return (source, tuple(sorted(set(events))), tuple(sorted(set(actions))),
            target["type"], tuple(sorted(set(caps["events"]))), tuple(sorted(set(caps["actions"]))))


@lru_cache(maxsize=1)
def learned_edges():
    """Load the bundled read-only snapshot without contacting an inference service."""
    path = Path(__file__).with_name("relations.json")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    cache = {}
    for record in snapshot["relations"]:
        src, tgt = record["source"], record["target"]
        key = signature(src["type"], src["required_events"], src["required_actions"],
                        {"type": tgt["type"], "capabilities": tgt})
        if key in cache:
            raise ValueError("Duplicate semantic signature")
        cache[key] = record
    return cache


def matching_size(graph):
    """Iterative augmenting paths; no reference-code dependency."""
    source_match, target_match = {}, {}
    for root in graph:
        queue, visited, parent = deque([root]), {root}, {}
        end = None
        while queue and end is None:
            sid = queue.popleft()
            for tid in graph[sid]:
                if tid in parent:
                    continue
                parent[tid] = sid
                if tid not in target_match:
                    end = tid
                    break
                other = target_match[tid]
                if other not in visited:
                    visited.add(other)
                    queue.append(other)
        while end is not None:
            sid = parent[end]
            previous = source_match.get(sid)
            source_match[sid], target_match[end] = end, sid
            end = previous
    return len(source_match)


def solve_bindings(old, new, relations):
    # Reserve same-ID anchors before solving the residual graph.
    anchors = {sid: sid for sid in old if sid in new}
    graph = {sid: sorted(tid for tid in new if tid not in anchors.values()
                         and relations[sid, tid]['state'] != 'disallowed')
             for sid in old if sid not in anchors}
    # A maximum matching in an optimistic graph is not sufficient: if an
    # unresolved edge disappears, the maximum cardinality may shrink and
    # formerly forced choices can become ambiguous. Quarantine only its
    # connected component until semantic uncertainty is resolved.
    target_sources = {}
    for sid, targets in graph.items():
        for tid in targets:
            target_sources.setdefault(tid, set()).add(sid)
    uncertain = {sid for sid, targets in graph.items()
                 if any(relations[sid, tid]['state'] == 'unresolved' for tid in targets)}
    queue = deque(uncertain)
    while queue:
        sid = queue.popleft()
        for tid in graph[sid]:
            for other in target_sources[tid]:
                if other not in uncertain:
                    uncertain.add(other)
                    queue.append(other)
    best = matching_size(graph)
    bindings = {}
    for sid in old:
        if sid in uncertain:
            bindings[sid] = {'status': 'unresolved_semantics', 'candidate_ids': graph[sid],
                             'may_be_missing': True, 'basis': 'unresolved_connected_component'}
            continue
        if sid in anchors:
            candidates, missing = [sid], False
        else:
            rest = {s: ts for s, ts in graph.items() if s != sid}
            missing = matching_size(rest) == best
            candidates = [tid for tid in graph[sid]
                          if 1 + matching_size({s: [t for t in ts if t != tid] for s, ts in rest.items()}) == best]
        decision = {'candidate_ids': candidates, 'may_be_missing': missing}
        if not candidates:
            decision['status'] = 'missing'
        elif len(candidates) != 1 or missing:
            decision['status'] = 'ambiguous'
        elif relations[sid, candidates[0]]['state'] != 'allowed':
            decision['status'] = 'unresolved_semantics'
        else:
            decision.update(status='replace', target_id=candidates[0])
        bindings[sid] = decision
    return bindings
