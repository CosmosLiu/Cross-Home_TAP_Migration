"""Local Home Assistant adapter for the SRGM binding engine."""
from collections import defaultdict
from functools import lru_cache
import re

import yaml

from .engine import learned_edges, normalize, signature, solve_bindings

ENTITY = re.compile(r"[a-z][a-z0-9_]*\.[a-z0-9_]+")
KIND = {
    "motion_sensor": ("motion", "motion_sensor", "occupancy", "人体", "运动", "移动"),
    "motion_radar": ("radar", "motion_radar", "雷达"),
    "contact_sensor": ("door", "window", "contact", "opening", "contact_sensor", "门磁", "窗磁"),
    "leak_sensor": ("leak", "moisture", "water", "leak_sensor", "漏水"),
    "temperature": ("temp", "temperature", "温度"),
    "humidity": ("humidity", "湿度"),
    "illuminance": ("lux", "illuminance", "照度"),
    "smoke": ("smoke", "烟雾"),
    "battery": ("battery", "电量"),
}
EVENTS = {
    "motion_sensor": ("motion_cleared", "motion_detected"),
    "contact_sensor": ("contact_closed", "contact_opened"),
    "leak_sensor": ("dry_detected", "leak_detected"),
}


class Loader(yaml.SafeLoader):
    """Reject ambiguous keys, aliases and excessive nesting before construction."""
    depth = 0

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent) or self.depth >= 48:
            raise ValueError("请展开 YAML 别名，并将嵌套深度限制在 48 层以内")
        self.depth += 1
        node = super().compose_node(parent, index)
        self.depth -= 1
        if node.tag.rsplit(":", 1)[-1] not in {"map", "seq", "str", "int", "bool", "float", "null"}:
            raise ValueError(f"第 {node.start_mark.line + 1} 行含不支持的 YAML 标签，请先展开引用")
        return node

    def construct_mapping(self, node, deep=False):
        result = {}
        for key, value in node.value:
            name = self.construct_object(key)
            if not isinstance(name, str) or name in result:
                raise ValueError(f"第 {key.start_mark.line + 1} 行含重复或非文本字段名")
            result[name] = self.construct_object(value)
        return result


# YAML 1.1 interprets on/off as booleans and 12:30 as an integer.
Loader.yaml_implicit_resolvers = {
    ch: [(tag, rx) for tag, rx in entries
         if tag.split(":")[-1] not in {"bool", "timestamp", "int"}]
    for ch, entries in Loader.yaml_implicit_resolvers.items()
}
Loader.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile("^(true|false)$", re.I), list("tTfF"))
Loader.add_implicit_resolver("tag:yaml.org,2002:int", re.compile("^[-+]?(0|[1-9][0-9]*)$"), list("+-0123456789"))


