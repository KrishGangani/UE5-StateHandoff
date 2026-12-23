# 12 · Future Scalability: StateHandoff

**Status:** final (concise, owner direction 2026-11-21).

## Growth path, in order

1. **The missing release paths (S6):** capture in `OnPreActorSpawn` before an immediate release (template swaps), and an `OnEndPlay` safety net for actors destroyed by gameplay while bound; an observer that clears bindings when an entity is destroyed.
2. **Proof of detection (S7):** fault injection per hand-off path (skip capture, skip restore, …), each of which must raise incidents; per-transition timing for SC4.
3. **The measurement batches (S3b):** rotated runs with pooling off and on, timing with the checker off, a parked camera, the memory table.
4. **Per-set channels:** a channel spec per entity type (`FSHChannelSpec` / a const shared fragment), ownership modes (`EntityOwned` vs `ActorWhileBound`), and editor validation.
5. **Adapters** for state that isn't a reflected struct on a component (below).
6. **Persistence and multiplayer:** the channels are already the "what must survive" list for a save system; once Mass entities replicate through Iris, the contract runs on the server only.
7. **Batching:** hand-offs in one flip frame grouped by component class, only with data (the processor's p99 is 0.24 ms per frame at N = 4,000 today, checker on).

One entry below was recorded early, because an owner decision in Phase 5 depends on it.

**Will contain:** How the design grows: adapters for GAS and blackboards, persistence, replication once Mass entities replicate through Iris, editor validation, batched captures. The first list is in 02_System_Architecture.md §11.

---

## A GAS adapter (recorded in Phase 5; not built in v1)

**Decision (owner, 2026-11-21):** v1 keeps the four demo channels and builds no Gameplay Ability System (GAS) adapter. "Not real GAS or blackboards" is a stated limit (`02` §12, limit 7). Revisit only if Phase 5 finishes early.

**Why it is not just another channel.** A channel today is a `UPROPERTY` struct on a component, copied by reflection. GAS keeps its state elsewhere and in richer forms (UE 5.8.4, `Engine/Plugins/Runtime/GameplayAbilities/Source/GameplayAbilities/Public/`, a plugin that is off by default, `GameplayAbilities.uplugin:13`):
- **Attributes** are `FGameplayAttributeData` members with reflected `BaseValue` and `CurrentValue` floats (`AttributeSet.h:21, 49–53`), inside `UAttributeSet` objects that the ability system component holds (`AbilitySystemComponent.h:1932`). They are reflected data, but one object further away than a component property: the channel spec would need a path "component → attribute set → property".
- **Active effects** live in a container on the component (`AbilitySystemComponent.h:1855`), with handles, durations and stacking, not as plain values. Copying memory would not be a correct hand-off; an adapter would have to remove and re-apply them through GAS's own API, keeping their remaining time. **[unverified]**: which GAS calls do this correctly, and their cost.
- **Granted abilities and cooldowns** are similar: state with lifetimes and handles, owned by the ability system.

**The growth path.**
1. A channel spec names an **adapter class** with virtual `Capture(Actor, Fragment)` / `Restore(Fragment, Actor)`, instead of a property. The contract (who owns the state when), the commit-time timing, the pre-spawn capture and the safety net are unchanged.
2. A first GAS adapter covers attributes only (reflected, so the existing checker compares them directly). Effects and abilities come after, each with its own fragment layout.
3. The same checker proves it: the oracle applies the same decided writes; fault injection must still be caught.
4. **Alternative:** keep a compact entity-owned copy as the authority and rebuild the ability system's state on bind (the `EntityOwned` mode, `02` §2), which avoids capture but pays a rebuild per bind **[inferred]**. Which is cheaper is a measurement, not a guess.

## The Showcase (Stage B, media only)

The moonlit shore is not a step towards production; it only makes the hand-off visible. Two of its parts would be useful beyond it:
- **The rings at the walkers' feet** (health, and red where the checker finds a wrong state) are close to the `sh.Debug` view that step S8 planned but didn't build. As a debug processor it would read any agent with the hand-off tag.
- **A crowd as a function of time** (`FindPlace`, `Restart`) would also serve automated screenshot tests: the same moment of the same switch, every time.

What it does *not* show is scale: 320 walkers, and a script in place of Mass's LOD. Scale is what the bench's 4,000 agents are for.
