# Efficient Cross-Home TAP Migration through Reusable Semantic Relations and Graph Matching

Official repository for the paper **Efficient Cross-Home TAP Migration through Reusable Semantic Relations and Graph Matching**.

**SRGM for Home Assistant** runs locally in a browser. Import the source home's automation YAML and the target home's entity list, review the proposed device bindings, and download a new `automations.yaml`. The workbench runs offline without an API key and leaves the original configuration untouched.

[中文使用指南](migration_web/README.md) · [Source automations](examples/automations.yaml) · [Target devices](examples/devices.json)

![SRGM workbench with source automation and target device import panels](docs/workbench.png)

## Quick start

Use Python 3.10 or newer. From a terminal with Git and Python available, run these commands.

```sh
git clone https://github.com/CosmosLiu/Cross-Home_TAP_Migration.git
cd Cross-Home_TAP_Migration
python -m pip install -r migration_web/requirements.txt
python -m migration_web --open
```

The server listens on [127.0.0.1:8765](http://127.0.0.1:8765/). On Windows, you can also double-click `migration_web/start.cmd` after installing the dependency. Press Ctrl+C to stop the server.

## Try a migration

The interface is in Chinese. Select **加载示例** (Load example) to try three rules, or upload your own files.

1. **源家庭自动化** accepts Home Assistant automation YAML. Upload `automation.yaml` or `automations.yaml`, or paste the rules.
2. **目标家庭设备** accepts a JSON or YAML inventory, an exported Home Assistant states list, or one entity ID per line. Include device classes and capabilities when available.
3. Select **开始迁移** (Start migration). Check room, function and service compatibility. Assign ambiguous entities manually or skip them. Repeated references to the same source entity share one binding.
4. Select **生成 YAML** to preview the eligible rules, then **下载 YAML** to download. Back up the destination configuration, check for duplicate automation IDs, and validate the merged configuration in Home Assistant before reloading.

For a second example, upload both files in [examples/](examples/). Of the five rules, two use the same motion sensor and lamp. They migrate to `binary_sensor.new_radar` and `light.new_strip`. The two door rules and the leak alert are withheld because the door bindings are ambiguous, a required button is missing, or a script needs manual configuration.

## What this release includes

The [HA adapter](migration_web/adapter.py) collects requirements across rules and rewrites explicit entity references. The [matching engine](migration_web/engine.py) uses the SRGM binding algorithm and a [read-only snapshot](migration_web/relations.json) of 45 capability relations. The workbench only applies compatible same-domain mappings that preserve service names and event polarity. On cache misses it uses local HA type and capability checks. Unknown sensor types may require manual review.

Templates, area or device IDs, and services without an explicit entity target can prevent a rule from being exported. This release does not connect to live devices. The paper's online semantic acquisition and full benchmark pipeline are outside the scope of this release.

Run the regression tests from the repository root with `python -m unittest discover -v`.

## Overview

Trigger-action programs (TAPs) automate smart homes by connecting events to actions. Migrating these programs between homes is challenging because device inventories, vendor vocabularies, and supported capabilities differ. A migration must also preserve consistent device bindings across rules that reference the same device.

We introduce **SRGM**, a framework that combines reusable semantic relations with deterministic graph matching. SRGM separates platform-level semantic knowledge from household-specific migration decisions: semantic knowledge can be reused across homes, while graph matching resolves device correspondences for each migration task.

## Approach

SRGM uses a two-layer architecture with four components:

| Layer | Component | Purpose |
| --- | --- | --- |
| Persistent platform layer | **G0: Normalization index** | Normalizes functional vocabulary and reuses aliases across devices and platforms. |
| Persistent platform layer | **G1: Semantic relation graph** | Stores versioned relations between source requirements and target capabilities, together with event and action mappings. |
| Transient task layer | **G2: Source rule graph** | Represents source devices and rules, preserving shared device references across TAPs. |
| Transient task layer | **G3: Target candidate bipartite graph** | Represents candidate device correspondences and supports deterministic matching. |

Large language models acquire semantic knowledge when it is missing from G0 or G1. The resulting records can be reused for subsequent migrations without storing household identifiers or rule collections in the shared semantic layer.

For each task, SRGM identifies device bindings that remain fixed across all maximum matchings. Components containing unresolved semantic relations are withheld from migration, while unaffected components can still be processed. Supported TAPs are then rendered using the target home's device identifiers and capability symbols.

## Key Features

- **Reusable semantics:** shares normalized vocabulary and capability relations across migration tasks to reduce repeated LLM inference.
- **Consistent device bindings:** resolves correspondences jointly across rules using graph matching.
- **Explicit uncertainty handling:** distinguishes allowed, disallowed, and unresolved semantic relations and isolates affected graph components.
- **Target-aware rendering:** translates supported rules into the target home's available event and action symbols.
- **Separation of shared and task-local information:** keeps household identities and rule structure outside the persistent semantic layer.