def parse(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("没有可读取的内容")
    if len(text.encode()) > 2 * 1024 * 1024:
        raise ValueError("单个文件不能超过 2 MB")
    try:
        return yaml.load(text, Loader=Loader)
    except (yaml.YAMLError, IndexError, KeyError, OverflowError) as exc:
        pos = getattr(exc, "problem_mark", None)
        location = f"第 {pos.line+1} 行，第 {pos.column+1} 列" if pos else ""
        raise ValueError(f"YAML 格式错误{location}，请检查缩进、引号和字段类型") from None


def items(value):
    return value if isinstance(value, list) else [value]


def domain(entity):
    return entity.split(".")[0]


ALIASES = {normalize(a): key for key, variants in KIND.items() for a in variants}


def kind(entity, hint=""):
    group, slug = entity.split(".")
    if group == "light":
        return "light_strip" if "strip" in slug or normalize(hint) == "lightstrip" else group
    if group not in ("sensor", "binary_sensor"):
        return group
    if normalize(hint) in ALIASES:
        return ALIASES[normalize(hint)]
    matches = {ALIASES[part] for part in slug.split("_") if part in ALIASES}
    return matches.pop() if len(matches) == 1 else ""


def family(key):
    return {"motion_radar": "motion_sensor", "light_strip": "light"}.get(key, key)


def inventory(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()] if isinstance(text, str) else []
    rows = lines if lines and all(ENTITY.fullmatch(line) for line in lines) else parse(text)
    if isinstance(rows, dict):
        rows = rows.get("devices", rows.get("entities", rows.get("states", rows)))
        if isinstance(rows, dict) and "entity_id" not in rows and "ha_entity_id" not in rows:
            rows = [dict(v if isinstance(v, dict) else {"name": v}, entity_id=k) for k, v in rows.items()]
    result = {}
    for i, entry in enumerate(items(rows), 1):
        d = entry if isinstance(entry, dict) else {"entity_id": entry}
        eid = d.get("entity_id") or d.get("ha_entity_id")
        if not isinstance(eid, str) or not ENTITY.fullmatch(eid) or len(eid) > 255:
            raise ValueError(f"第 {i} 个设备需要有效的 entity_id，例如 light.hall")
        if eid in result:
            raise ValueError(f"重复的实体 {eid}")
        attrs = d.get("attributes") or {}
        caps = d.get("capabilities") or {}
        if not isinstance(caps, dict) or not isinstance(attrs, dict):
            raise ValueError(f"{eid} 的 attributes 或 capabilities 格式不正确")
        for field in ("events", "actions"):
            if field in caps and (not isinstance(caps[field], list) or
                                  not all(isinstance(v, str) for v in caps[field])):
                raise ValueError(f"{eid} 的 {field} 应为文本列表")
        hint = d.get("device_class") or attrs.get("device_class") or d.get("type") or d.get("device_model")
        name = d.get("name") or attrs.get("friendly_name") or d.get("friendly_name") or ""
        result[eid] = dict(name=str(name)[:120], kind=kind(eid, str(hint or name)), caps=caps)
    if not 1 <= len(result) <= 2500:
        raise ValueError("请提供 1 至 2500 个目标实体")
    return result


def rules(text):
    data = parse(text)
    if isinstance(data, dict):
        data = data.get("automation", data.get("automations", data))
    data = items(data)
    if not 1 <= len(data) <= 500 or not all(isinstance(r, dict) for r in data):
        raise ValueError("请提供 1 至 500 条 Home Assistant 自动化规则")
    seen = set()
    for i, rule in enumerate(data, 1):
        for key in ("trigger", "action"):
            block = rule.get(key, rule.get(key+"s"))
            if key in rule and key+"s" in rule:
                raise ValueError(f"第 {i} 条规则同时包含 {key} 和 {key}s")
            if not block or not all(isinstance(b, dict) and b for b in items(block)):
                raise ValueError(f"第 {i} 条规则缺少有效的 {key} 或 {key}s")
        if "id" in rule:
            if type(rule["id"]) not in (str, int):
                raise ValueError(f"第 {i} 条规则的 ID 必须为字符串或整数")
            uid = str(rule["id"])
            if uid in seen:
                raise ValueError(f"重复的自动化 ID {uid}")
            seen.add(uid)
            rule["id"] = uid
    return data


def title(rule, index):
    return str(rule.get("alias") or rule.get("id") or f"自动化 {index+1}")[:140]


def inspect_rule(rule):
    """Collect references and capabilities. Unsupported constructs withhold an entire rule."""
    refs = defaultdict(set)

    def visit(node, service=None):
        if isinstance(node, list):
            for part in node:
                visit(part, service)
            return
        if not isinstance(node, dict):
            if isinstance(node, str) and any(token in node for token in ("{{", "{%", "{#")):
                raise ValueError("包含动态模板，需要手动迁移")
            return
        action = node.get("service", node.get("action"))
        if isinstance(action, str):
            locations = (node, node.get("target"), node.get("data"))
            if not ENTITY.fullmatch(action) or not any(
                isinstance(loc, dict) and "entity_id" in loc for loc in locations
            ):
                raise ValueError("服务缺少明确的实体目标，需手动检查")
            service = action
        for k, value in node.items():
            if k in {"alias", "description"} and isinstance(value, str):
                continue
            if k in {"device_id", "area_id", "floor_id", "label_id", "use_blueprint", "service_template",
                     "topic", "webhook_id", "zone", "source", "destination", "calendar_id", "event_data"}:
                raise ValueError(f"涉及 {k}，需要在目标家庭重新配置")
            if k != "entity_id":
                if k not in {"service", "action", "id"} and any(
                    isinstance(v, str) and ENTITY.fullmatch(v) for v in items(value)
                ):
                    raise ValueError(f"{k} 中可能包含额外的实体引用")
                visit(value, service)
                continue
            if not items(value):
                raise ValueError("实体列表为空")
            for eid in items(value):
                if not isinstance(eid, str) or not ENTITY.fullmatch(eid):
                    raise ValueError("需要静态的 entity_id，无法迁移模板或全选目标")
                if service:
                    scope, command = service.split(".")
                    if scope not in {domain(eid), "homeassistant"}:
                        raise ValueError(f"{service} 与 {eid} 的服务域不一致")
                    refs[eid].add(("actions", command))
                else:
                    state = node.get("to", node.get("state"))
                    pair = EVENTS.get(family(kind(eid)), ())
                    event = pair[int(state == "on")] if pair and state in ("on", "off") else "state"
                    refs[eid].add(("events", event))

    for trigger in items(rule.get("trigger", rule.get("triggers"))):
        platform = trigger.get("trigger", trigger.get("platform"))
        if platform not in ("state", "numeric_state", "time", "time_pattern", "sun", "device"):
            raise ValueError("触发器类型暂不支持，请在目标家庭中核对")
        if platform in ("state", "numeric_state") and "entity_id" not in trigger:
            raise ValueError("状态触发器缺少 entity_id")
    visit(rule)
    if not refs:
        raise ValueError("没有可映射的实体")
    return refs


def rewrite(obj, bindings):
    if isinstance(obj, list):
        return [rewrite(v, bindings) for v in obj]
    if not isinstance(obj, dict):
        return obj
    result = {}
    for key, value in obj.items():
        if key == "entity_id":
            result[key] = [bindings[x] for x in value] if isinstance(value, list) else bindings[value]
        else:
            result[key] = rewrite(value, bindings)
    return result


@lru_cache(maxsize=4096)
def semantic_edge(src, tgt, needs, events, actions):
    required = {f: {v for k, v in needs if k == f} for f in ("events", "actions")}
    if events is not None and required["events"]:
        if not events or not (required["events"] - {"state"}).issubset(events):
            return "disallowed", "capabilities"
    if actions is not None and not required["actions"].issubset(actions):
        return "disallowed", "capabilities"
    if not src or not tgt:
        return "unresolved", "unknown"
    if family(src) != family(tgt):
        return "disallowed", "type"
    caps = dict(events=events if events is not None else EVENTS.get(family(tgt), ()),
                actions=actions if actions is not None else (
                    ("turn_on", "turn_off") if family(tgt) == "light" else ()))
    pair = signature(src, required["events"], required["actions"], dict(type=tgt, capabilities=caps))
    edge = learned_edges().get(pair)
    if edge:
        # This HA renderer can only preserve native event polarity and service names.
        if edge["state"] == "allowed" and any(
            edge[k].get(word) != word for k, word in needs
        ):
            return "unresolved", "symbol"
        return edge["state"], "G1"
    return "allowed", "HA"


def migrate(source, target, choices=None):
    autos, devices = rules(source), inventory(target)
    needs = defaultdict(set)
    report = []
    for i, auto in enumerate(autos):
        row = dict(name=title(auto, i), refs=[], reason="")
        try:
            refs = inspect_rule(auto)
            row["refs"] = list(refs)
            for sid, required in refs.items():
                needs[sid].update(required)
        except ValueError as exc:
            row["reason"] = str(exc)
        report.append(row)

    choices = {} if choices is None else choices
    if not isinstance(choices, dict) or any(k not in needs or not isinstance(v, str) for k, v in choices.items()):
        raise ValueError("设备选择已失效，请重新导入")
    if len(needs) > 150:
        raise ValueError("单次最多匹配 150 个源实体，请分批导入")
    manual = {s: t for s, t in choices.items() if t}
    if len(set(manual.values())) != len(manual):
        raise ValueError("同一目标实体不能分配给多个源实体")
    candidates, relations, origins = {}, {}, {}
    active = set()
    for sid, req in needs.items():
        src = kind(sid)
        candidates[sid] = []
        for tid, dev in devices.items():
            if domain(sid) != domain(tid):
                continue
            caps = dev["caps"]
            events, actions = (tuple(caps[k]) if k in caps else None for k in ("events", "actions"))
            state, origin = semantic_edge(src, dev["kind"], tuple(sorted(req)), events, actions)
            if state == "disallowed":
                continue
            if sid == tid and origin == "unknown":
                state = "allowed"
            candidates[sid].append(tid)
            relations[sid, tid] = {"state": state}
            origins[sid, tid] = origin
            active.add(tid)
        if sid in manual and manual[sid] not in candidates[sid]:
            raise ValueError(f"{sid} 的指定目标不满足能力要求")

    remaining = [s for s in needs if s not in choices]
    available = sorted(active.difference(manual.values()))
    anchors = set(remaining).intersection(available)
    free = set(available) - anchors
    pairs = sum(len(free.intersection(candidates[s])) for s in remaining if s not in anchors)
    if pairs > 1200:
        raise ValueError("候选组合过多，请缩小目标清单或分批导入")
    blocked = {"state": "disallowed"}
    matrix = {(s, t): relations.get((s, t), blocked) for s in remaining for t in available}
    decisions = solve_bindings(remaining, available, matrix)
    mapping, bindings = [], {}
    for sid in needs:
        decision = decisions.get(sid, {})
        tid = choices.get(sid, decision.get("target_id"))
        status = decision.get("status", "manual" if tid else "skip")
        if tid:
            bindings[sid] = tid
        elif not candidates[sid]:
            status = "missing"
        mapping.append(dict(source=sid, target=tid, status=status, candidates=candidates[sid],
                            origin=origins.get((sid, tid)), requirements=sorted({x for _, x in needs[sid]})))
    output = []
    for auto, row in zip(autos, report):
        if row["reason"]:
            continue
        pending = [s for s in row["refs"] if s not in bindings]
        if pending:
            row["reason"] = "未绑定 " + "、".join(pending)
        else:
            output.append(rewrite(auto, bindings))
    return dict(mapping=mapping, rules=report, count=len(output),
                yaml=yaml.safe_dump(output, sort_keys=False, allow_unicode=True, width=110) if output else "")


def handle(payload):
    if not isinstance(payload, dict):
        raise ValueError("无效请求")
    if "source" in payload and "target" in payload:
        return migrate(payload["source"], payload["target"], payload.get("choices"))
    if "source" in payload:
        return dict(names=[title(rule, i) for i, rule in enumerate(rules(payload["source"]))])
    return dict(devices=inventory(payload.get("target")))
