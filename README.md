# Efficient Cross-Home TAP Migration through Reusable Semantic Relations and Graph Matching

Official repository for the paper **Efficient Cross-Home TAP Migration through Reusable Semantic Relations and Graph Matching**.

> **Code coming soon.** This repository currently provides an introduction to the work. The implementation and instructions for running the experiments will be added in a future update.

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

## Availability

The source code has not been released yet. Installation instructions, usage examples, and experiment reproduction details will accompany the code release.

Paper links and citation information will be added when available.
